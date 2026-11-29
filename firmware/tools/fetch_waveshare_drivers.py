#!/usr/bin/env python3
"""Rebuild the Waveshare display/touch/IMU drivers that the face-board firmware needs.

The drivers are Waveshare's code, published in their ESP32-S3-Touch-LCD-2.1 demo package without a
licence that allows redistribution. So this repository does not contain them: it contains this script
and the five small edits Lumi makes to them.

Get the demo package from Waveshare (wiki page "ESP32-S3-Touch-LCD-2.1", Resources -> Demo,
file ESP32-S3-Touch-LCD-2.1-Demo.zip), then run from the repository root:

    python3 firmware/tools/fetch_waveshare_drivers.py path/to/ESP32-S3-Touch-LCD-2.1-Demo.zip
    python3 firmware/tools/fetch_waveshare_drivers.py ZIP --check     # compare, write nothing

It writes src/vendor/ of every face-board firmware. Standard library only.
"""
from __future__ import annotations

import argparse
import pathlib
import sys
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
ZIP_DIR = "Arduino/examples/LVGL_Arduino/"
DEFAULT_ZIPS = [
    ROOT / "lab/ref/ESP32-S3-Touch-LCD-2.1-Demo.zip",
    pathlib.Path.home() / "Downloads/ESP32-S3-Touch-LCD-2.1-Demo.zip",
]

BASE = ["Display_ST7701.cpp", "Display_ST7701.h", "I2C_Driver.cpp", "I2C_Driver.h",
        "TCA9554PWR.cpp", "TCA9554PWR.h", "Touch_CST820.cpp", "Touch_CST820.h"]
IMU = ["Gyro_QMI8658.cpp", "Gyro_QMI8658.h"]

# (old, new) text replacements applied after CRLF -> LF. Each old text must occur exactly once.
NO_LVGL = {"Display_ST7701.h": [('#include "LVGL_Driver.h"\n', "")]}
EDITS = {
    **NO_LVGL,
    "Gyro_QMI8658.cpp": [
        ("acc_scale_t acc_scale = ACC_RANGE_4G;\n",
         "acc_scale_t acc_scale = ACC_RANGE_8G;      // changed from 4G: shakes are hard\n"),
        ("gyro_scale_t gyro_scale = GYR_RANGE_64DPS;\n",
         "gyro_scale_t gyro_scale = GYR_RANGE_512DPS;  // changed from 64 dps: a spin would saturate it\n"),
    ],
    "Gyro_QMI8658.h": [
        ("void getAccelerometer(void);\n",
         "void getAccelerometer(void);\n"
         "void getGyroscope(void);   // defined in the .cpp, missing from the vendor header\n"),
    ],
    "Touch_CST820.cpp": [
        ("struct CST820_Touch touch_data = {0};\n",
         "struct CST820_Touch touch_data = {0};\n"
         "uint8_t touch_raw_points = 0;   // finger count as the chip reports it (the vendor code clamps it to 1)\n"),
        ("  I2C_Read_Touch(CST820_ADDR, CST820_REG_GestureID, buf, 6);\n",
         "  I2C_Read_Touch(CST820_ADDR, CST820_REG_GestureID, buf, 6);\n"
         "  touch_raw_points = buf[1];\n"),
    ],
    "Touch_CST820.h": [
        ("extern uint8_t Touch_interrupts;\n",
         "extern uint8_t Touch_interrupts;\n"
         "extern uint8_t touch_raw_points;\n"),
    ],
}

# Edited files are written with LF line ends, except these, which keep the vendor's CRLF.
KEEP_CRLF = {"Display_ST7701.h"}

# firmware folder -> (files, edits)
TARGETS = {
    "face_board": (BASE + IMU, EDITS),
    "face_board_glass_v1": (BASE + IMU, EDITS),
    "face_board_flat_v1": (BASE, NO_LVGL),
}


def build(z: zipfile.ZipFile, name: str, edits: dict) -> bytes:
    raw = z.read(ZIP_DIR + name)
    if name not in edits:
        return raw  # untouched files keep the vendor's bytes (CRLF line ends)
    text = raw.decode("utf-8").replace("\r\n", "\n")
    for old, new in edits[name]:
        if text.count(old) != 1:
            sys.exit(f"{name}: expected the vendor text once, found {text.count(old)}x: {old!r}\n"
                     "The demo package has changed; check the edits in this script by hand.")
        text = text.replace(old, new)
    if name in KEEP_CRLF:
        text = text.replace("\n", "\r\n")
    return text.encode("utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("zip", nargs="?", type=pathlib.Path, help="ESP32-S3-Touch-LCD-2.1-Demo.zip")
    ap.add_argument("--check", action="store_true", help="compare with the files on disk, write nothing")
    args = ap.parse_args()

    path = args.zip or next((p for p in DEFAULT_ZIPS if p.is_file()), None)
    if not path or not path.is_file():
        ap.error("pass the path to ESP32-S3-Touch-LCD-2.1-Demo.zip (download it from the Waveshare wiki)")

    differ = 0
    with zipfile.ZipFile(path) as z:
        for fw, (files, edits) in TARGETS.items():
            out = ROOT / "firmware" / fw / "src" / "vendor"
            for name in files:
                data = build(z, name, edits)
                dest = out / name
                if args.check:
                    same = dest.is_file() and dest.read_bytes() == data
                    differ += not same
                    print(f"{'same ' if same else 'DIFF '} {dest.relative_to(ROOT)}")
                else:
                    out.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(data)
                    print(f"wrote {dest.relative_to(ROOT)}")
    if args.check:
        print("all files match" if not differ else f"{differ} file(s) differ")
    return 1 if differ else 0


if __name__ == "__main__":
    sys.exit(main())
