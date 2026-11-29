"""Voice activity detection: cuts the continuous mic stream into utterances.

v0 uses an energy gate with an adaptive noise floor. Why this and not Silero or webrtcvad:
- no download, no extra dependency, no model in RAM (this PC is short of memory);
- deterministic, so the tests can drive it with tones;
- the quiet PDM mic is handled by margins relative to the tracked noise floor, not by
  absolute levels.
Its weakness is non-speech noise (music, typing) above the floor. That is caught a step
later: faster-whisper runs its bundled Silero VAD (onnx, no torch) inside each utterance
(``vad_filter``), and an utterance only counts when the transcript addresses Lumi.
Any other detector can be dropped in behind ``VoiceActivityDetector``.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass

from .audio import BYTES_PER_SECOND, level_dbfs


@dataclass(frozen=True)
class Utterance:
    pcm: bytes
    t_start: float  # monotonic arrival time of the first voiced frame
    t_speech_end: float  # arrival time of the last voiced frame: "end of speech" for the log
    t_detected: float  # when the detector declared the end (after the silence hangover)

    @property
    def seconds(self) -> float:
        return len(self.pcm) / BYTES_PER_SECOND


class VoiceActivityDetector(ABC):
    name = "base"

    @abstractmethod
    def process(self, frame: bytes, t: float) -> Utterance | None:
        """Feed one frame (arrival time ``t``); returns an utterance when one has ended."""

    @abstractmethod
    def reset(self) -> None:
        """Forget any speech in progress (used when the mic is muted)."""

    @property
    @abstractmethod
    def in_speech(self) -> bool: ...


class EnergyVAD(VoiceActivityDetector):
    name = "energy"

    def __init__(self, frame_ms: int = 20, start_margin_db: float = 10.0, end_margin_db: float = 6.0,
                 min_level_dbfs: float = -65.0, start_frames: int = 3, end_silence_ms: int = 600,
                 pre_roll_ms: int = 300, min_speech_ms: int = 250, max_speech_s: float = 15.0,
                 initial_floor_dbfs: float = -70.0) -> None:
        self.frame_ms = frame_ms
        self.start_margin_db = start_margin_db
        self.end_margin_db = end_margin_db
        self.min_level_dbfs = min_level_dbfs
        self.start_frames = start_frames
        self.end_frames = max(1, end_silence_ms // frame_ms)
        self.min_speech_s = min_speech_ms / 1000
        self.max_speech_s = max_speech_s
        self.floor = initial_floor_dbfs
        self._pre: deque[bytes] = deque(maxlen=max(1, pre_roll_ms // frame_ms))
        self.reset()

    @property
    def in_speech(self) -> bool:
        return self._speech

    def reset(self) -> None:
        self._speech = False
        self._loud_run = 0
        self._quiet_run = 0
        self._buf = bytearray()
        self._t_start = 0.0
        self._t_last_voiced = 0.0
        self._pre.clear()

    def process(self, frame: bytes, t: float) -> Utterance | None:
        level, _ = level_dbfs(frame)
        loud = level > max(self.floor + self.start_margin_db, self.min_level_dbfs)
        if not self._speech:
            self._track_floor(level)
            self._pre.append(frame)
            self._loud_run = self._loud_run + 1 if loud else 0
            if self._loud_run >= self.start_frames:
                self._speech = True
                self._quiet_run = 0
                self._buf = bytearray(b"".join(self._pre))  # keep the word onset
                self._t_start = t - (self.start_frames - 1) * self.frame_ms / 1000
                self._t_last_voiced = t
            return None

        self._buf += frame
        voiced = level > max(self.floor + self.end_margin_db, self.min_level_dbfs)
        if voiced:
            self._quiet_run = 0
            self._t_last_voiced = t
        else:
            self._quiet_run += 1
        too_long = len(self._buf) / BYTES_PER_SECOND >= self.max_speech_s
        if self._quiet_run < self.end_frames and not too_long:
            return None

        utt = Utterance(bytes(self._buf), self._t_start, self._t_last_voiced, t)
        voiced_s = self._t_last_voiced - self._t_start + self.frame_ms / 1000
        self.reset()
        return utt if voiced_s >= self.min_speech_s else None

    def _track_floor(self, level: float) -> None:
        # Falls fast, rises slowly: follows the quietest recent background level, and a
        # few seconds of steady noise (a fan switching on) lift it.
        if level < self.floor:
            self.floor += 0.3 * (level - self.floor)
        else:
            self.floor += 0.01 * (level - self.floor)
