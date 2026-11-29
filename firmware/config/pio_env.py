"""PlatformIO pre-script: Wi-Fi details and update password from firmware/config/.env become the C defines WIFI_SSID, WIFI_PASSWORD and
OTA_PASSWORD (empty = Wi-Fi off / update off). No secret sits in a source file.  platformio.ini: extra_scripts = pre:../config/pio_env.py"""
import os
import sys
from pathlib import Path

Import("env")  # noqa: F821  (provided by PlatformIO / SCons)

sys.path.insert(0, str(Path(env["PROJECT_DIR"]).parent / "config"))  # noqa: F821
import lumi_env  # noqa: E402

conf = lumi_env.read()


def value(key: str) -> str:
    return os.environ.get(key) or conf.get(key, "")


ssid, pw, ota = value("WIFI_SSID"), value("WIFI_PASSWORD"), value("LUMI_OTA_PASSWORD")
env.Append(CPPDEFINES=[  # noqa: F821
    ("WIFI_SSID", env.StringifyMacro(ssid)),  # noqa: F821
    ("WIFI_PASSWORD", env.StringifyMacro(pw)),  # noqa: F821
    ("OTA_PASSWORD", env.StringifyMacro(ota)),  # noqa: F821
])
print(f"lumi config: Wi-Fi {'set' if ssid else 'EMPTY (USB only)'}, update password {'set' if ota else 'EMPTY (OTA off)'}")
