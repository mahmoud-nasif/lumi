"""PCM helpers for the Lumi link audio format: signed 16 bit little-endian, mono, 16 kHz."""
from __future__ import annotations

import math
import wave
from pathlib import Path

import numpy as np

SAMPLE_RATE = 16_000
SAMPLE_WIDTH = 2  # bytes per sample (s16le)
BYTES_PER_SECOND = SAMPLE_RATE * SAMPLE_WIDTH


def pcm_to_float(pcm: bytes) -> np.ndarray:
    """s16le bytes -> float32 array in -1..1."""
    if len(pcm) % SAMPLE_WIDTH:
        pcm = pcm[: len(pcm) - 1]  # a torn final sample is noise, drop it
    return np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0


def float_to_pcm(x: np.ndarray) -> bytes:
    """float array in -1..1 -> s16le bytes (clipped)."""
    return (np.clip(x, -1.0, 1.0) * 32767.0).astype("<i2").tobytes()


def duration_s(pcm: bytes) -> float:
    return len(pcm) / BYTES_PER_SECOND


def level_dbfs(pcm: bytes) -> tuple[float, float]:
    """(RMS, peak) in dBFS after removing the DC offset; -120 for digital silence."""
    x = pcm_to_float(pcm)
    if x.size == 0:
        return -120.0, -120.0
    x = x - float(np.mean(x))
    rms = float(np.sqrt(np.mean(x * x)))
    peak = float(np.max(np.abs(x)))
    return _db(rms), _db(peak)


def _db(v: float) -> float:
    return 20.0 * math.log10(v) if v > 1e-6 else -120.0


def normalise(x: np.ndarray, target_peak: float = 0.9, max_gain_db: float = 40.0) -> np.ndarray:
    """Remove DC and scale to a target peak.

    The PDM microphone delivers a quiet signal; Whisper does better on a normalised one.
    The gain is capped so that a near-silent utterance is not blown up into loud noise.
    """
    if x.size == 0:
        return x
    x = x - float(np.mean(x))
    peak = float(np.max(np.abs(x)))
    if peak < 1e-6:
        return x
    gain = min(target_peak / peak, 10 ** (max_gain_db / 20.0))
    return (x * gain).astype(np.float32)


def match_level(x: np.ndarray, target_dbfs: float = -22.0, max_gain_db: float = 10.0, ceiling: float = 0.85) -> np.ndarray:
    """Bring one spoken sentence to a steady loudness, so a reply does not swing between loud and quiet sentences.

    Gain = target RMS (measured over the speech only, pauses are ignored) / measured RMS, limited to +/- max_gain_db; a soft limiter
    (tanh) then keeps the peaks under ``ceiling`` instead of clipping them. Silence stays silence.
    """
    if x.size == 0:
        return x
    x = x - float(np.mean(x))
    active = np.abs(x) > 0.02 * max(float(np.max(np.abs(x))), 1e-6)  # the speech, not the pauses
    if int(np.count_nonzero(active)) < 200:
        return x.astype(np.float32)
    rms = float(np.sqrt(np.mean(x[active] ** 2)))
    if rms < 1e-5:
        return x.astype(np.float32)
    gain_db = max(-max_gain_db, min(max_gain_db, target_dbfs - _db(rms)))
    y = x * (10 ** (gain_db / 20.0))
    y = ceiling * np.tanh(y / ceiling)  # ~linear below the ceiling, rounds the peaks above it
    return y.astype(np.float32)


def resample(x: np.ndarray, src_rate: int, dst_rate: int) -> np.ndarray:
    """Band-limited resampling with numpy only (windowed-sinc low-pass, then interpolation).

    Good enough for speech (Piper voices at 22.05 kHz -> 16 kHz); avoids pulling in scipy.
    """
    if src_rate == dst_rate or x.size == 0:
        return x.astype(np.float32)
    if dst_rate < src_rate:
        # Low-pass at 90 % of the new Nyquist frequency so nothing folds back as aliasing.
        cutoff = 0.9 * (dst_rate / 2) / src_rate  # as a fraction of the source rate
        taps = 63
        n = np.arange(taps) - (taps - 1) / 2
        h = 2 * cutoff * np.sinc(2 * cutoff * n) * np.hamming(taps)
        h /= np.sum(h)
        x = np.convolve(x, h, mode="same")
    n_out = int(round(x.size * dst_rate / src_rate))
    t_out = np.arange(n_out) * (src_rate / dst_rate)
    return np.interp(t_out, np.arange(x.size), x).astype(np.float32)


def tone(freq_hz: float, seconds: float, amplitude: float = 0.3) -> bytes:
    """A sine tone with 5 ms fades (no clicks), as s16le."""
    n = int(round(seconds * SAMPLE_RATE))
    t = np.arange(n) / SAMPLE_RATE
    x = amplitude * np.sin(2 * math.pi * freq_hz * t)
    fade = min(n // 2, int(0.005 * SAMPLE_RATE))
    if fade:
        ramp = np.linspace(0.0, 1.0, fade)
        x[:fade] *= ramp
        x[-fade:] *= ramp[::-1]
    return float_to_pcm(x)


def silence(seconds: float) -> bytes:
    return b"\x00\x00" * int(round(seconds * SAMPLE_RATE))


def read_wav(path: str | Path) -> bytes:
    """Read any PCM WAV and return 16 kHz mono s16le (mixes down and resamples if needed)."""
    with wave.open(str(path), "rb") as w:
        channels, width, rate = w.getnchannels(), w.getsampwidth(), w.getframerate()
        raw = w.readframes(w.getnframes())
    if width == 2:
        x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif width == 1:
        x = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    elif width == 4:
        x = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
    else:
        raise ValueError(f"{path}: unsupported sample width {width}")
    if channels > 1:
        x = x.reshape(-1, channels).mean(axis=1)
    return float_to_pcm(resample(x, rate, SAMPLE_RATE))


def write_wav(path: str | Path, pcm: bytes) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(SAMPLE_WIDTH)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(pcm)
