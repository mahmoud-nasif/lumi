"""When does an utterance count as addressed to Lumi?

v0: the transcript contains the name (tolerant of mis-hearings), or the utterance falls
inside a listening window (8 s after Lumi finished speaking, or after a double tap).

Seam for a real wake word later: implement ``Trigger`` (and, if the detector works on
raw audio, feed it frames from ``Conversation._mic_loop``) and select it in the config.
"""
from __future__ import annotations

import difflib
import re
import unicodedata
from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class Decision:
    addressed: bool
    reason: str  # "name", "followup", "double" or "" when not addressed


class Trigger(ABC):
    @abstractmethod
    def decide(self, transcript: str, t_utterance_end: float) -> Decision: ...

    @abstractmethod
    def open_window(self, until: float, reason: str) -> None: ...

    @abstractmethod
    def close_window(self) -> None: ...

    @abstractmethod
    def window_open(self, t: float) -> bool: ...


def _fold(text: str) -> str:
    """Lowercase, strip accents and punctuation: 'Lümi!' -> 'lumi'."""
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9' ]+", " ", text)


class NameOrWindowTrigger(Trigger):
    def __init__(self, names: list[str], fuzzy: bool = True, fuzzy_threshold: float = 0.85) -> None:
        self.names = [_fold(n).replace(" ", "").replace("'", "") for n in names]
        self.fuzzy = fuzzy
        self.fuzzy_threshold = fuzzy_threshold
        self._until = 0.0
        self._reason = ""

    def contains_name(self, transcript: str) -> bool:
        words = [w.strip("'") for w in _fold(transcript).split()]
        words = [w[:-2] if w.endswith("'s") else w for w in words]
        # Also try neighbouring words joined, for "Lou me" or "Lu Mi".
        candidates = words + [a + b for a, b in zip(words, words[1:])]
        for c in candidates:
            if c in self.names:
                return True
            if self.fuzzy and len(c) >= 4:
                if any(difflib.SequenceMatcher(None, c, n).ratio() >= self.fuzzy_threshold
                       for n in self.names):
                    return True
        return False

    def decide(self, transcript: str, t_utterance_end: float) -> Decision:
        if not transcript.strip():
            return Decision(False, "")
        if self.contains_name(transcript):
            return Decision(True, "name")
        if self.window_open(t_utterance_end):
            return Decision(True, self._reason)
        return Decision(False, "")

    def open_window(self, until: float, reason: str) -> None:
        self._until, self._reason = until, reason

    def close_window(self) -> None:
        self._until = 0.0

    def window_open(self, t: float) -> bool:
        return t < self._until
