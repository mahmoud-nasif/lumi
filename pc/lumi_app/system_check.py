"""Whole-robot check over Wi-Fi: XIAO, UART link, face board, speaker, servo, update readiness. No USB cable needed.

    python3 system_check.py                       # everything that needs no one in front of the robot
    python3 system_check.py --looks --tone --servo   # plus the steps a person has to watch or hear (answer y/n)
    python3 system_check.py --host 192.168.x.y --ota-password ...    # name or address; --ota-password only when it is not in LUMI_OTA_PASSWORD

Each step prints PASS, FAIL or WARN. Exit code 0 when nothing FAILED. A WARN is something to know about, not a defect
(for example a face board without the update code, which is the case until it has been flashed once over USB).
Requirements checked: PLAN.md section 3 (T4 speaker, T6 face, T7 UART link, T8 servo) and the update readiness of both boards.
Run it from this folder:  uv run python system_check.py
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys

import lumi_conf  # noqa: F401  (loads firmware/config/.env)
import face_ota
from lumi_app.link import LinkError, LumiLink

LOOKS = ["neutral", "happy", "love", "surprised", "sad", "angry", "sleepy", "dizzy", "wink", "cool", "laugh"]
FACE_MIN_FPS = 15.0  # T6 measured 19 to 29 fps with the glass look; the visor look is not measured on the board yet


class Report:
    def __init__(self) -> None:
        self.failed = 0
        self.warned = 0

    def step(self, name: str, ok: bool, detail: str = "", warn: bool = False) -> bool:
        tag = "PASS" if ok else ("WARN" if warn else "FAIL")
        if not ok and not warn:
            self.failed += 1
        if not ok and warn:
            self.warned += 1
        print(f"{tag}  {name}{'  - ' + detail if detail else ''}", flush=True)
        return ok


def ask(question: str) -> bool:
    if not sys.stdin.isatty():
        return False
    return input(f"      {question} [y/n] ").strip().lower().startswith("y")


async def uart_ping(link: LumiLink, n: int = 200) -> dict:
    return json.loads(await link.command(f"uart ping {n}", timeout=30.0))["uart_ping"]


async def run(a: argparse.Namespace) -> int:
    r = Report()
    link = LumiLink(a.host, a.control_port, a.mic_port, a.speaker_port)
    try:
        await link.connect()
    except LinkError as e:
        r.step("XIAO reachable on the control port", False, f"{e}. Same network? Is it powered? (WSL2: use the robot's IP and mirrored networking)")
        return 1
    try:
        r.step("XIAO reachable on the control port", True, link.hello or "")
        # ---- XIAO
        st = await link.status()
        r.step("Wi-Fi up", bool(st.get("wifi")), f"rssi {st.get('rssi')} dBm")
        r.step("camera initialised", bool(st.get("camera_ok")), f"sensor {st.get('sensor')}", warn=False)
        r.step("last XIAO reset was not a brown-out or crash", st.get("reset_reason") in ("power_on", "software", "usb", "external"),
               f"reset_reason {st.get('reset_reason')}: a brown-out means the 5 V rail sags (check the supply, the diode and the 1000 uF)")
        up0 = st.get("uptime_s", 0)
        # ---- UART link and face board
        ver = (await link.face("VER")).get("reply", "")
        r.step("face board answers VER over the UART", str(ver).startswith("OK face_board"), str(ver))
        has_ota = " ota" in str(ver)
        r.step("face board firmware has the update code", has_ota,
               "flash firmware/face_board once over USB (visor faces + update code), then updates go through face_ota.py", warn=True)
        stat = str((await link.face("STAT")).get("reply", ""))
        m = re.search(r"fps=([0-9.]+)", stat)
        r.step(f"face renders at >= {FACE_MIN_FPS:g} fps", bool(m) and float(m.group(1)) >= FACE_MIN_FPS, stat[:90], warn=True)
        p = await uart_ping(link)
        r.step("UART link at 115200, 200 of 200 echoes", bool(p.get("pass")), f"ok {p.get('ok')}/{p.get('sent')} timeouts {p.get('timeout')} rtt_avg {p.get('rtt_avg_us')} us")
        if p.get("pass"):
            await link.command("uart baud 921600", timeout=5.0)
            try:
                p2 = await uart_ping(link)
                r.step("UART link at 921600 (the speed of a face board update)", bool(p2.get("pass")),
                       f"ok {p2.get('ok')}/{p2.get('sent')} rtt_avg {p2.get('rtt_avg_us')} us", warn=True)
            finally:
                await link.command("uart baud 115200", timeout=5.0)
        # ---- update readiness
        r.step("XIAO built with the update password (own update and face board update)", bool(st.get("ota")),
               "build with LUMI_OTA_PASSWORD set and flash once over USB", warn=True)
        try:
            info = await asyncio.get_running_loop().run_in_executor(None, face_ota.status, a.host)
            r.step("XIAO serves /face_ota (face board update)", bool(info.get("face_ota")) and bool(info.get("enabled")),
                   "enabled" if info.get("enabled") else "route present, password missing in the build", warn=True)
        except face_ota.OtaError as e:
            r.step("XIAO serves /face_ota (face board update)", False, str(e), warn=True)
        # ---- things a person watches or listens to
        if a.looks:
            for name in LOOKS:
                rep = await link.face(f"E {name}")
                r.step(f"face {name}", rep.get("ok") is True, str(rep.get("reply", "")))
                await asyncio.sleep(1.5)
            await link.face("E neutral")
            r.step("the eleven faces are the visor set (dark navy visor, ring eyes)", ask("Did the faces look like the agreed visor set?"),
                   "not checked: no terminal to ask on" if not sys.stdin.isatty() else "", warn=not sys.stdin.isatty())
        if a.tone:
            reply = await link.command("tone 440 700 25", timeout=10.0)
            r.step("tone command accepted", reply.startswith("OK"), reply)
            r.step("a clean 440 Hz tone is heard, no crackle, no reset (T4)", ask("Did you hear a clean tone?"),
                   "not checked: no terminal to ask on" if not sys.stdin.isatty() else "", warn=not sys.stdin.isatty())
        if a.servo:
            print("      servo: it moves 90 -> 70 -> 110 -> 90 degrees slowly; keep the horn free")
            await link.command("servo speed 40")
            for deg in (90, 70, 110, 90):
                reply = await link.command(f"servo {deg}")
                r.step(f"servo to {deg} degrees accepted", reply.startswith("OK"), reply)
                await asyncio.sleep(2.0)
            r.step("servo moved as commanded and did not stall (T8)", ask("Did it move smoothly to both sides and back?"),
                   "not checked: no terminal to ask on" if not sys.stdin.isatty() else "", warn=not sys.stdin.isatty())
            await link.command("servo off")
        # ---- the rail held through all of it
        st2 = await link.status()
        r.step("no XIAO reset during the check", st2.get("uptime_s", 0) >= up0 and st2.get("reset_reason") == st.get("reset_reason"),
               f"uptime {up0} s -> {st2.get('uptime_s')} s")
        p3 = await uart_ping(link, 50)
        r.step("UART link still clean at the end", bool(p3.get("pass")), f"ok {p3.get('ok')}/{p3.get('sent')}")
    except LinkError as e:
        r.step("check ran to the end", False, str(e))
    finally:
        await link.close()
    print("ALL PASS" if not r.failed and not r.warned else f"{r.failed} FAILED, {r.warned} WARN", flush=True)
    return 1 if r.failed else 0


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default=__import__("os").environ.get("LUMI_HOST", "lumi-head.local"))
    ap.add_argument("--control-port", type=int, default=8100)
    ap.add_argument("--mic-port", type=int, default=8101)
    ap.add_argument("--speaker-port", type=int, default=8102)
    ap.add_argument("--looks", action="store_true", help="show the eleven faces one by one and ask whether they are the visor set")
    ap.add_argument("--tone", action="store_true", help="play a quiet test tone and ask whether it was clean (amp + speaker)")
    ap.add_argument("--servo", action="store_true", help="move the servo 90-70-110-90 slowly (head or horn must be free to move)")
    sys.exit(asyncio.run(run(ap.parse_args())))


if __name__ == "__main__":
    main()
