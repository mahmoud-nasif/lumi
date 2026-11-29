#!/usr/bin/env python3
"""Read a video source, run face detection, and report tests T1 and T2 from PLAN.md section 3.

    .venv/bin/python stream_test.py --source 192.168.1.50 --seconds 600     the XIAO over Wi-Fi (T1 needs 600 s at VGA)
    .venv/bin/python stream_test.py --source lumi-head.local --show         with a live window
    .venv/bin/python stream_test.py --source 0 --seconds 30                 a webcam, to test this script without the XIAO

Only numbers are printed and logged (--log). No frame is ever written to disk or sent anywhere.
T1: >= 10 fps for 10 min at VGA, no resets. T2: a face in >= 90 % of frames (sit 50 cm away in normal desk light).
"""
import argparse
import csv
import json
import pathlib
import threading
import time
import urllib.request

import cv2
import numpy as np

MODEL = pathlib.Path(__file__).parent / "models" / "face_detection_yunet_2023mar.onnx"
T1_MIN_FPS = 10.0
T1_MIN_SECONDS = 600
T2_MIN_RATE = 90.0


class MjpegSource:
    """Reads the XIAO's MJPEG stream on a thread and keeps only the newest frame, so slow detection never builds up a delay."""

    def __init__(self, url):
        self.url = url
        self.frames = 0  # frames that arrived
        self.bytes = 0
        self.reconnects = 0
        self.first_frame_time = None
        self.running = True
        self._latest = None
        self._seq = 0
        self._cond = threading.Condition()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self):
        connected_before = False
        while self.running:
            try:
                with urllib.request.urlopen(self.url, timeout=5) as stream:
                    if connected_before:
                        self.reconnects += 1
                    connected_before = True
                    self._read_parts(stream)
            except OSError:
                time.sleep(0.5)

    def _read_parts(self, stream):
        while self.running:
            length = None
            while True:
                line = stream.readline()
                if not line:
                    return  # the server closed the connection
                line = line.strip()
                if line.lower().startswith(b"content-length:"):
                    length = int(line.split(b":")[1])
                elif not line and length is not None:
                    break
            jpeg = stream.read(length)
            if len(jpeg) != length:
                return
            self.frames += 1
            self.bytes += length
            if self.first_frame_time is None:
                self.first_frame_time = time.time()
            with self._cond:
                self._latest = jpeg
                self._seq += 1
                self._cond.notify_all()

    def get(self, last_seq, timeout):
        """Wait for a frame newer than last_seq. Returns (seq, BGR image), or (last_seq, None) on a timeout or a bad JPEG."""
        with self._cond:
            if not self._cond.wait_for(lambda: self._seq != last_seq, timeout):
                return last_seq, None
            seq, jpeg = self._seq, self._latest
        return seq, cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)

    def close(self):
        self.running = False


class WebcamSource:
    """Same interface as MjpegSource, for a local webcam."""

    def __init__(self, index):
        self.capture = cv2.VideoCapture(index)
        if not self.capture.isOpened():
            raise SystemExit(f"could not open webcam {index}")
        self.frames = 0
        self.bytes = 0
        self.reconnects = 0
        self.first_frame_time = None

    def get(self, last_seq, timeout):
        ok, image = self.capture.read()
        if not ok:
            return last_seq, None
        self.frames += 1
        if self.first_frame_time is None:
            self.first_frame_time = time.time()
        return last_seq + 1, image

    def close(self):
        self.capture.release()


class StatusPoller:
    """Polls /status on the XIAO. A falling uptime counts as a reset."""

    def __init__(self, url, period=5.0):
        self.url = url
        self.period = period
        self.latest = {}
        self.resets = 0
        self.errors = 0
        self.running = True
        self.max_temp = None
        self.min_rssi = None
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        last_uptime = None
        while self.running:
            try:
                with urllib.request.urlopen(self.url, timeout=3) as reply:
                    status = json.loads(reply.read())
                self.latest = status
                if last_uptime is not None and status["uptime_s"] < last_uptime:
                    self.resets += 1
                last_uptime = status["uptime_s"]
                temp = status["chip_temp_c"]
                self.max_temp = temp if self.max_temp is None else max(self.max_temp, temp)
                rssi = status["rssi"]
                self.min_rssi = rssi if self.min_rssi is None else min(self.min_rssi, rssi)
            except (OSError, ValueError, KeyError):
                self.errors += 1
            time.sleep(self.period)

    def close(self):
        self.running = False


class FaceDetector:
    def __init__(self, score=0.7):
        if not MODEL.exists():
            raise SystemExit(f"model missing: {MODEL}")
        self.net = cv2.FaceDetectorYN.create(str(MODEL), "", (320, 320), score)
        self.size = None

    def detect(self, image):
        """Returns an Nx15 array of faces (x, y, w, h, 5 landmarks, score). Empty if none."""
        size = (image.shape[1], image.shape[0])
        if size != self.size:
            self.net.setInputSize(size)
            self.size = size
        _, faces = self.net.detect(image)
        return faces if faces is not None else np.empty((0, 15))


def open_source(text):
    """Returns (source, status poller or None). A number means a webcam, anything else a XIAO host name or address."""
    if text.isdigit():
        return WebcamSource(int(text)), None
    host = text.replace("http://", "").strip("/").split("/")[0].split(":")[0]
    return MjpegSource(f"http://{host}:81/stream"), StatusPoller(f"http://{host}/status")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", required=True, help="XIAO address or host name, or a webcam number")
    parser.add_argument("--seconds", type=float, default=30)
    parser.add_argument("--interval", type=float, default=5, help="seconds between progress lines")
    parser.add_argument("--show", action="store_true", help="live window with face boxes (q quits)")
    parser.add_argument("--log", help="write a CSV of the progress lines here")
    parser.add_argument("--score", type=float, default=0.7, help="minimum face detection confidence, 0..1")
    parser.add_argument("--max-temp", type=float, default=80, help="stop the test if the XIAO's chip reaches this (C); a cautious cutoff, not a datasheet limit")
    args = parser.parse_args()

    source, poller = open_source(args.source)
    detector = FaceDetector(args.score)
    log_file = open(args.log, "w", newline="") if args.log else None
    log = csv.writer(log_file) if log_file else None
    if log:
        log.writerow(["t_s", "stream_fps", "processed_fps", "face_pct", "detect_ms", "kbps", "chip_temp_c", "rssi", "resets", "reconnects"])

    seq = 0
    processed = with_face = bad_frames = 0
    detect_time = 0.0
    window_start = None
    window = {"frames": 0, "processed": 0, "faces": 0, "bytes": 0}
    frame_size = None
    start = time.time()
    last_progress_frames = 0
    stopped_by_user = False
    worst_window_fps = float("inf")

    print(f"reading {args.source} for {args.seconds:.0f} s")
    try:
        while time.time() - start < args.seconds:
            if poller and poller.max_temp is not None and poller.max_temp >= args.max_temp:
                print(f"STOPPED: chip reached {poller.max_temp} C (limit {args.max_temp:.0f} C)")
                break
            seq, image = source.get(seq, timeout=3.0)
            if image is None:
                if source.frames == last_progress_frames:
                    print(f"[{time.time() - start:5.0f} s] no frames")
                else:
                    bad_frames += 1
                last_progress_frames = source.frames
                continue
            last_progress_frames = source.frames
            frame_size = (image.shape[1], image.shape[0])
            if window_start is None:  # timing starts at the first frame, not at the connection attempt
                window_start = time.time()
                window["frames"] = source.frames
                window["bytes"] = source.bytes

            t0 = time.time()
            faces = detector.detect(image)
            detect_time += time.time() - t0
            processed += 1
            window["processed"] += 1
            if len(faces):
                with_face += 1
                window["faces"] += 1

            if args.show:
                for face in faces:
                    x, y, w, h = face[:4].astype(int)
                    cv2.rectangle(image, (x, y), (x + w, y + h), (0, 255, 0), 2)
                cv2.imshow("Lumi stream test", image)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    stopped_by_user = True
                    break

            now = time.time()
            elapsed = now - window_start
            if elapsed >= args.interval:
                fps = (source.frames - window["frames"]) / elapsed
                kbps = (source.bytes - window["bytes"]) * 8 / 1000 / elapsed
                face_pct = 100 * window["faces"] / max(1, window["processed"])
                detect_ms = 1000 * detect_time / max(1, processed)
                temp = poller.latest.get("chip_temp_c") if poller else None
                rssi = poller.latest.get("rssi") if poller else None
                resets = poller.resets if poller else 0
                print(
                    f"[{now - start:5.0f} s] {frame_size[0]}x{frame_size[1]}  stream {fps:5.1f} fps  processed {window['processed'] / elapsed:5.1f} fps"
                    f"  face {face_pct:5.1f}%  detect {detect_ms:4.1f} ms  {kbps:6.0f} kbit/s"
                    + (f"  chip {temp} C  RSSI {rssi} dBm  resets {resets}" if poller else "")
                )
                worst_window_fps = min(worst_window_fps, fps)
                if log:
                    log.writerow([round(now - start, 1), round(fps, 2), round(window["processed"] / elapsed, 2), round(face_pct, 1), round(detect_ms, 1), round(kbps), temp, rssi, resets, source.reconnects])
                    log_file.flush()
                window = {"frames": source.frames, "processed": 0, "faces": 0, "bytes": source.bytes}
                window_start = now
    except KeyboardInterrupt:
        stopped_by_user = True
    finally:
        source.close()
        if poller:
            poller.close()
        if args.show:
            cv2.destroyAllWindows()
        if log_file:
            log_file.close()

    report(source, poller, processed, with_face, bad_frames, detect_time, frame_size, stopped_by_user, worst_window_fps)


def report(source, poller, processed, with_face, bad_frames, detect_time, frame_size, stopped_by_user, worst_window_fps):
    print("\n--- summary ---")
    if not source.frames or source.first_frame_time is None:
        raise SystemExit("no frames arrived: is the stream reachable?")
    streamed = time.time() - source.first_frame_time
    fps = source.frames / streamed
    face_rate = 100 * with_face / max(1, processed)
    print(f"frames {source.frames} in {streamed:.0f} s = {fps:.1f} fps, frame size {frame_size[0]}x{frame_size[1]}")
    print(f"processed {processed}, bad frames {bad_frames}, detection {1000 * detect_time / max(1, processed):.1f} ms per frame")
    print(f"faces in {with_face}/{processed} frames = {face_rate:.1f}%")
    if poller:
        print(f"chip max {poller.max_temp} C, weakest RSSI {poller.min_rssi} dBm, resets {poller.resets}, reconnects {source.reconnects}, status errors {poller.errors}")
        problems = []
        if fps < T1_MIN_FPS:
            problems.append(f"{fps:.1f} fps is under {T1_MIN_FPS:.0f}")
        elif worst_window_fps < T1_MIN_FPS:  # a good average can hide a stretch under the target
            problems.append(f"the average is fine, but the worst interval fell to {worst_window_fps:.1f} fps")
        if poller.resets or source.reconnects:
            problems.append("the board reset or the stream dropped")
        if problems:
            print("T1: FAIL, " + "; ".join(problems))
        elif streamed < T1_MIN_SECONDS * 0.99 or frame_size != (640, 480):  # timing starts at the first frame, a moment after the run starts
            print(f"T1: not a full test (needs {T1_MIN_SECONDS} s at 640x480), but no failures so far")
        else:
            print("T1: PASS")
    print(f"T2: {'PASS' if face_rate >= T2_MIN_RATE else 'FAIL'} ({face_rate:.1f}%, needs {T2_MIN_RATE:.0f}%; only meaningful with a face 50 cm away)")
    if stopped_by_user:
        print("(stopped early)")


if __name__ == "__main__":
    main()
