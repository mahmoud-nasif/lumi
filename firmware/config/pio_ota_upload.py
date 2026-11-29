"""PlatformIO post-script for the espota upload (env:ota): the robot's host (LUMI_HOST) and the update password come from
firmware/config/.env.  platformio.ini: extra_scripts = post:../config/pio_ota_upload.py"""
import os
import sys
from pathlib import Path

Import("env")  # noqa: F821

sys.path.insert(0, str(Path(env["PROJECT_DIR"]).parent / "config"))  # noqa: F821
import lumi_env  # noqa: E402

conf = lumi_env.read()
host = os.environ.get("LUMI_HOST") or conf.get("LUMI_HOST", "")
password = os.environ.get("LUMI_OTA_PASSWORD") or conf.get("LUMI_OTA_PASSWORD", "")
if env.subst("$UPLOAD_PROTOCOL") == "espota":  # noqa: F821
    if host:
        env.Replace(UPLOAD_PORT=host)  # noqa: F821
    env.Append(UPLOADERFLAGS=[f"--auth={password}"])  # noqa: F821
