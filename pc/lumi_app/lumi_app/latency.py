"""Per-turn latency log (CSV), the basis for comparing backends later.

All times come from ``time.monotonic()`` and are written in milliseconds relative to the
end of speech (the last voiced mic frame), so rows from different runs compare directly.
An empty cell means the step did not happen (no model token, no audio, error).

Definitions: end of speech = arrival of the last voiced mic frame (so network delay from
the robot is not counted, the VAD hangover is: see vad_end_ms); first_audio = first byte
of reply audio written to the speaker socket; playback_end = arrival of EV SPK END, which
the robot sends 150 ms after its buffer ran empty.
"""
from __future__ import annotations

import csv
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

COLUMNS = [
    "turn", "wall_time", "trigger", "outcome", "profile", "language", "vad", "stt", "brain", "tts",
    "utterance_s", "sentences", "audio_s",
    "vad_end_ms", "transcript_ms", "first_token_ms", "first_audio_ms", "playback_end_ms",
    "spk_end_seen", "spk_underruns",
]


@dataclass
class TurnTimes:
    t_speech_end: float
    t_vad_end: float | None = None
    t_transcript: float | None = None
    t_first_token: float | None = None
    t_first_audio: float | None = None
    t_playback_end: float | None = None
    spk_end_seen: bool = False
    spk_underruns: int = 0  # the robot's speaker buffer ran dry this many times during the reply (each is an audible gap)
    trigger: str = ""
    outcome: str = "ok"
    language: str = ""
    profile: str = ""
    utterance_s: float = 0.0
    sentences: int = 0
    audio_s: float = 0.0
    wall_time: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))

    def ms(self, t: float | None) -> str:
        return "" if t is None else f"{(t - self.t_speech_end) * 1000:.0f}"


class LatencyLog:
    def __init__(self, path: str | Path, backends: dict[str, str]) -> None:
        self.path = Path(path)
        self.backends = backends
        self.rows = 0
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists() or self.path.stat().st_size == 0:
            with self.path.open("w", newline="") as f:
                csv.writer(f).writerow(COLUMNS)
        self._turn = self._last_turn_number()

    def _last_turn_number(self) -> int:
        with self.path.open(newline="") as f:
            rows = list(csv.reader(f))
        try:
            return int(rows[-1][0]) if len(rows) > 1 else 0
        except (ValueError, IndexError):
            return 0

    def write(self, t: TurnTimes) -> None:
        self._turn += 1
        row = {
            "turn": self._turn, "wall_time": t.wall_time, "trigger": t.trigger, "outcome": t.outcome,
            "profile": t.profile, "language": t.language, **self.backends,
            "utterance_s": f"{t.utterance_s:.2f}", "sentences": t.sentences, "audio_s": f"{t.audio_s:.2f}",
            "vad_end_ms": t.ms(t.t_vad_end), "transcript_ms": t.ms(t.t_transcript),
            "first_token_ms": t.ms(t.t_first_token), "first_audio_ms": t.ms(t.t_first_audio),
            "playback_end_ms": t.ms(t.t_playback_end), "spk_end_seen": int(t.spk_end_seen),
            "spk_underruns": t.spk_underruns,
        }
        with self.path.open("a", newline="") as f:
            csv.DictWriter(f, fieldnames=COLUMNS).writerow(row)
        self.rows += 1


def now() -> float:
    return time.monotonic()
