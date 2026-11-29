#!/usr/bin/env python3
"""Record from the XIAO's PDM microphone over USB, save a WAV and print level numbers (PLAN.md test T3).

    .venv/bin/python mic_record.py                 5 s recording -> pc/recordings/
    .venv/bin/python mic_record.py --sec 10        10 s
    .venv/bin/python mic_record.py --level         only the 1 s level reading from the board
    .venv/bin/python mic_record.py --play          record, then play the cleaned copy on the default output
    (every run writes <name>.wav raw and <name>_clean.wav: 100 Hz high-pass, scaled to 90 % peak; PDM audio is quiet)

Close `pio device monitor` first: only one program can hold the port.
"""
import argparse
import json
import pathlib
import time
import wave

import numpy as np
import serial

RECORDINGS = pathlib.Path(__file__).parent / "recordings"


def open_port(port):
    """Pyserial defaults, so the board keeps running (forcing DTR/RTS low before opening resets it)."""
    return serial.Serial(port, 115200, timeout=0.2)


def command(s, text, wait_for=None, timeout=3.0):
    s.reset_input_buffer()
    s.write((text + "\n").encode())
    end = time.time() + timeout
    while time.time() < end:
        line = s.readline().decode("utf-8", "replace").strip()
        if line.startswith("ERR"):
            raise RuntimeError(line)
        if line and (wait_for is None or line.startswith(wait_for)):
            return line
    raise TimeoutError(f"no reply to {text!r}")


def read_exact(s, count, timeout):
    data = bytearray()
    end = time.time() + timeout
    while len(data) < count:
        if time.time() > end:
            raise TimeoutError(f"got {len(data)} of {count} bytes")
        data += s.read(count - len(data))
    return bytes(data)


def record(s, seconds):
    """Returns (int16 samples, sample rate)."""
    header = command(s, f"rec {int(seconds * 1000)}", wait_for="PCM ", timeout=3.0)
    _, size, rate = header.split()
    size, rate = int(size), int(rate)
    pcm = read_exact(s, size, timeout=seconds + 5)
    if s.read(5) != b"\nEND\n":
        raise RuntimeError("end marker missing: the transfer lost bytes")
    return np.frombuffer(pcm, dtype="<i2"), rate


def write_wav(path, samples, rate):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(samples.astype("<i2").tobytes())


HIGHPASS_HZ = 100.0  # the PDM mic's DC offset wanders: in one take 63 % of the energy was below 50 Hz and set the "peak"


def highpass(samples, rate, cutoff):
    """Zero the FFT bins below cutoff (whole-file, fine for up to 20 s). Removes DC and rumble, not speech."""
    spectrum = np.fft.rfft(samples.astype(np.float64))
    spectrum[np.fft.rfftfreq(len(samples), 1 / rate) < cutoff] = 0
    return np.fft.irfft(spectrum, len(samples))


def describe(samples, rate):
    x = samples.astype(np.float64)
    dc = x.mean()
    ac = x - dc
    rms = float(np.sqrt((ac**2).mean()))
    peak = int(np.abs(samples.astype(np.int32)).max())
    # RMS per 100 ms block: a quiet room versus speech shows as a spread between the lowest and highest block
    block = rate // 10
    blocks = [np.sqrt((ac[i : i + block] ** 2).mean()) for i in range(0, len(ac) - block + 1, block)]
    return {
        "seconds": len(samples) / rate,
        "dc": float(dc),
        "rms": rms,
        "rms_dbfs": 20 * np.log10(max(rms, 1e-9) / 32768),
        "peak": peak,
        "clipped": int((np.abs(samples.astype(np.int32)) >= 32767).sum()),
        "quietest_block_rms": float(min(blocks)),
        "loudest_block_rms": float(max(blocks)),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", default="/dev/ttyACM0")
    parser.add_argument("--sec", type=float, default=5.0, help="recording length, 0.1 to 20 s")
    parser.add_argument("--level", action="store_true", help="only print the board's 1 s level reading")
    parser.add_argument("--raw-only", action="store_true", help="skip the cleaned copy (high-pass + scaling)")
    parser.add_argument("--play", action="store_true", help="play the result on the default output after recording")
    args = parser.parse_args()

    with open_port(args.port) as s:
        if args.level:
            print(json.dumps(json.loads(command(s, "level", wait_for="{", timeout=4.0)), indent=1))
            return
        print(f"recording {args.sec:g} s, speak now ...")
        samples, rate = record(s, args.sec)

    info = describe(samples, rate)
    RECORDINGS.mkdir(exist_ok=True)
    path = RECORDINGS / f"{time.strftime('%Y%m%d_%H%M%S')}_mic_{rate}hz.wav"
    write_wav(path, samples, rate)
    print(
        f"{info['seconds']:.2f} s at {rate} Hz  DC {info['dc']:.0f}  RMS {info['rms']:.0f} ({info['rms_dbfs']:.1f} dBFS)  peak {info['peak']}"
        f"  clipped {info['clipped']}  block RMS {info['quietest_block_rms']:.0f}..{info['loudest_block_rms']:.0f}  -> {path}"
    )
    play_path = path
    if not args.raw_only:
        clean = highpass(samples, rate, HIGHPASS_HZ)
        peak = float(np.abs(clean).max())
        if peak > 0:
            norm_path = path.with_name(path.stem + "_clean.wav")
            write_wav(norm_path, np.clip(clean * (0.9 * 32767 / peak), -32768, 32767), rate)
            play_path = norm_path
            print(f"high-passed at {HIGHPASS_HZ:.0f} Hz, scaled to 90 % peak (x{0.9 * 32767 / peak:.1f}, speech RMS before scaling {clean.std():.0f}) -> {norm_path}")
    if args.play:
        import subprocess

        subprocess.run(["paplay", str(play_path)], check=False)


if __name__ == "__main__":
    main()
