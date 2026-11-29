"""A stand-in robot that speaks "Lumi link v1" on localhost, for tests and offline work.

    uv run python fake_head.py                       # silence on the mic
    uv run python fake_head.py --mic-wav hello.wav   # play a WAV into the mic stream (once)
    uv run python fake_head.py --record played.wav   # save what the PC played on exit

Type an event at the prompt to inject it, for example ``FACE DOUBLE`` or ``FACE MAD``;
``say <file.wav>`` pushes a WAV into the mic stream.

Behaviour copied from the protocol and the firmware notes: hello line on connect; one
reply per command, never starting with ``EV ``; empty lines get no reply, lines over 160
characters get ``ERR line too long``; unsolicited ``EV ...`` lines; mic streams paced
16 kHz s16le from connect; speaker buffers about 1 s with TCP back-pressure, starts at
60 ms buffered (or 50 ms after the last data, or when the client closes), plays in real
time and sends ``EV SPK START`` / ``EV SPK END`` (END after 150 ms with an empty buffer).
``spk stop`` silences at once, discards what arrives on the speaker port until it has
been quiet 100 ms (at most 1 s), then sends ``EV SPK END``; if nothing was playing it
only answers ``OK``. ``vol`` defaults to 40. One client per port: the newest wins.
Not emulated: ``tone`` and ``level`` (``level`` only gives ``ERR mic busy``).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
import threading
import time
from collections import deque
from pathlib import Path

import numpy as np

from lumi_app.audio import BYTES_PER_SECOND, SAMPLE_RATE, float_to_pcm, read_wav, write_wav

log = logging.getLogger("fake_head")

EMOTIONS = {"neutral", "happy", "love", "surprised", "sad", "angry", "sleepy", "dizzy",
            "wink", "cool", "laugh"}
FRAME_BYTES = 640  # 20 ms of mic audio per send


class FakeHead:
    def __init__(
        self,
        host: str = "127.0.0.1",
        control_port: int = 8100,
        mic_port: int = 8101,
        speaker_port: int = 8102,
        mic_wav: str | Path | None = None,
        mic_loop: bool = False,
        mic_gain: float = 1.0,
        noise_lsb: float = 3.0,
        buffer_s: float = 1.0,
        start_threshold_s: float = 0.06,
        start_after_idle_s: float = 0.05,
        end_after_empty_s: float = 0.15,
        mic_device: int | str | None = None,
    ) -> None:
        self.host = host
        self.ports = {"control": control_port, "mic": mic_port, "speaker": speaker_port}
        self.mic_loop = mic_loop
        self.mic_gain = mic_gain
        self.noise_lsb = noise_lsb
        self.buffer_bytes = int(buffer_s * BYTES_PER_SECOND)
        self.start_threshold_bytes = int(start_threshold_s * BYTES_PER_SECOND)
        self.start_after_idle_s = start_after_idle_s
        self.end_after_empty_s = end_after_empty_s
        self.mic_device = mic_device

        # What tests assert on.
        self.commands: list[str] = []
        self.played = bytearray()  # every byte that went "out of the speaker", in order
        self.utterances: list[bytes] = []  # audio between each SPK START and SPK END
        self.face_log: list[str] = []
        self.uart_baud = 115200
        self.volume = 40
        self.underruns = 0
        self.servo = 90

        self._mic_queue: deque[bytes] = deque()  # PCM waiting to go into the mic stream
        self._mic_wav = read_wav(mic_wav) if mic_wav else None
        if self._mic_wav is not None:
            self.say(self._mic_wav)
        self._rng = np.random.default_rng(1)

        self._servers: list[asyncio.base_events.Server] = []
        self._ctl_writer: asyncio.StreamWriter | None = None
        self._mic_writer: asyncio.StreamWriter | None = None
        self._spk_task: asyncio.Task | None = None
        self._spk_buffer = bytearray()
        self._spk_has_room = asyncio.Event()
        self._spk_has_room.set()
        self._playing = False
        self._spk_client = False
        self._spk_closed = False  # the client closed: play what is buffered now
        self._last_rx = 0.0
        self._discarding = False  # after spk stop, until the speaker port is quiet
        self._current = bytearray()
        self._player_task: asyncio.Task | None = None
        self._tasks: set[asyncio.Task] = set()
        self._t0 = time.monotonic()
        self._live_mic: asyncio.Queue[bytes] | None = None

    # ------------------------------------------------------------- lifecycle

    async def start(self) -> None:
        handlers = {"control": self._on_control, "mic": self._on_mic, "speaker": self._on_speaker}
        for name, handler in handlers.items():
            srv = await asyncio.start_server(handler, self.host, self.ports[name])
            self.ports[name] = srv.sockets[0].getsockname()[1]  # port 0 -> the real one
            self._servers.append(srv)
        self._player_task = asyncio.create_task(self._player())
        if self.mic_device is not None:
            self._start_live_mic()
        log.info("fake head on %s ports %s", self.host, self.ports)

    async def stop(self) -> None:
        for srv in self._servers:
            srv.close()
        for w in (self._ctl_writer, self._mic_writer):
            if w is not None:
                w.close()
        tasks = [t for t in [self._player_task, self._spk_task, *self._tasks] if t]
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        for srv in self._servers:
            try:
                await asyncio.wait_for(srv.wait_closed(), 1.0)
            except asyncio.TimeoutError:
                pass

    def _spawn(self, coro) -> asyncio.Task:
        t = asyncio.create_task(coro)
        self._tasks.add(t)
        t.add_done_callback(self._tasks.discard)
        return t

    # --------------------------------------------------------------- control

    async def _on_control(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        if self._ctl_writer is not None:
            self._ctl_writer.close()  # one client per port: the newest wins
        self._ctl_writer = writer
        await self._send_line("EV HELLO lumi-link 1")
        try:
            while True:
                raw = await reader.readline()
                if not raw:
                    break
                line = raw.decode("utf-8", "replace").strip()
                if not line:
                    continue  # the robot gives no reply to an empty line
                self.commands.append(line)
                reply = "ERR line too long" if len(line) > 160 else self._handle(line)
                await self._send_line(reply, writer)
        except (ConnectionError, asyncio.CancelledError):
            pass
        finally:
            if self._ctl_writer is writer:
                self._ctl_writer = None
            writer.close()

    def _handle(self, line: str) -> str:
        cmd, _, arg = line.partition(" ")
        if cmd == "ver":
            return "OK lumi-head link 1"
        if cmd == "status":
            return json.dumps({
                "link": 1, "fake": True, "uptime_ms": int((time.monotonic() - self._t0) * 1000),
                "uptime_s": int(time.monotonic() - self._t0), "wifi": True, "rssi": -50, "camera_ok": True, "sensor": "fake",
                "reset_reason": "power_on", "ota": False,
                "vol": self.volume, "servo": self.servo, "playing": self._playing,
                "buffered_ms": self._buffered_ms(),
                "face": self.face_log[-1] if self.face_log else None,
            })
        if cmd == "face":
            ok, reply = self._face(arg)
            if ok:
                self.face_log.append(arg)
            return json.dumps({"face": arg, "ok": ok, "reply": reply})
        if cmd == "uart":
            sub, _, rest = arg.partition(" ")
            if sub == "ping":
                n = int(rest.split()[0]) if rest.split() else 100
                return json.dumps({"uart_ping": {"baud": self.uart_baud, "sent": n, "ok": n, "timeout": 0, "mismatch": 0,
                                                 "rtt_avg_us": 900, "rtt_max_us": 1500, "pass": True}})
            if sub == "baud":
                self.uart_baud = int(rest)
                return f"OK uart baud {self.uart_baud}"
            return "ERR uart: ping <count> [len] | baud <n> | face <command>"
        if cmd == "tone":
            return "OK tone played"
        if cmd == "servo" and arg.startswith("speed"):
            return "OK servo speed"
        if cmd == "servo" and arg == "off":
            return "OK servo off (no pulses)"
        if cmd == "servo":
            try:
                deg = int(arg)
            except ValueError:
                return "ERR servo needs degrees"
            if not 30 <= deg <= 150:
                return "ERR servo range 30..150"
            self.servo = deg
            return f"OK servo {deg}"
        if cmd == "vol":
            try:
                vol = int(arg)
            except ValueError:
                return "ERR vol needs 0..100"
            if not 0 <= vol <= 100:
                return "ERR vol range 0..100"
            self.volume = vol
            return f"OK vol {vol}"
        if cmd == "spk" and arg == "stop":
            self._stop_playback()
            return "OK"
        if cmd == "spk" and not arg:
            return json.dumps({"playing": self._playing, "buffered_ms": self._buffered_ms(),
                               "underruns": self.underruns, "volume": self.volume,
                               "client": self._spk_client, "amp_on": self._playing})
        if cmd == "level":
            return "ERR mic busy" if self._mic_writer is not None else "ERR level not emulated"
        return f"ERR unknown command {cmd}"

    @staticmethod
    def _face(arg: str) -> tuple[bool, str]:
        parts = arg.split()
        if parts == ["VER"]:
            return True, "OK face_board 3 ota"
        if len(parts) >= 2 and parts[0] in ("THINK", "LISTEN") and parts[1] in ("0", "1"):
            return True, "OK"
        if parts == ["STAT"]:
            return True, "OK fps=24.0 render_ms=30.0 emo=neutral"
        if len(parts) == 2 and parts[0] == "E" and parts[1] in EMOTIONS:
            return True, f"OK E {parts[1]}"
        if len(parts) == 3 and parts[0] == "G":
            try:
                x, y = int(parts[1]), int(parts[2])
            except ValueError:
                return False, "ERR gaze needs numbers"
            if -100 <= x <= 100 and -100 <= y <= 100:
                return True, f"OK G {x} {y}"
            return False, "ERR gaze range -100..100"
        return False, f"ERR unknown face command {arg}"

    async def _send_line(self, line: str, writer: asyncio.StreamWriter | None = None) -> None:
        w = writer or self._ctl_writer
        if w is None or w.is_closing():
            return
        try:
            w.write(line.encode() + b"\n")
            await w.drain()
        except ConnectionError:
            pass

    async def inject_event(self, event: str) -> None:
        """Send an unsolicited line; ``FACE DOUBLE`` becomes ``EV FACE DOUBLE``."""
        line = event if event.startswith("EV ") else f"EV {event}"
        await self._send_line(line)

    # ------------------------------------------------------------ microphone

    def say(self, pcm: bytes) -> None:
        """Queue PCM to go out on the mic stream (after anything already queued)."""
        if self.mic_gain != 1.0:
            x = np.frombuffer(pcm, dtype="<i2").astype(np.float32) * self.mic_gain
            pcm = np.clip(x, -32768, 32767).astype("<i2").tobytes()
        for i in range(0, len(pcm), FRAME_BYTES):
            frame = pcm[i : i + FRAME_BYTES]
            self._mic_queue.append(frame.ljust(FRAME_BYTES, b"\x00"))

    @property
    def mic_idle(self) -> bool:
        return not self._mic_queue

    def _noise_frame(self) -> bytes:
        # A quiet PDM microphone is never digitally silent.
        x = self._rng.normal(0.0, self.noise_lsb, FRAME_BYTES // 2)
        return x.astype("<i2").tobytes()

    async def _on_mic(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        if self._mic_writer is not None:
            self._mic_writer.close()
        self._mic_writer = writer
        frame_s = FRAME_BYTES / BYTES_PER_SECOND
        next_t = time.monotonic()
        try:
            while self._mic_writer is writer:
                if self._live_mic is not None:
                    frame = await self._live_mic.get()
                elif self._mic_queue:
                    frame = self._mic_queue.popleft()
                    if not self._mic_queue and self.mic_loop and self._mic_wav is not None:
                        self.say(self._mic_wav)
                else:
                    frame = self._noise_frame()
                writer.write(frame)
                await writer.drain()
                if self._live_mic is None:
                    # Real-time pacing on an absolute schedule (no drift).
                    next_t += frame_s
                    await asyncio.sleep(max(0.0, next_t - time.monotonic()))
        except (ConnectionError, asyncio.CancelledError):
            pass
        finally:
            if self._mic_writer is writer:
                self._mic_writer = None
            writer.close()

    def _start_live_mic(self) -> None:
        """Feed the PC's own microphone into the mic stream (needs the 'mic' extra)."""
        import sounddevice as sd  # lazy: optional dependency

        loop = asyncio.get_running_loop()
        self._live_mic = asyncio.Queue(maxsize=200)

        def callback(indata, frames, t, status):  # runs in the audio thread
            pcm = float_to_pcm(indata[:, 0].copy())
            for i in range(0, len(pcm), FRAME_BYTES):
                frame = pcm[i : i + FRAME_BYTES]
                if len(frame) == FRAME_BYTES:
                    loop.call_soon_threadsafe(self._live_mic.put_nowait, frame)

        self._stream = sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32",
                                      blocksize=FRAME_BYTES // 2, device=self.mic_device,
                                      callback=callback)
        self._stream.start()

    # --------------------------------------------------------------- speaker

    async def _on_speaker(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        if self._spk_task is not None:
            self._spk_task.cancel()  # one client per port: drop the old connection
        self._spk_task = asyncio.current_task()
        self._spk_client, self._spk_closed = True, False
        try:
            while True:
                # Back-pressure: stop reading while the 1 s buffer is full, so TCP pushes back.
                await self._spk_has_room.wait()
                room = self.buffer_bytes - len(self._spk_buffer)
                data = await reader.read(max(2, min(4096, room)))
                if not data:
                    break
                self._last_rx = time.monotonic()
                if self._discarding:
                    continue  # after spk stop: audio still in flight is thrown away
                self._spk_buffer += data
                if len(self._spk_buffer) >= self.buffer_bytes:
                    self._spk_has_room.clear()
        except (ConnectionError, asyncio.CancelledError):
            pass
        finally:
            if self._spk_task is asyncio.current_task():
                self._spk_client, self._spk_closed = False, True
            writer.close()

    def _buffered_ms(self) -> int:
        return int(len(self._spk_buffer) / BYTES_PER_SECOND * 1000)

    async def _player(self) -> None:
        chunk = FRAME_BYTES
        chunk_s = chunk / BYTES_PER_SECOND
        next_t = time.monotonic()
        empty_since: float | None = None
        while True:
            now = time.monotonic()
            have = len(self._spk_buffer) - len(self._spk_buffer) % 2
            if not self._playing and have and not self._discarding:
                # Start rule from the firmware: 60 ms buffered, or 50 ms after the last
                # data, or the client closed. A short clip plays on an open connection.
                if (have >= self.start_threshold_bytes or self._spk_closed
                        or now - self._last_rx >= self.start_after_idle_s):
                    self._playing = True
                    self._current = bytearray()
                    next_t = now
                    empty_since = None
                    await self.inject_event("SPK START")
            if self._playing and have:
                if empty_since is not None:
                    self.underruns += 1
                    next_t = now
                empty_since = None
                n = min(chunk, have)
                data = bytes(self._spk_buffer[:n])
                del self._spk_buffer[:n]
                self._spk_has_room.set()
                self.played += data
                self._current += data
                next_t += n / BYTES_PER_SECOND
                await asyncio.sleep(max(0.0, next_t - time.monotonic()))
                continue
            if self._playing:
                if empty_since is None:
                    empty_since = now
                elif now - empty_since >= self.end_after_empty_s:
                    self._end_utterance()
                    await self.inject_event("SPK END")
            await asyncio.sleep(chunk_s / 4)

    def _end_utterance(self) -> None:
        self._playing = False
        self.utterances.append(bytes(self._current))
        self._current = bytearray()

    def _stop_playback(self) -> None:
        self._spk_buffer.clear()
        self._spk_has_room.set()
        if self._playing:
            self._end_utterance()  # silent at once
            self._discarding = True
            self._spawn(self._finish_stop())

    async def _finish_stop(self) -> None:
        """Discard speaker data until the port is quiet 100 ms (at most 1 s), then END."""
        t0 = time.monotonic()
        self._last_rx = max(self._last_rx, t0)
        while True:
            now = time.monotonic()
            if now - self._last_rx >= 0.1 or now - t0 >= 1.0:
                break
            await asyncio.sleep(0.01)
        self._spk_buffer.clear()
        self._discarding = False
        await self.inject_event("SPK END")


async def _main(args: argparse.Namespace) -> None:
    head = FakeHead(host=args.host, control_port=args.port_base, mic_port=args.port_base + 1,
                    speaker_port=args.port_base + 2, mic_wav=args.mic_wav, mic_loop=args.mic_loop,
                    mic_gain=args.mic_gain, mic_device=args.mic_device)
    await head.start()
    print(f"fake head listening on {args.host} ports {head.ports}. Type an event "
          "(e.g. FACE DOUBLE), 'say file.wav', or Ctrl-C to quit.", flush=True)
    loop = asyncio.get_running_loop()
    lines: asyncio.Queue[str] = asyncio.Queue()

    def stdin_reader() -> None:  # input() blocks, so it lives in a daemon thread
        for line in sys.stdin:
            loop.call_soon_threadsafe(lines.put_nowait, line.strip())

    if sys.stdin.isatty():
        threading.Thread(target=stdin_reader, daemon=True).start()
    try:
        while True:
            line = await lines.get()
            if line.startswith("say "):
                head.say(read_wav(line[4:].strip()))
            elif line:
                await head.inject_event(line)
    finally:
        if args.record:
            write_wav(args.record, bytes(head.played))
            print(f"wrote {len(head.played)} bytes to {args.record}")
        await head.stop()


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port-base", type=int, default=8100, help="control port; mic +1, speaker +2")
    p.add_argument("--mic-wav", help="WAV file to stream into the mic (once, then quiet noise)")
    p.add_argument("--mic-loop", action="store_true", help="repeat the WAV forever")
    p.add_argument("--mic-gain", type=float, default=0.1,
                   help="scale the WAV down like the quiet PDM mic (default 0.1)")
    p.add_argument("--mic-device", default=None,
                   help="use a PC microphone instead (sounddevice name or index; needs --extra mic)")
    p.add_argument("--record", help="write everything the PC played to this WAV on exit")
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args()
    if args.mic_device is not None and args.mic_device.isdigit():
        args.mic_device = int(args.mic_device)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(name)s %(message)s")
    try:
        asyncio.run(_main(args))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
