"""Asyncio client for "Lumi link v1" (the robot is the server).

Ports (defaults): control 8100 (text lines), microphone 8101 (raw PCM from the robot),
speaker 8102 (raw PCM to the robot). PCM is s16le mono 16 kHz everywhere.

Control rules: the robot greets with ``EV HELLO lumi-link 1``; every command gets exactly
one reply line that never starts with ``EV ``; every unsolicited line starts with ``EV ``.
Because commands are sent one at a time (a lock), replies match commands by order.

Firmware notes that shape this client: the robot ignores empty lines and answers
``ERR line too long`` above 160 characters (both refused here before sending); slow
commands (``tone`` up to 3 s, ``level`` 1 s) delay the replies and events behind them,
hence the 5 s default reply timeout; ``ERR busy`` (8 commands queued) may come out of
order, which cannot happen here because only one command is ever outstanding.
"""
from __future__ import annotations

import asyncio
import json
import logging
import socket
import time
from collections import deque
from dataclasses import dataclass
from typing import AsyncIterator

from .audio import BYTES_PER_SECOND

log = logging.getLogger(__name__)

HELLO = "EV HELLO lumi-link 1"
MAX_LINE = 160  # longer lines get "ERR line too long" from the robot


class LinkError(Exception):
    """The robot is unreachable, timed out or answered something unusable."""


@dataclass(frozen=True)
class Event:
    """One unsolicited ``EV ...`` line. ``kind`` is the first word after EV (FACE, SPK, HELLO)."""

    kind: str
    args: tuple[str, ...]
    raw: str
    t: float  # monotonic arrival time

    @property
    def name(self) -> str:
        """FACE events: the event name (TAP, DOUBLE, ...); SPK events: START or END."""
        return self.args[0] if self.args else ""

    @staticmethod
    def parse(line: str, t: float) -> "Event":
        parts = line.split()
        return Event(kind=parts[1] if len(parts) > 1 else "", args=tuple(parts[2:]), raw=line, t=t)


@dataclass
class PlaybackResult:
    ended: bool  # True: EV SPK END arrived; False: timed out or was stopped
    t_end: float  # monotonic time of EV SPK END (or of the timeout)
    seconds: float  # audio duration written


class LumiLink:
    def __init__(
        self,
        host: str = "lumi-head.local",
        control_port: int = 8100,
        mic_port: int = 8101,
        speaker_port: int = 8102,
        reply_timeout: float = 5.0,
        connect_timeout: float = 5.0,
        reconnect_max_delay: float = 5.0,
        event_queue_size: int = 1000,
    ) -> None:
        self.host = host
        self.control_port = control_port
        self.mic_port = mic_port
        self.speaker_port = speaker_port
        self.reply_timeout = reply_timeout
        self.connect_timeout = connect_timeout
        self.reconnect_max_delay = reconnect_max_delay

        self.hello: str | None = None
        self.events: asyncio.Queue[Event] = asyncio.Queue(maxsize=event_queue_size)

        self._ctl_reader: asyncio.StreamReader | None = None
        self._ctl_writer: asyncio.StreamWriter | None = None
        self._ctl_task: asyncio.Task | None = None
        self._connected = asyncio.Event()
        self._cmd_lock = asyncio.Lock()
        self._pending: asyncio.Future[str] | None = None
        # Replies to commands that timed out still arrive later, in order; skip that many.
        self._stale_replies = 0
        self._closing = False

        self._spk_writer: asyncio.StreamWriter | None = None
        self._spk_lock = asyncio.Lock()
        self._spk_ready = asyncio.Event()  # cleared while a spk stop is completing
        self._spk_ready.set()
        self._spk_last_send = 0.0  # monotonic time of the last audio write
        self._spk_last_end = 0.0  # arrival time of the last EV SPK END

        # Every SPK event with a sequence number, so a playback only accepts events
        # that arrived after it began (a late END from an earlier utterance is ignored).
        self._spk_seq = 0
        self._spk_log: deque[tuple[int, str, float]] = deque(maxlen=64)
        self._spk_cond = asyncio.Condition()

    # ----------------------------------------------------------------- control

    async def connect(self) -> None:
        """Open the control and speaker connections (microphone opens on first read)."""
        self._closing = False
        await self._open_control()
        self._ctl_task = asyncio.create_task(self._control_loop(), name="lumi-control")
        await self._open_speaker()

    async def close(self) -> None:
        self._closing = True
        if self._ctl_task:
            self._ctl_task.cancel()
            try:
                await self._ctl_task
            except (asyncio.CancelledError, Exception):
                pass
        for w in (self._ctl_writer, self._spk_writer):
            if w is not None:
                w.close()
        self._ctl_writer = self._spk_writer = None
        self._connected.clear()

    @property
    def connected(self) -> bool:
        return self._connected.is_set()

    async def _open_control(self) -> None:
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.control_port), self.connect_timeout
            )
        except (OSError, asyncio.TimeoutError) as e:
            raise LinkError(f"control {self.host}:{self.control_port}: {e}") from e
        try:
            line = (await asyncio.wait_for(reader.readline(), self.connect_timeout)).decode(
                "utf-8", "replace"
            ).strip()
        except asyncio.TimeoutError as e:
            writer.close()
            raise LinkError("no hello line from the robot") from e
        if line != HELLO:
            # Keep going: a newer firmware may greet differently, the caller can inspect it.
            log.warning("unexpected hello %r (expected %r)", line, HELLO)
        self.hello = line
        self._ctl_reader, self._ctl_writer = reader, writer
        self._stale_replies = 0
        self._connected.set()
        self._put_event(Event.parse(line, time.monotonic()) if line.startswith("EV ") else
                        Event("HELLO", (line,), line, time.monotonic()))

    async def _control_loop(self) -> None:
        delay = 0.5
        while not self._closing:
            try:
                await self._read_control()
            except asyncio.CancelledError:
                raise
            except Exception as e:  # connection dropped
                log.warning("control link lost: %s", e)
            self._connected.clear()
            if self._pending and not self._pending.done():
                self._pending.set_exception(LinkError("control connection lost"))
            if self._closing:
                return
            # Reconnect with backoff; the robot may be rebooting or out of Wi-Fi.
            while not self._closing:
                await asyncio.sleep(delay)
                try:
                    await self._open_control()
                    delay = 0.5
                    log.info("control link back")
                    break
                except LinkError as e:
                    log.debug("reconnect failed: %s", e)
                    delay = min(delay * 2, self.reconnect_max_delay)

    async def _read_control(self) -> None:
        assert self._ctl_reader is not None
        while True:
            raw = await self._ctl_reader.readline()
            if not raw:
                raise LinkError("EOF")
            t = time.monotonic()
            line = raw.decode("utf-8", "replace").rstrip("\r\n")
            if not line:
                continue
            if line.startswith("EV "):
                ev = Event.parse(line, t)
                if ev.kind == "SPK":
                    async with self._spk_cond:
                        self._spk_seq += 1
                        self._spk_log.append((self._spk_seq, ev.name, t))
                        if ev.name == "END":
                            self._spk_last_end = t
                        self._spk_cond.notify_all()
                self._put_event(ev)
            elif self._stale_replies > 0:
                self._stale_replies -= 1
                log.debug("dropped late reply %r", line)
            elif self._pending is not None and not self._pending.done():
                self._pending.set_result(line)
            else:
                log.warning("reply without a command: %r", line)

    def _put_event(self, ev: Event) -> None:
        if self.events.full():
            self.events.get_nowait()  # nobody is reading: keep the newest events
        self.events.put_nowait(ev)

    async def command(self, line: str, timeout: float | None = None) -> str:
        """Send one command line and return its reply line."""
        if "\n" in line or not line.strip():
            raise ValueError("a command is one non-empty line (the robot ignores empty lines)")
        if len(line) > MAX_LINE:
            raise ValueError(f"command longer than {MAX_LINE} characters (robot: ERR line too long)")
        timeout = self.reply_timeout if timeout is None else timeout
        async with self._cmd_lock:
            try:
                await asyncio.wait_for(self._connected.wait(), timeout)
            except asyncio.TimeoutError as e:
                raise LinkError("robot not connected") from e
            assert self._ctl_writer is not None
            self._pending = asyncio.get_running_loop().create_future()
            try:
                self._ctl_writer.write(line.encode() + b"\n")
                await self._ctl_writer.drain()
                return await asyncio.wait_for(asyncio.shield(self._pending), timeout)
            except asyncio.TimeoutError as e:
                self._stale_replies += 1
                raise LinkError(f"no reply to {line!r} within {timeout} s") from e
            except OSError as e:
                raise LinkError(f"sending {line!r}: {e}") from e
            finally:
                self._pending = None

    async def command_json(self, line: str) -> dict:
        reply = await self.command(line)
        try:
            data = json.loads(reply)
        except json.JSONDecodeError as e:
            raise LinkError(f"{line!r}: expected JSON, got {reply!r}") from e
        if not isinstance(data, dict):
            raise LinkError(f"{line!r}: expected a JSON object, got {reply!r}")
        return data

    async def version(self) -> str:
        return await self.command("ver")

    async def status(self) -> dict:
        return await self.command_json("status")

    async def face(self, cmd: str) -> dict:
        """``face E happy``, ``face G -60 -60`` ... returns the robot's JSON reply."""
        return await self.command_json(f"face {cmd}")

    async def servo(self, deg: int) -> str:
        if not 30 <= deg <= 150:
            raise ValueError("servo range is 30..150 degrees")
        return await self.command(f"servo {deg}")

    async def volume(self, level: int) -> str:
        if not 0 <= level <= 100:
            raise ValueError("volume range is 0..100")
        return await self.command(f"vol {level}")

    async def speaker_state(self) -> dict:
        return await self.command_json("spk")

    # -------------------------------------------------------------- microphone

    async def mic_frames(self, frame_bytes: int = 640) -> AsyncIterator[tuple[bytes, float]]:
        """Yield ``(pcm, arrival_time)`` frames of exactly ``frame_bytes`` (default 20 ms).

        Reconnects by itself; whole frames keep the 16-bit samples aligned.
        """
        delay = 0.5
        while not self._closing:
            try:
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(self.host, self.mic_port), self.connect_timeout
                )
            except (OSError, asyncio.TimeoutError) as e:
                log.warning("mic connect failed: %s", e)
                await asyncio.sleep(delay)
                delay = min(delay * 2, self.reconnect_max_delay)
                continue
            delay = 0.5
            try:
                while True:
                    data = await reader.readexactly(frame_bytes)
                    yield data, time.monotonic()
            except (asyncio.IncompleteReadError, OSError) as e:
                log.warning("mic link lost: %s", e)
            finally:
                writer.close()

    # ----------------------------------------------------------------- speaker

    async def _open_speaker(self) -> None:
        try:
            _, writer = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.speaker_port), self.connect_timeout
            )
        except (OSError, asyncio.TimeoutError) as e:
            raise LinkError(f"speaker {self.host}:{self.speaker_port}: {e}") from e
        sock = writer.get_extra_info("socket")
        if sock is not None:
            # A small send buffer keeps back-pressure close to the robot's real buffer.
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 16384)
        self._spk_writer = writer

    async def send_audio(self, pcm: bytes, chunk: int = 3200) -> None:
        """Write PCM to the speaker port and wait for TCP to accept it (back-pressure).

        Written in 100 ms chunks so a cancel (barge-in) takes effect quickly. While a
        ``spk stop`` is being completed, new audio waits: the robot discards whatever
        arrives before its ``EV SPK END``.
        """
        await self._spk_ready.wait()
        async with self._spk_lock:
            if self._spk_writer is None or self._spk_writer.is_closing():
                await self._open_speaker()
            w = self._spk_writer
            assert w is not None
            try:
                for i in range(0, len(pcm), chunk):
                    w.write(pcm[i : i + chunk])
                    self._spk_last_send = time.monotonic()
                    await w.drain()
            except OSError as e:
                self._spk_writer = None
                raise LinkError(f"speaker write failed: {e}") from e

    def begin_playback(self, ahead_s: float = 0.5) -> "Playback":
        """Start one utterance; write it in pieces with ``Playback.write`` then ``finish``."""
        return Playback(self, self._spk_seq, ahead_s)

    async def play(self, pcm: bytes, timeout_margin: float = 3.0) -> PlaybackResult:
        """Send a whole utterance and return when ``EV SPK END`` arrives (or on timeout)."""
        pb = self.begin_playback()
        await pb.write(pcm)
        return await pb.finish(timeout_margin)

    async def stop_speaking(self, end_timeout: float = 1.5) -> str:
        """Barge-in: stop writing, ``spk stop``, then wait for the robot's ``EV SPK END``.

        Robot side (firmware): silence at once, discard what still arrives on 8102 until it
        has been quiet 100 ms (at most 1 s), then send ``EV SPK END``. If nothing was
        playing the reply is just ``OK`` and no event follows, hence the timeout. The
        speaker connection stays open. The caller must already have cancelled its writer;
        ``send_audio`` is held back until this returns.
        """
        self._spk_ready.clear()
        try:
            async with self._spk_lock:  # waits for a chunk write in progress to finish
                mark = self._spk_seq
                # No audio since the last END: nothing is playing, so no END will follow.
                expect_end = self._spk_last_send > self._spk_last_end
            reply = await self.command("spk stop")
            if expect_end:
                await self._wait_spk_end(mark, 0.0, time.monotonic() + end_timeout)
            return reply
        finally:
            self._spk_ready.set()
        self._spk_last_send = 0.0  # monotonic time of the last audio write
        self._spk_last_end = 0.0  # arrival time of the last EV SPK END

    async def _wait_spk_end(self, after_seq: int, not_before: float, deadline: float) -> float | None:
        """Monotonic time of the first SPK END with seq > after_seq at or after not_before."""
        async with self._spk_cond:
            while True:
                for seq, kind, t in self._spk_log:
                    if seq > after_seq and kind == "END" and t >= not_before:
                        return t
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return None
                try:
                    await asyncio.wait_for(self._spk_cond.wait(), remaining)
                except asyncio.TimeoutError:
                    return None


@dataclass
class Playback:
    """One utterance sent to the speaker, possibly in several pieces (one per sentence).

    Writes are paced to stay at most ``ahead_s`` in front of the estimated play position.
    Without pacing the PC's kernel send buffer swallows seconds of audio at once, so a
    face command sent "with" a sentence would show long before the sentence is heard and
    a barge-in would have more audio to throw away.
    """

    link: LumiLink
    mark: int  # SPK sequence number when the utterance began
    ahead_s: float = 0.5  # below the robot's 1 s buffer; margin for Wi-Fi jitter
    first_write: float | None = None
    bytes_written: int = 0
    _clock0: float = 0.0  # estimated time the robot started playing byte 0

    async def write(self, pcm: bytes, chunk: int = 3200) -> None:
        if not pcm:
            return
        now = time.monotonic()
        if self.first_write is None:
            self.first_write = self._clock0 = now
        for i in range(0, len(pcm), chunk):
            offset = self.bytes_written / BYTES_PER_SECOND
            now = time.monotonic()
            if now > self._clock0 + offset:
                # We fell behind (slow synthesis): the robot ran dry and restarts later.
                self._clock0 = now - offset
            wait = self._clock0 + offset - self.ahead_s - now
            if wait > 0:
                await asyncio.sleep(wait)
            piece = pcm[i : i + chunk]
            await self.link.send_audio(piece)
            self.bytes_written += len(piece)

    async def finish(self, timeout_margin: float = 3.0) -> PlaybackResult:
        seconds = self.bytes_written / BYTES_PER_SECOND
        if self.first_write is None:
            return PlaybackResult(True, time.monotonic(), 0.0)
        # Playback cannot end before the audio had time to play. An END earlier than that
        # is from a buffer underrun between sentences (the robot ran dry while the PC was
        # still synthesising), not from the end of this utterance.
        not_before = self._clock0 + seconds - 0.25
        # After the last write the robot still holds up to about 1 s of audio.
        deadline = max(not_before, time.monotonic()) + 1.0 + timeout_margin
        t = await self.link._wait_spk_end(self.mark, not_before, deadline)
        if t is None:
            log.warning("no EV SPK END for %.2f s of audio; timed out", seconds)
            return PlaybackResult(False, time.monotonic(), seconds)
        return PlaybackResult(True, t, seconds)
