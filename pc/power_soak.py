#!/usr/bin/env python3
"""Power soak test for the single 5 V socket (requirement R1 in docs/PRODUCT_PLAN.md).

Runs every load at once over Wi-Fi and counts resets of both boards:
camera stream (port 81), a tone through the amp every few seconds, the pan servo swinging, the face changing.

    python3 power_soak.py                      30 min against lumi-head.local
    python3 power_soak.py --minutes 2          short trial
    python3 power_soak.py --no-servo --vol 25  leave a load out, or change the tone volume (percent, firmware cap 60)

Needs only the Python standard library. Power the robot from the supply under test, with no USB cable to the PC
(a PC cable would feed the XIAO and hide a weak supply). Log: pc/logs/soak_<time>.csv, one row per status poll.

Pass: no reset of the XIAO (its uptime never goes back) and none of the face board (STAT up_s never goes back)
for the whole run. A "brownout" reset reason means the 5 V rail sagged: more capacitance at the servo,
thicker or shorter leads, or a stronger charger.
"""
import argparse
import csv
import itertools
import json
import pathlib
import re
import threading
import time
import urllib.parse
import urllib.request

LOGS = pathlib.Path(__file__).parent / "logs"


def get(url, timeout=4.0):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read()


def get_json(url, timeout=4.0):
    return json.loads(get(url, timeout).decode("utf-8", "replace"))


class Load(threading.Thread):
    """Calls fn() every period seconds until stop is set; counts calls and failures."""

    def __init__(self, name, period, fn, stop):
        super().__init__(daemon=True, name=name)
        self.period, self.fn, self.stop = period, fn, stop
        self.calls = 0
        self.fails = 0

    def run(self):
        while not self.stop.is_set():
            try:
                self.fn()
                self.calls += 1
            except Exception:
                self.fails += 1
            self.stop.wait(self.period)


class Stream(threading.Thread):
    """Reads the MJPEG stream and throws the bytes away: it is only there to load the camera and the radio."""

    def __init__(self, url, stop):
        super().__init__(daemon=True, name="stream")
        self.url, self.stop = url, stop
        self.bytes = 0
        self.reconnects = -1

    def run(self):
        while not self.stop.is_set():
            self.reconnects += 1
            try:
                with urllib.request.urlopen(self.url, timeout=5) as r:
                    while not self.stop.is_set():
                        chunk = r.read(16384)
                        if not chunk:
                            break
                        self.bytes += len(chunk)
            except Exception:
                self.stop.wait(1.0)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--host", default="lumi-head.local")
    ap.add_argument("--minutes", type=float, default=30.0)
    ap.add_argument("--vol", type=int, default=40, help="tone volume in percent")
    ap.add_argument("--no-stream", action="store_true")
    ap.add_argument("--no-tone", action="store_true")
    ap.add_argument("--no-servo", action="store_true")
    ap.add_argument("--no-face", action="store_true")
    args = ap.parse_args()

    base = f"http://{args.host}"
    try:
        first = get_json(base + "/status")
    except Exception as e:
        raise SystemExit(f"cannot reach {base}/status: {e}")
    print(f"start: uptime {first['uptime_s']} s, last reset {first['reset_reason']}, {first['chip_temp_c']} C")

    stop = threading.Event()
    loads = []
    stream = None
    if not args.no_stream:
        stream = Stream(f"http://{args.host}:81/stream", stop)
        stream.start()
    if not args.no_tone:
        # 1.5 s of tone every 4 s: the request blocks the board's port-80 server while it plays, so it has its own thread.
        loads.append(Load("tone", 4.0, lambda: get(f"{base}/tone?hz=440&ms=1500&v={args.vol}", timeout=8), stop))
    if not args.no_servo:
        angles = itertools.cycle([60, 120])
        loads.append(Load("servo", 3.0, lambda: get(f"{base}/servo?deg={next(angles)}&speed=120", timeout=4), stop))
    if not args.no_face:
        faces = itertools.cycle(["happy", "love", "angry", "laugh", "neutral"])
        loads.append(Load("face", 7.0, lambda: get(f"{base}/face?c=" + urllib.parse.quote(f"E {next(faces)}"), timeout=4), stop))
    for load in loads:
        load.start()

    LOGS.mkdir(exist_ok=True)
    log_path = LOGS / time.strftime("soak_%Y%m%d_%H%M%S.csv")
    xiao_resets, face_resets, unreachable, polls = [], 0, 0, 0
    last_up, last_face_up = first["uptime_s"], None
    max_temp, min_heap = first["chip_temp_c"], first["heap_min"]
    end = time.monotonic() + args.minutes * 60
    with open(log_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["t_s", "xiao_uptime_s", "reset_reason", "chip_temp_c", "fps", "heap_min", "rssi", "face_up_s", "face_fps"])
        t0 = time.monotonic()
        try:
            while time.monotonic() < end:
                time.sleep(2.0)
                polls += 1
                try:
                    st = get_json(base + "/status", timeout=6)
                except Exception:
                    unreachable += 1
                    continue
                if st["uptime_s"] + 3 < last_up:
                    xiao_resets.append(st["reset_reason"])
                    print(f"  XIAO RESET at {time.monotonic() - t0:.0f} s, reason: {st['reset_reason']}")
                last_up = st["uptime_s"]
                max_temp = max(max_temp, st["chip_temp_c"])
                min_heap = min(min_heap, st["heap_min"])

                face_up, face_fps = "", ""
                try:
                    reply = get_json(base + "/face?c=STAT", timeout=4).get("reply", "")
                    m = re.search(r"up_s=(\d+)", reply)
                    if m:
                        face_up = int(m.group(1))
                        if last_face_up is not None and face_up + 3 < last_face_up:
                            face_resets += 1
                            print(f"  FACE BOARD RESET at {time.monotonic() - t0:.0f} s")
                        last_face_up = face_up
                    m = re.search(r"fps=([\d.]+)", reply)
                    face_fps = m.group(1) if m else ""
                except Exception:
                    pass
                w.writerow([f"{time.monotonic() - t0:.0f}", st["uptime_s"], st["reset_reason"], st["chip_temp_c"], st["fps"], st["heap_min"], st["rssi"], face_up, face_fps])
                f.flush()
        except KeyboardInterrupt:
            print("stopped early")
        ran = time.monotonic() - t0

    stop.set()
    try:
        get(base + "/servo?deg=90", timeout=4)  # leave the head centred
        get(base + "/face?c=" + urllib.parse.quote("E neutral"), timeout=4)
    except Exception:
        pass

    print(f"\nran {ran / 60:.1f} of {args.minutes:.1f} min, {polls} status polls, {unreachable} unanswered")
    for load in loads:
        print(f"  {load.name}: {load.calls} ok, {load.fails} failed")
    if stream:
        print(f"  stream: {stream.bytes / 1e6:.1f} MB, {max(stream.reconnects, 0)} reconnects")
    print(f"  XIAO: max {max_temp:.1f} C, lowest free heap {min_heap} bytes")
    print(f"  XIAO resets: {len(xiao_resets)} {xiao_resets if xiao_resets else ''}")
    print(f"  face board resets: {face_resets}" + ("" if last_face_up is not None else " (face board never answered STAT: not checked)"))
    full = ran >= args.minutes * 60 - 5
    ok = full and not xiao_resets and face_resets == 0 and last_face_up is not None
    print(f"log: {log_path}")
    print("R1 " + ("PASS" if ok else "FAIL" if (xiao_resets or face_resets) else "NOT COMPLETE (run the full time, face board must answer)"))


if __name__ == "__main__":
    main()
