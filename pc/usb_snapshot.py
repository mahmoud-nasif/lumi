#!/usr/bin/env python3
"""Grab JPEGs from the XIAO over USB (no Wi-Fi needed), save them and print image numbers.

    .venv/bin/python usb_snapshot.py                     one VGA frame
    .venv/bin/python usb_snapshot.py --fs hd --q 10      one 720p frame at quality 10
    .venv/bin/python usb_snapshot.py --sweep             one frame at each common size

Frames go to pc/captures/. Close `pio device monitor` first: only one program can hold the port.
"""
import argparse
import json
import pathlib
import time

import cv2
import numpy as np
import serial

CAPTURES = pathlib.Path(__file__).parent / "captures"
SWEEP_SIZES = ["qvga", "vga", "svga", "hd", "uxga"]
SETTLE_S = 0.6  # frames already in the buffers still have the old size


def open_port(port):
    """Open with pyserial's defaults: the board keeps running (uptime_s carries on). Forcing DTR and RTS low before opening reset it."""
    return serial.Serial(port, 115200, timeout=0.2)


def command(s, text, wait_for=None, timeout=3.0):
    """Send one command line and return the first reply line that starts with wait_for (any line if None)."""
    s.reset_input_buffer()
    s.write((text + "\n").encode())
    end = time.time() + timeout
    while time.time() < end:
        line = s.readline().decode("utf-8", "replace").strip()
        if line and (wait_for is None or line.startswith(wait_for)):
            return line
    raise TimeoutError(f"no reply to {text!r}")


def read_exact(s, count, timeout=10.0):
    data = bytearray()
    end = time.time() + timeout
    while len(data) < count:
        if time.time() > end:
            raise TimeoutError(f"got {len(data)} of {count} bytes")
        data += s.read(count - len(data))
    return bytes(data)


def snap(s):
    """Ask for one frame. Returns (jpeg bytes, seconds taken)."""
    s.reset_input_buffer()
    start = time.time()
    s.write(b"snap\n")
    end = start + 5.0
    while True:
        if time.time() > end:
            raise TimeoutError("no JPEG header")
        line = s.readline().decode("utf-8", "replace").strip()
        if line.startswith("ERR"):
            raise RuntimeError(line)
        if line.startswith("JPEG "):
            size = int(line.split()[1])
            break
    jpeg = read_exact(s, size)
    elapsed = time.time() - start
    if s.read(5) != b"\nEND\n":
        raise RuntimeError("frame end marker missing: the transfer lost bytes")
    return jpeg, elapsed


def describe(jpeg):
    """Image numbers, so a frame can be judged without opening it. Returns a dict, or None if it does not decode."""
    image = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        return None
    grey = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    return {
        "width": image.shape[1],
        "height": image.shape[0],
        "brightness": float(grey.mean()),       # 0..255, too dark below about 40, blown out above about 215
        "contrast": float(grey.std()),          # near 0 means a flat image (lens covered, or a failed sensor)
        "sharpness": float(cv2.Laplacian(grey, cv2.CV_64F).var()),  # higher is sharper; only compare frames of the same scene and size
        "clipped_pct": float((grey >= 250).mean() * 100),
    }


def grab(s, sensor, size, quality):
    if command(s, f"fs {size}", wait_for=("OK", "ERR")) != "OK":
        print(f"{size:>5}: refused by the sensor")
        return
    if command(s, f"q {quality}", wait_for=("OK", "ERR")) != "OK":
        raise RuntimeError(f"quality {quality} refused")
    time.sleep(SETTLE_S)
    snap(s)  # discard: may still be the previous size
    jpeg, elapsed = snap(s)
    info = describe(jpeg)
    if info is None:
        print(f"{size:>5}: {len(jpeg)} bytes that do NOT decode as JPEG")
        return
    CAPTURES.mkdir(exist_ok=True)
    path = CAPTURES / f"{time.strftime('%Y%m%d_%H%M%S')}_{sensor}_{size}_q{quality}.jpg"
    path.write_bytes(jpeg)
    print(
        f"{size:>5}: {info['width']}x{info['height']}  {len(jpeg) / 1024:6.1f} kB  brightness {info['brightness']:5.1f}  contrast {info['contrast']:5.1f}"
        f"  sharpness {info['sharpness']:7.1f}  clipped {info['clipped_pct']:4.1f}%  USB {elapsed:.2f} s  -> {path}"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", default="/dev/ttyACM0")
    parser.add_argument("--fs", default="vga", help="qvga vga svga xga hd sxga uxga")
    parser.add_argument("--q", type=int, default=12, help="JPEG quality 4..63, lower is better")
    parser.add_argument("--sweep", action="store_true", help="one frame at each of: " + " ".join(SWEEP_SIZES))
    args = parser.parse_args()

    with open_port(args.port) as s:
        status = json.loads(command(s, "status", wait_for="{"))
        print(f"sensor {status['sensor']} ({status['pid']}), chip {status['chip_temp_c']} C, uptime {status['uptime_s']} s, reset reason {status['reset_reason']}")
        if not status["camera_ok"]:
            raise SystemExit(f"camera not found, init error {status['camera_err']}: check the camera board with USB unplugged")
        for size in SWEEP_SIZES if args.sweep else [args.fs]:
            grab(s, status["sensor"], size, args.q)
        command(s, "fs vga", wait_for=("OK", "ERR"))  # leave the board at the default size


if __name__ == "__main__":
    main()
