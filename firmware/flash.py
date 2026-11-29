#!/usr/bin/env python3
"""Build, flash and monitor one of the boards from WSL2 through the Windows side (WSL2 cannot see USB without usbipd).

    python3 firmware/flash.py xiao              # build firmware/xiao_head, flash the board whose USB serial number is XIAO_SERIAL, monitor 25 s
    python3 firmware/flash.py face              # the same for firmware/face_board and FACE_SERIAL (its USB-C port labelled "USB")
    python3 firmware/flash.py xiao --list       # only list the Windows serial ports and their USB serial numbers
    python3 firmware/flash.py xiao --no-build --monitor 60 --send ver --send status

The serial numbers and all secrets come from firmware/config/.env. The board is found by serial number, never by COM number.
Needs Windows Python (the `py` launcher); esptool is installed for the user (pip --user) on first use. The images are copied to a
temporary folder on Windows for the flash and deleted afterwards (the XIAO image contains the Wi-Fi details and the update password).
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "config"))
import lumi_env  # noqa: E402

PS = "/mnt/c/WINDOWS/System32/WindowsPowerShell/v1.0/powershell.exe"
PIO = Path.home() / ".local" / "bin" / "pio"
BOOT_APP0 = Path.home() / ".platformio/packages/framework-arduinoespressif32/tools/partitions/boot_app0.bin"
ESPTOOL = "5.4.0"  # the version PlatformIO's own tool-esptool has
BOARDS = {
    "xiao": dict(dir=HERE / "xiao_head", env="seeed_xiao_esp32s3", serial_key="XIAO_SERIAL", flash_size="8MB"),
    "face": dict(dir=HERE / "face_board", env="face_board", serial_key="FACE_SERIAL", flash_size="16MB"),
}
MONITOR = """
import sys, time, serial
port, secs, cmds = sys.argv[1], float(sys.argv[2]), sys.argv[3:]
t0 = time.time(); s = None
while time.time() - t0 < 15 and s is None:
    try:
        s = serial.Serial(); s.port = port; s.baudrate = 115200; s.dtr = True; s.rts = False; s.timeout = 0.2; s.open()
    except Exception:
        s = None; time.sleep(0.5)
if s is None:
    print("could not open", port); sys.exit(2)
end = time.time() + secs; sent = False
while time.time() < end:
    data = s.read(4096)
    if data: sys.stdout.write(data.decode("utf-8", "replace")); sys.stdout.flush()
    if cmds and not sent and time.time() > t0 + 3:
        for c in cmds: s.write((c + "\\n").encode()); time.sleep(1.5)
        sent = True
"""


def ps(command: str, check: bool = True, quiet: bool = False) -> subprocess.CompletedProcess:
    r = subprocess.run([PS, "-NoProfile", "-Command", command], capture_output=quiet, text=True)
    if check and r.returncode != 0:
        raise SystemExit(f"Windows command failed ({r.returncode}): {command[:100]}\n{(r.stdout or '')[-400:]}{(r.stderr or '')[-400:]}")
    return r


def ports() -> list[dict]:
    r = ps("py -c \"import serial.tools.list_ports as l,json;print(json.dumps([dict(device=p.device,serial=p.serial_number,vid=p.vid,pid=p.pid) "
           "for p in l.comports()]))\"", check=False, quiet=True)
    if r.returncode != 0:
        ps(f"py -m pip install --user --quiet esptool=={ESPTOOL}")  # brings pyserial too
        r = ps("py -c \"import serial.tools.list_ports as l,json;print(json.dumps([dict(device=p.device,serial=p.serial_number,vid=p.vid,pid=p.pid) "
               "for p in l.comports()]))\"", quiet=True)
    return json.loads(r.stdout.strip().splitlines()[-1])


def find_port(serial_number: str) -> str | None:
    want = serial_number.replace(":", "").lower()
    for p in ports():
        if p["serial"] and p["serial"].replace(":", "").lower() == want:
            return p["device"]
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("board", choices=list(BOARDS))
    ap.add_argument("--list", action="store_true", help="only list the Windows serial ports")
    ap.add_argument("--no-build", action="store_true")
    ap.add_argument("--monitor", type=float, default=25.0, help="seconds to read the serial output after the flash (0 = none)")
    ap.add_argument("--send", action="append", default=[], help="a command line to send to the board during the monitor (repeatable)")
    a = ap.parse_args()
    b = BOARDS[a.board]
    conf = lumi_env.read()

    if a.list:
        for p in ports():
            print(p)
        return 0
    serial_number = conf.get(b["serial_key"], "")
    if not serial_number:
        print(f"FAIL  {b['serial_key']} is not set in firmware/config/.env")
        return 1

    if not a.no_build:
        print(f"== build {b['dir'].name}", flush=True)
        r = subprocess.run([str(PIO), "run", "-e", b["env"]], cwd=b["dir"])
        if r.returncode != 0:
            print("FAIL  build failed")
            return 1
    out = b["dir"] / ".pio" / "build" / b["env"]
    images = {"0x0000": out / "bootloader.bin", "0x8000": out / "partitions.bin", "0xe000": BOOT_APP0, "0x10000": out / "firmware.bin"}
    for f in images.values():
        if not f.is_file():
            print(f"FAIL  {f} is missing")
            return 1

    port = find_port(serial_number)
    if not port:
        where = "the USB-C port labelled \"USB\" (the native one) of the face board" if a.board == "face" else "the XIAO's USB-C port"
        print(f"FAIL  no board with USB serial number {serial_number} on this PC. Plug in {where} (not the one labelled \"UART\").")
        return 1
    print(f"== {a.board}: serial number {serial_number} is {port}", flush=True)

    win_tmp = subprocess.run(["wslpath", "-u", ps("$env:TEMP", quiet=True).stdout.strip()], capture_output=True, text=True).stdout.strip()
    work = Path(win_tmp) / "lumi_flash" / a.board
    try:
        work.mkdir(parents=True, exist_ok=True)
        names = {}
        for off, f in images.items():
            shutil.copy(f, work / f.name)
            names[off] = f.name
        (work / "mon.py").write_text(MONITOR)
        args = " ".join(f"{off} {name}" for off, name in names.items())
        cmd = (f"cd $env:TEMP\\lumi_flash\\{a.board}; py -m esptool --chip esp32s3 --port {port} --baud 460800 --before default-reset "
               f"--after hard-reset write-flash -z --flash-mode dio --flash-freq 80m --flash-size {b['flash_size']} {args}")
        print("== flash", flush=True)
        if ps(cmd, check=False).returncode != 0:
            print("FAIL  esptool reported an error (hold BOOT while plugging in for the ROM bootloader if the board does not respond)")
            return 1
        if a.monitor > 0:
            print(f"== monitor {a.monitor:g} s on {port}", flush=True)
            sends = " ".join(f"'{c}'" for c in a.send)
            ps(f"cd $env:TEMP\\lumi_flash\\{a.board}; py mon.py {port} {a.monitor} {sends}", check=False)
    finally:
        shutil.rmtree(work, ignore_errors=True)  # the images hold secrets
    print("flash done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
