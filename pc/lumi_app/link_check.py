"""Check a robot (or fake_head.py) against Lumi link v1, step by step.

    uv run python link_check.py                      # lumi-head.local
    uv run python link_check.py --host 127.0.0.1     # fake_head.py

Prints PASS or FAIL per step and exits non-zero if any step failed.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time

import lumi_conf  # noqa: F401  (loads firmware/config/.env)
from lumi_app.audio import BYTES_PER_SECOND, level_dbfs, tone
from lumi_app.link import HELLO, LinkError, LumiLink


class Report:
    def __init__(self) -> None:
        self.failed = 0

    def step(self, name: str, ok: bool, detail: str = "") -> bool:
        if not ok:
            self.failed += 1
        print(f"{'PASS' if ok else 'FAIL'}  {name}{'  - ' + detail if detail else ''}", flush=True)
        return ok


async def check(host: str, ports: tuple[int, int, int], mic_seconds: float = 5.0,
                face_pause: float = 1.0) -> int:
    r = Report()
    link = LumiLink(host, *ports)

    try:
        await link.connect()
    except LinkError as e:
        r.step("connect control + speaker", False, str(e))
        return 1
    try:
        r.step("hello line", link.hello == HELLO, repr(link.hello))

        try:
            v = await link.version()
            r.step("ver", v.startswith("OK lumi-head link 1"), repr(v))
        except LinkError as e:
            r.step("ver", False, str(e))

        try:
            st = await link.status()
            r.step("status (JSON)", True, json.dumps(st)[:160])
        except LinkError as e:
            r.step("status (JSON)", False, str(e))

        # Microphone: read a fixed time and report amount and level.
        got = bytearray()
        t0 = time.monotonic()
        try:
            async def read_mic() -> None:
                frames = link.mic_frames()
                try:
                    async for frame, _ in frames:
                        got.extend(frame)
                        if time.monotonic() - t0 >= mic_seconds:
                            return
                finally:
                    await frames.aclose()  # close the mic socket now, not at garbage collection
            await asyncio.wait_for(read_mic(), mic_seconds + 5)
        except asyncio.TimeoutError:
            pass
        expected = int(mic_seconds * BYTES_PER_SECOND)
        rms, peak = level_dbfs(bytes(got))
        ok = len(got) >= 0.8 * expected and peak > -120
        r.step(f"mic {mic_seconds:g} s", ok,
               f"{len(got)} bytes (expected about {expected}), level RMS {rms:.1f} dBFS, peak {peak:.1f} dBFS")

        # Speaker: a 1 s tone, then wait for EV SPK END.
        try:
            t0 = time.monotonic()
            res = await link.play(tone(440, 1.0, 0.25))
            r.step("speaker 1 s tone + EV SPK END", res.ended,
                   f"END after {res.t_end - t0:.2f} s" if res.ended else "no EV SPK END (timed out)")
        except LinkError as e:
            r.step("speaker 1 s tone + EV SPK END", False, str(e))

        for cmd in ("E happy", "E neutral"):
            try:
                reply = await link.face(cmd)
                r.step(f"face {cmd}", reply.get("ok") is True, json.dumps(reply))
            except LinkError as e:
                r.step(f"face {cmd}", False, str(e))
            await asyncio.sleep(face_pause)  # long enough to see the face change
    finally:
        await link.close()

    print("ALL PASS" if not r.failed else f"{r.failed} step(s) FAILED", flush=True)
    return 1 if r.failed else 0


def main() -> None:
    p = argparse.ArgumentParser(description="Lumi link v1 check")
    p.add_argument("--host", default=__import__("os").environ.get("LUMI_HOST", "lumi-head.local"))
    p.add_argument("--control-port", type=int, default=8100)
    p.add_argument("--mic-port", type=int, default=8101)
    p.add_argument("--speaker-port", type=int, default=8102)
    p.add_argument("--mic-seconds", type=float, default=5.0)
    a = p.parse_args()
    code = asyncio.run(check(a.host, (a.control_port, a.mic_port, a.speaker_port), a.mic_seconds))
    sys.exit(code)


if __name__ == "__main__":
    main()
