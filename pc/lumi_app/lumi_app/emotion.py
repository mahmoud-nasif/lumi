"""Emotion tags and sentence splitting for streamed replies.

Format asked of the model: every sentence starts with one tag from the face list,
``[happy] Nice to see you. [sad] But I missed you.`` The parser is forgiving: case and
spaces inside the brackets do not matter, ``[emotion: happy]`` works, unknown or missing
tags become ``neutral``, and no bracketed tag is ever spoken.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

EMOTIONS: tuple[str, ...] = ("neutral", "happy", "love", "surprised", "sad", "angry", "sleepy",
                             "dizzy", "wink", "cool", "laugh")
DEFAULT_EMOTION = "neutral"

# Words the model might use instead of the exact face name.
ALIASES = {"surprise": "surprised", "joy": "happy", "glad": "happy", "smile": "happy",
           "excited": "happy", "laughing": "laugh", "tired": "sleepy", "confused": "dizzy",
           "mad": "angry", "loving": "love", "unhappy": "sad", "calm": "neutral"}

_TAG = re.compile(r"\[\s*(?:emotion\s*[:=]\s*)?([A-Za-z_-]{1,20})\s*\]")
_ANY_BRACKET = re.compile(r"\[[^\]]{0,30}\]")
_MARKDOWN = re.compile(r"[*_#`~]+")
_SPACES = re.compile(r"\s+")

# Before a full stop these do not end a sentence (English and German).
_ABBREVIATIONS = {"mr", "mrs", "ms", "dr", "prof", "st", "vs", "etc", "e.g", "i.e", "z.b", "bzw",
                  "usw", "ca", "nr", "u.a", "d.h", "evtl", "ggf", "inkl", "z", "b", "e", "i"}


@dataclass(frozen=True)
class Sentence:
    emotion: str
    text: str  # what is spoken: tags and markdown removed


def normalise_emotion(word: str | None) -> str:
    if not word:
        return DEFAULT_EMOTION
    w = word.strip().lower()
    w = ALIASES.get(w, w)
    return w if w in EMOTIONS else DEFAULT_EMOTION


def parse_sentence(raw: str) -> Sentence:
    """Split one sentence into its emotion and the text to speak."""
    m = _TAG.search(raw)
    emotion = normalise_emotion(m.group(1) if m else None)
    text = _ANY_BRACKET.sub(" ", raw)
    text = _MARKDOWN.sub("", text)
    text = _SPACES.sub(" ", text).strip()
    return Sentence(emotion, text)


class SentenceSplitter:
    """Feed streamed text deltas, get complete sentences out as soon as they end.

    A sentence ends at . ! ? or an ellipsis followed by whitespace, at a line break, or
    where a new emotion tag starts after some text. Decimal numbers, German ordinals
    ("am 3. Mai") and common abbreviations do not end a sentence.
    """

    def __init__(self) -> None:
        self._buf = ""

    def feed(self, delta: str) -> list[Sentence]:
        self._buf += delta
        out: list[Sentence] = []
        while True:
            cut = self._find_cut(self._buf)
            if cut is None:
                break
            piece, self._buf = self._buf[:cut], self._buf[cut:]
            s = parse_sentence(piece)
            if s.text:
                out.append(s)
        return out

    def flush(self) -> list[Sentence]:
        piece, self._buf = self._buf, ""
        s = parse_sentence(piece)
        return [s] if s.text else []

    @staticmethod
    def _find_cut(buf: str) -> int | None:
        # A new tag after real text starts a new sentence.
        for m in _TAG.finditer(buf):
            if m.start() > 0 and _ANY_BRACKET.sub("", buf[: m.start()]).strip():
                first = SentenceSplitter._punct_cut(buf[: m.start()])
                return first if first is not None else m.start()
        nl = buf.find("\n")
        punct = SentenceSplitter._punct_cut(buf)
        cuts = [c for c in (punct, nl + 1 if nl >= 0 else None) if c is not None]
        return min(cuts) if cuts else None

    @staticmethod
    def _punct_cut(buf: str) -> int | None:
        """Index just after the first sentence-ending punctuation that is followed by space."""
        i = 0
        while i < len(buf):
            ch = buf[i]
            if ch in ".!?…":
                j = i + 1
                while j < len(buf) and buf[j] in ".!?…\"'”’)":
                    j += 1
                if j >= len(buf):
                    return None  # need to see what follows before deciding
                if buf[j].isspace() and not (ch == "." and SentenceSplitter._no_break(buf, i)):
                    return j + 1
                i = j
                continue
            i += 1
        return None

    @staticmethod
    def _no_break(buf: str, dot: int) -> bool:
        """True when the full stop at ``dot`` belongs to an abbreviation or a number."""
        if dot > 0 and buf[dot - 1].isdigit():
            return True  # "3. Mai", "Version 2." — rarely a real sentence end in speech
        word = re.findall(r"[\w.]+$", buf[:dot])
        return bool(word) and word[0].lower().rstrip(".") in _ABBREVIATIONS


def split_all(text: str) -> list[Sentence]:
    """Convenience for non-streamed text (tests, canned replies)."""
    sp = SentenceSplitter()
    return sp.feed(text) + sp.flush()
