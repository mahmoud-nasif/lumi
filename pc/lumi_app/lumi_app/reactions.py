"""Small reactions to face-board events that need no language model.

Edit ``REACTIONS`` to change them; switch them all off with ``reactions = false`` in the
config. ``face`` is optional because the face board already animates most touch events
itself; only add one where the PC should override what the board shows.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Reaction:
    say: dict[str, str] = field(default_factory=dict)  # language -> sentence
    face: str | None = None  # e.g. "E happy"


REACTIONS: dict[str, Reaction] = {
    "MAD": Reaction(say={"en": "Hey! That was not very nice.",
                         "de": "He! Das war aber nicht nett."}),
    "WAKE": Reaction(say={"en": "Hello! I'm awake.", "de": "Hallo! Ich bin wach."},
                     face="E happy"),
    "TICKLE": Reaction(say={"en": "Hihi, that tickles!", "de": "Hihi, das kitzelt!"}),
    "LONELY": Reaction(say={"en": "Is anybody there?", "de": "Ist da jemand?"}),
}
