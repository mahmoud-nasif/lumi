"""Servo and speaker health check over Wi-Fi (no USB), with a measurement instead of an opinion where one is possible.

    uv run python hw_check.py                   # servo, then speaker, then both loaded together
    uv run python hw_check.py --servo           # only the servo (head or horn must be free to move 90 -> 60 -> 120 -> 90)
    uv run python hw_check.py --speaker         # only the speaker

Servo: each target is commanded, held, and read back (the SG90 has no position feedback: this proves the command path and the
software limits, not the horn; the owner's eye proves the horn). The XIAO must not reset or brown out during the moves.
Speaker: loud tones of 440, 1000 and 2500 Hz (the firmware's cap, 60 % of full scale) go through the amp and the XIAO's own microphone
listens. The energy in the tone's own frequency band must rise 12 dB above the same band in the silence before it; no tone in the mic = no
sound from the speaker, or the speaker is far from the microphone (the test prints the number it saw). Underruns of the speaker buffer must stay 0.
Both together (servo sweeping while a loud tone plays) is the worst case for the 5 V rail: no reset allowed.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time

import numpy as np

import lumi_conf  # noqa: F401  (loads firmware/config/.env)
from lumi_app.audio import SAMPLE_RATE, level_dbfs, pcm_to_float, tone
from lumi_app.link import LinkError, LumiLink

MIN_TONE_ABOVE_SILENCE_DB = 12.0   # energy in the tone's own frequency band during the tone minus the same band in silence
BAND_HZ = 40.0                     # half width of that band


class Report:
    def __init__(self) -> None:
        self.failed = 0

    def step(self, name: str, ok: bool, detail: str = "") -> bool:
        if not ok:
            self.failed += 1
        print(f"{'PASS' if ok else 'FAIL'}  {name}{'  - ' + detail if detail else ''}", flush=True)
        return ok


def band_db(pcm: bytes, hz: float) -> float:
    """Energy (dB) of the signal in a narrow band around hz. A played tone shows up here; room noise and the 100/120 Hz hum do not."""
    x = pcm_to_float(pcm)
    if len(x) < 2048:
        return -200.0
    x = x - np.mean(x)
    spec = np.abs(np.fft.rfft(x * np.hanning(len(x)))) / len(x)
    f = np.fft.rfftfreq(len(x), 1.0 / SAMPLE_RATE)
    band = (f > hz - BAND_HZ) & (f < hz + BAND_HZ)
    return float(20 * np.log10(np.sqrt(np.mean(spec[band] ** 2)) + 1e-12))


class MicRecorder:
    """Keeps the microphone stream running and cuts it into labelled pieces."""

    def __init__(self, link: LumiLink) -> None:
        self.link = link
        self.buf = bytearray()
        self.task: asyncio.Task | None = None

    async def start(self) -> None:
        self.task = asyncio.create_task(self._run())
        await asyncio.sleep(1.0)

    async def _run(self) -> None:
        frames = self.link.mic_frames()
        try:
            async for frame, _ in frames:
                self.buf.extend(frame)
        finally:
            await frames.aclose()

    def mark(self) -> int:
        return len(self.buf)

    def since(self, mark: int) -> bytes:
        return bytes(self.buf[mark:])

    async def stop(self) -> None:
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass


async def servo_check(link: LumiLink, r: Report) -> None:
    st0 = await link.status()
    await link.command("servo speed 40")
    for deg in (90, 60, 120, 90):
        reply = await link.command(f"servo {deg}")
        await asyncio.sleep(0.9 + abs(deg - 90) / 40.0 + 0.5)  # travel time at 40 deg/s plus a hold
        state = await link.command_json("servo")
        pos, target = state.get("servo_pos", -1), state.get("servo_target", -1)
        r.step(f"servo to {deg} deg: commanded, reached, pulses running", reply.startswith("OK") and state.get("servo_active") is True and abs(pos - deg) <= 1.5 and abs(target - deg) <= 0.5,
               f"reply '{reply}', state pos {pos} target {target}")
    refused = await link.command("servo 10")
    r.step("software limits: 10 deg is refused or clamped to 30..150", (refused.startswith("ERR") or "limits" in refused) and (await link.command_json("servo")).get("servo_target", 0) >= 30, refused)
    await link.command("servo 90")
    await asyncio.sleep(1.5)
    off = await link.command("servo off")
    state = await link.command_json("servo")
    r.step("servo off: no pulses (it stops humming and can be turned by hand)", off.startswith("OK") and state.get("servo_active") is False, off)
    st1 = await link.status()
    r.step("no XIAO reset or brown-out during the servo moves", st1["uptime_s"] >= st0["uptime_s"] and st1["reset_reason"] == st0["reset_reason"],
           f"uptime {st0['uptime_s']} -> {st1['uptime_s']} s, reset reason {st1['reset_reason']}")


async def speaker_check(link: LumiLink, r: Report) -> None:
    st0 = await link.status()
    rec = MicRecorder(link)
    await rec.start()
    try:
        spk0 = await link.command_json("spk")
        await link.volume(100)  # 100 = the firmware's cap of 60 % of full scale: loud, so that a speaker away from the microphone still shows
        m = rec.mark()
        await asyncio.sleep(1.5)
        silence = rec.since(m)
        sil_rms, _ = level_dbfs(silence)
        print(f"      silence in the microphone: {sil_rms:.1f} dBFS (RMS); the tones that follow are loud")
        for hz in (440, 1000, 2500):
            m = rec.mark()
            res = await link.play(tone(hz, 2.0, 0.9))
            await asyncio.sleep(0.3)
            heard = rec.since(m)
            mid = heard[SAMPLE_RATE: 3 * SAMPLE_RATE]  # bytes: skips the first 0.5 s (start) and keeps one second of the tone
            gain = band_db(mid, hz) - band_db(silence, hz)
            r.step(f"{hz} Hz tone: speaker finished, tone is in the microphone", res.ended and gain >= MIN_TONE_ABOVE_SILENCE_DB,
                   f"{gain:+.1f} dB over silence in the {hz} Hz band (needs {MIN_TONE_ABOVE_SILENCE_DB:+.0f}), end event {'yes' if res.ended else 'NO'}")
        await link.volume(40)
        spk = await link.command_json("spk")
        r.step("speaker buffer never ran dry during the tones", spk.get("underruns", 1) == spk0.get("underruns", 0), f"underruns {spk0.get('underruns')} -> {spk.get('underruns')}")
        await asyncio.sleep(2.5)
        spk = await link.command_json("spk")
        r.step("amp muted again after the sound (no hiss left on)", spk.get("amp_on") is False, f"amp_on {spk.get('amp_on')}")
    finally:
        await rec.stop()
    st1 = await link.status()
    r.step("no XIAO reset or brown-out during the tones", st1["uptime_s"] >= st0["uptime_s"] and st1["reset_reason"] == st0["reset_reason"],
           f"uptime {st0['uptime_s']} -> {st1['uptime_s']} s")


async def loaded_check(link: LumiLink, r: Report) -> None:
    """Servo sweeping while a loud tone plays and the face changes: the worst case for the 5 V rail."""
    st0 = await link.status()
    await link.volume(100)  # 100 means 60 % of full scale, the firmware's hard cap
    await link.command("servo speed 80")
    async def sweep() -> None:
        for deg in (60, 120, 60, 120, 90):
            await link.command(f"servo {deg}")
            await asyncio.sleep(0.9)
    async def faces() -> None:
        for e in ("happy", "surprised", "angry", "laugh", "neutral"):
            await link.face(f"E {e}")
            await asyncio.sleep(0.8)
    t = asyncio.create_task(sweep())
    f = asyncio.create_task(faces())
    res = await link.play(tone(500, 4.0, 0.9))
    await asyncio.gather(t, f)
    await link.command("servo off")
    await link.volume(40)
    await asyncio.sleep(1.0)
    st1 = await link.status()
    spk = await link.command_json("spk")
    r.step("loud tone + servo sweep + face changes together: speaker finished", res.ended, f"underruns {spk.get('underruns')}")
    r.step("no XIAO reset or brown-out under that load (5 V rail holds)", st1["uptime_s"] >= st0["uptime_s"] and st1["reset_reason"] == st0["reset_reason"],
           f"uptime {st0['uptime_s']} -> {st1['uptime_s']} s, reset reason {st1['reset_reason']}")
    ping = json.loads(await link.command("uart ping 100", timeout=20.0))["uart_ping"]
    r.step("UART link to the face board still clean after the load", bool(ping.get("pass")), f"ok {ping.get('ok')}/{ping.get('sent')}")


async def run(a: argparse.Namespace) -> int:
    r = Report()
    link = LumiLink(a.host, a.control_port, a.mic_port, a.speaker_port)
    try:
        await link.connect()
    except LinkError as e:
        r.step("XIAO reachable", False, str(e))
        return 1
    try:
        both = not (a.servo or a.speaker)
        if a.servo or both:
            print("--- servo (it will move 90 -> 60 -> 120 -> 90 degrees slowly)", flush=True)
            await servo_check(link, r)
        if a.speaker or both:
            print("--- speaker (three loud tones at the firmware cap, the microphone listens)", flush=True)
            await speaker_check(link, r)
        if both:
            print("--- both together (loud tone, servo sweep, face changes)", flush=True)
            await loaded_check(link, r)
    except LinkError as e:
        r.step("check ran to the end", False, str(e))
    finally:
        await link.close()
    print("ALL PASS" if not r.failed else f"{r.failed} step(s) FAILED", flush=True)
    return 1 if r.failed else 0


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default=__import__("os").environ.get("LUMI_HOST", "lumi-head.local"))
    ap.add_argument("--control-port", type=int, default=8100)
    ap.add_argument("--mic-port", type=int, default=8101)
    ap.add_argument("--speaker-port", type=int, default=8102)
    ap.add_argument("--servo", action="store_true", help="only the servo")
    ap.add_argument("--speaker", action="store_true", help="only the speaker")
    sys.exit(asyncio.run(run(ap.parse_args())))


if __name__ == "__main__":
    main()
