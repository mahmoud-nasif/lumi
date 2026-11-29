"""Text to speech, always producing 16 kHz mono s16le for the robot's speaker."""
from __future__ import annotations

import asyncio
import hashlib
import logging
import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

import numpy as np

from .audio import SAMPLE_RATE, float_to_pcm, resample, tone, match_level

log = logging.getLogger(__name__)


class TextToSpeech(ABC):
    name = "base"

    @abstractmethod
    async def synthesize(self, text: str, language: str) -> bytes: ...

    async def warm_up(self) -> None:
        """Load voices before the first turn."""


class FakeTextToSpeech(TextToSpeech):
    """For tests: one tone per sentence, pitch from the text, length from its size."""

    name = "fake"

    def __init__(self, seconds_per_char: float = 0.03, min_s: float = 0.15, max_s: float = 3.0) -> None:
        self.seconds_per_char = seconds_per_char
        self.min_s = min_s
        self.max_s = max_s
        self.outputs: list[tuple[str, bytes]] = []

    async def synthesize(self, text: str, language: str) -> bytes:
        seconds = min(self.max_s, max(self.min_s, len(text) * self.seconds_per_char))
        freq = 300 + int(hashlib.md5(text.encode()).hexdigest()[:4], 16) % 500
        pcm = tone(freq, seconds, 0.3)
        self.outputs.append((text, pcm))
        return pcm


class PiperTextToSpeech(TextToSpeech):
    """Piper (local ONNX voices), one voice per language; resampled to 16 kHz."""

    name = "piper"

    def __init__(self, voices: dict[str, str], length_scale: float | None = None,
                 base_dir: str | Path = ".", pitch: float = 1.0, target_dbfs: float | None = -22.0) -> None:
        self.voice_paths = {lang: Path(base_dir, p) for lang, p in voices.items()}
        # pitch > 1 makes the voice higher and younger (1.3 sounds like a child). The voice is rendered slower by the same factor and then
        # played back faster, so the pitch rises but the speaking speed stays as it was. length_scale > 1 speaks slower on top of that.
        self.pitch = float(pitch)
        self.target_dbfs = target_dbfs  # every sentence is brought to this loudness (RMS dBFS); None = as Piper made it
        self.length_scale = (length_scale or 1.0) * self.pitch if (length_scale or self.pitch != 1.0) else None
        self._voices: dict[str, Any] = {}
        self._lock = asyncio.Lock()

    def _voice(self, language: str) -> Any:
        if language not in self._voices:
            from piper import PiperVoice  # lazy: optional extra

            path = self.voice_paths.get(language) or next(iter(self.voice_paths.values()))
            if not path.exists():
                raise FileNotFoundError(f"piper voice for {language!r} not found: {path}")
            self._voices[language] = PiperVoice.load(str(path))
        return self._voices[language]

    async def warm_up(self) -> None:
        for lang in self.voice_paths:
            await asyncio.to_thread(self._voice, lang)

    async def synthesize(self, text: str, language: str) -> bytes:
        async with self._lock:
            return await asyncio.to_thread(self._synth_sync, text, language)

    def _synth_sync(self, text: str, language: str) -> bytes:
        t0 = time.monotonic()
        voice = self._voice(language)
        rate = int(voice.config.sample_rate)
        pieces: list[np.ndarray] = []
        if hasattr(voice, "synthesize_stream_raw"):  # piper-tts 1.2 API
            kw = {"length_scale": self.length_scale} if self.length_scale else {}
            for raw in voice.synthesize_stream_raw(text, **kw):
                pieces.append(np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0)
        else:  # piper-tts 1.3 API: synthesize() yields AudioChunk objects
            syn = None
            if self.length_scale:
                from piper import SynthesisConfig

                syn = SynthesisConfig(length_scale=self.length_scale)
            for chunk in voice.synthesize(text, syn_config=syn):
                rate = int(chunk.sample_rate)
                pieces.append(np.frombuffer(chunk.audio_int16_bytes, dtype="<i2").astype(np.float32) / 32768.0)
        x = np.concatenate(pieces) if pieces else np.zeros(0, np.float32)
        y = resample(x, int(round(rate * self.pitch)), SAMPLE_RATE)
        if self.target_dbfs is not None:
            y = match_level(y, self.target_dbfs)
        pcm = float_to_pcm(y)
        log.debug("piper %.0f ms for %d chars", (time.monotonic() - t0) * 1000, len(text))
        return pcm
