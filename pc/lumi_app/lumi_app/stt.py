"""Speech to text. Audio never leaves the PC: both backends run locally."""
from __future__ import annotations

import asyncio
import logging
import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Iterable

from .audio import SAMPLE_RATE, normalise, pcm_to_float

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Transcript:
    text: str
    language: str  # "en" or "de"
    seconds: float = 0.0  # processing time, for the log


class SpeechToText(ABC):
    name = "base"

    @abstractmethod
    async def transcribe(self, pcm: bytes) -> Transcript: ...

    async def warm_up(self) -> None:
        """Load the model before the first utterance so turn one is not slow."""


_GERMAN_HINTS = {"ich", "du", "ist", "wie", "was", "und", "nicht", "der", "die", "das", "hallo",
                 "bitte", "danke", "geht", "dir", "mir", "heute", "wer", "bist"}


def guess_language(text: str) -> str:
    words = set(re.findall(r"[a-zäöüß]+", text.lower()))
    return "de" if len(words & _GERMAN_HINTS) >= 1 else "en"


class FakeSpeechToText(SpeechToText):
    """For tests and dry runs: returns scripted transcripts in order, then ``default``."""

    name = "fake"

    def __init__(self, transcripts: Iterable[str] = (), default: str = "") -> None:
        self.script = list(transcripts)
        self.default = default
        self.calls: list[tuple[float, int]] = []  # (monotonic time, pcm bytes)

    async def transcribe(self, pcm: bytes) -> Transcript:
        self.calls.append((time.monotonic(), len(pcm)))
        text = self.script.pop(0) if self.script else self.default
        return Transcript(text, guess_language(text))


class FasterWhisperSpeechToText(SpeechToText):
    """faster-whisper on the CPU (int8). Languages are limited to the configured set."""

    name = "faster-whisper"

    def __init__(self, model: str = "base", device: str = "cpu", compute_type: str = "int8",
                 cpu_threads: int = 4, languages: Iterable[str] = ("en", "de"),
                 beam_size: int = 1, vad_filter: bool = True, initial_prompt: str | None = "Lumi",
                 download_root: str | None = None) -> None:
        self.model_name = model
        self.device = device
        self.compute_type = compute_type
        self.cpu_threads = cpu_threads
        self.languages = tuple(languages)
        self.beam_size = beam_size
        self.vad_filter = vad_filter
        self.initial_prompt = initial_prompt or None
        self.download_root = download_root
        self._model: Any = None
        self._lock = asyncio.Lock()

    def _load(self) -> Any:
        if self._model is None:
            from faster_whisper import WhisperModel  # lazy: optional extra

            self._model = WhisperModel(self.model_name, device=self.device,
                                       compute_type=self.compute_type,
                                       cpu_threads=self.cpu_threads,
                                       download_root=self.download_root)
        return self._model

    async def warm_up(self) -> None:
        await asyncio.to_thread(self._load)

    async def transcribe(self, pcm: bytes) -> Transcript:
        async with self._lock:  # one decode at a time; the CPU is the bottleneck anyway
            t0 = time.monotonic()
            text, lang = await asyncio.to_thread(self._transcribe_sync, pcm)
            return Transcript(text, lang, time.monotonic() - t0)

    def _transcribe_sync(self, pcm: bytes) -> tuple[str, str]:
        model = self._load()
        audio = normalise(pcm_to_float(pcm))  # the PDM mic is quiet
        if audio.size < SAMPLE_RATE // 10:
            return "", self.languages[0]
        kwargs = dict(beam_size=self.beam_size, vad_filter=self.vad_filter,
                      condition_on_previous_text=False, initial_prompt=self.initial_prompt)
        # transcribe() detects the language up front and decodes lazily, so if the
        # detected language is not allowed we can re-run with the best allowed one and
        # only pay the language detection twice, not the decoding.
        segments, info = model.transcribe(audio, language=None, **kwargs)
        lang = info.language
        if lang not in self.languages:
            probs = dict(getattr(info, "all_language_probs", None) or [])
            lang = max(self.languages, key=lambda l: probs.get(l, 0.0))
            segments, info = model.transcribe(audio, language=lang, **kwargs)
        text = " ".join(s.text.strip() for s in segments).strip()
        return text, lang
