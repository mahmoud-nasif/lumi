"""Update the face board (default) or the XIAO itself over Wi-Fi, no USB cable. The PC only connects OUT to the XIAO (HTTP), so this works
where ArduinoOTA's connect-back does not (WSL2 behind NAT, a PC firewall). For the face board the XIAO relays the image over the UART
(firmware/xiao_head/src/faceota.h); the XIAO's own update goes into its other app slot.

    LUMI_OTA_PASSWORD=<password> python3 face_ota.py                       # builds nothing: uploads firmware/face_board's last build
    LUMI_OTA_PASSWORD=<password> python3 face_ota.py path/to/firmware.bin --host 192.168.x.y
    python3 face_ota.py --target xiao                                        # the XIAO's own firmware (firmware/xiao_head's last build)
    python3 face_ota.py --check                                              # is the XIAO ready for it? (no password needed)

Password and host come from firmware/config/.env (LUMI_OTA_PASSWORD, LUMI_HOST); it must be the password the XIAO was built with.
Only the Python standard library is used. Exit code 0 only when the face board restarted and answers "VER" with the OTA version.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import lumi_conf  # noqa: F401  (loads firmware/config/.env: password and host)

FIRMWARE = Path(__file__).resolve().parents[2] / "firmware"
DEFAULT_IMAGES = {"face": FIRMWARE / "face_board" / ".pio" / "build" / "face_board" / "firmware.bin",
                  "xiao": FIRMWARE / "xiao_head" / ".pio" / "build" / "seeed_xiao_esp32s3" / "firmware.bin"}
ROUTES = {"face": "/face_ota", "xiao": "/xiao_ota"}
SIZE_MAXES = {"face": 6_000_000, "xiao": 3_200_000}  # the app slot of each board
SIZE_MIN = 100_000
ESP_IMAGE_MAGIC = 0xE9


class OtaError(Exception):
    pass


def token(nonce: str, password: str) -> str:
    """What the XIAO computes too: md5("<nonce>:<password>"), so the password itself never crosses the network."""
    return hashlib.md5(f"{nonce}:{password}".encode()).hexdigest()


def check_image(image: bytes, target: str = "face") -> None:
    if not SIZE_MIN <= len(image) <= SIZE_MAXES[target]:
        raise OtaError(f"the image is {len(image)} bytes; the {target} accepts {SIZE_MIN}..{SIZE_MAXES[target]}")
    if image[0] != ESP_IMAGE_MAGIC:
        raise OtaError("not an ESP32 app image (first byte is not 0xE9). Use .pio/build/face_board/firmware.bin, not a merged or bootloader file")


def _get_json(url: str, timeout: float) -> dict:
    with urllib.request.urlopen(url, timeout=timeout) as r:  # noqa: S310 (a local robot, http on purpose)
        return json.loads(r.read().decode())


def status(host: str, port: int = 80, timeout: float = 5.0) -> dict:
    """GET /face_ota: {"face_ota": true, "enabled": bool, "nonce": "..."}"""
    try:
        return _get_json(f"http://{host}:{port}/face_ota", timeout)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise OtaError("the XIAO answers, but has no /face_ota: flash the XIAO with the OTA firmware once over USB") from e
        raise OtaError(f"GET /face_ota: HTTP {e.code}") from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise OtaError(f"no answer from {host}:{port} ({e}); is the robot on and on this network?") from e


def upload(host: str, image: bytes, password: str, port: int = 80, timeout: float = 240.0, target: str = "face", baud: int = 0) -> dict:
    check_image(image, target)
    info = status(host, port)
    if not info.get("enabled"):
        raise OtaError("the XIAO has updates switched off: build it with LUMI_OTA_PASSWORD set and flash it once over USB")
    query = urllib.parse.urlencode({"size": len(image), "md5": hashlib.md5(image).hexdigest(), "token": token(info["nonce"], password)} | ({"baud": baud} if baud else {}))
    req = urllib.request.Request(f"http://{host}:{port}{ROUTES[target]}?{query}", data=image, method="POST",
                                 headers={"Content-Type": "application/octet-stream"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try:
            why = json.loads(e.read().decode()).get("error", "")
        except Exception:  # noqa: BLE001
            why = ""
        raise OtaError(f"the XIAO refused or failed the update (HTTP {e.code}): {why}") from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise OtaError(f"upload broke off ({e})") from e


def wait_for_face(host: str, port: int = 80, seconds: float = 30.0) -> str:
    """After the update the face board restarts (a few seconds). Returns its VER reply once it answers."""
    deadline = time.time() + seconds
    last = "no answer"
    while time.time() < deadline:
        try:
            reply = _get_json(f"http://{host}:{port}/face?c=VER", 4.0)
            last = str(reply.get("reply", ""))
            if reply.get("ok") and last.startswith("OK face_board"):
                return last
        except Exception as e:  # noqa: BLE001 (the board is rebooting: keep trying)
            last = str(e)
        time.sleep(1.0)
    raise OtaError(f"the face board did not come back within {seconds:g} s (last: {last})")


def wait_for_xiao(host: str, port: int = 80, seconds: float = 45.0) -> dict:
    """After its own update the XIAO restarts: wait until /status answers again with a fresh uptime."""
    deadline = time.time() + seconds
    time.sleep(3.0)
    last = "no answer"
    while time.time() < deadline:
        try:
            st = _get_json(f"http://{host}:{port}/status", 4.0)
            if st.get("uptime_s", 999) < 40:
                return st
            last = f"uptime {st.get('uptime_s')} s (still the old run)"
        except Exception as e:  # noqa: BLE001
            last = str(e)
        time.sleep(1.0)
    raise OtaError(f"the XIAO did not come back within {seconds:g} s (last: {last})")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image", nargs="?", default=None, help="app image (default: the last PlatformIO build of the target)")
    ap.add_argument("--target", choices=["face", "xiao"], default="face", help="which board to update (default: the face board)")
    ap.add_argument("--host", default=os.environ.get("LUMI_HOST", "lumi-head.local"), help="the XIAO (name or IP; default: environment variable LUMI_HOST, else lumi-head.local)")
    ap.add_argument("--port", type=int, default=80)
    ap.add_argument("--password", default=os.environ.get("LUMI_OTA_PASSWORD", ""), help="default: environment variable LUMI_OTA_PASSWORD")
    ap.add_argument("--check", action="store_true", help="only ask whether the XIAO is ready for a face board update")
    ap.add_argument("--baud", type=int, default=0, help="UART speed of the face board update (default: the XIAO's 921600); try 460800 on a noisy line")
    ap.add_argument("--no-verify", action="store_true", help="do not wait for the restarted face board to answer VER")
    a = ap.parse_args(argv)
    try:
        if a.check:
            info = status(a.host, a.port)
            print(f"{a.host}: face board update {'READY' if info.get('enabled') else 'OFF (XIAO built without LUMI_OTA_PASSWORD)'}")
            return 0 if info.get("enabled") else 1
        if not a.password:
            raise OtaError("no password: set LUMI_OTA_PASSWORD or pass --password")
        path = Path(a.image) if a.image else DEFAULT_IMAGES[a.target]
        if not path.is_file():
            raise OtaError(f"{path} not found; build first: cd firmware/{'face_board' if a.target == 'face' else 'xiao_head'} && pio run")
        image = path.read_bytes()
        print(f"uploading {path.name} ({len(image)} bytes) to {a.host} ...", flush=True)
        t0 = time.time()
        res = upload(a.host, image, a.password, a.port, target=a.target, baud=a.baud)
        if a.target == "xiao":
            print(f"sent in {time.time() - t0:.0f} s; the XIAO restarts", flush=True)
            if not a.no_verify:
                st = wait_for_xiao(a.host, a.port)
                print(f"XIAO is back: uptime {st.get('uptime_s')} s, wifi {st.get('wifi')}, ota {st.get('ota')}, camera_ok {st.get('camera_ok')}")
        else:
            print(f"sent in {time.time() - t0:.0f} s ({res.get('baud')} baud on the UART); the face board restarts", flush=True)
            print(f"  where the time went: waiting for this PC {res.get('pc_wait_ms')} ms, UART writes {res.get('write_ms')} ms, face board answers {res.get('ack_ms')} ms (slowest {res.get('ack_max_ms')} ms), "
                  f"{res.get('retries')} repeated frames ({res.get('asked_again')} asked again, {res.get('timed_out')} timed out); the face board reports: {res.get('face')}", flush=True)
            if not a.no_verify:
                print("face board answers:", wait_for_face(a.host, a.port))
        print("PASS")
        return 0
    except OtaError as e:
        print(f"FAIL  {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
