"""The conversation session handed to a brain: text only, by construction."""
from __future__ import annotations

from dataclasses import dataclass, field

LANGUAGES = ("en", "de")
PROFILES = ("default", "kids")


def require_text(value: object, what: str) -> str:
    """Product rule R2: only text may leave the PC towards a language model.

    ``type(...) is str`` on purpose: bytes, bytearray, memoryview, numpy arrays and str
    subclasses carrying extra payload are all refused.
    """
    if type(value) is not str:
        raise TypeError(f"{what} must be str (text only, rule R2), got {type(value).__name__}")
    return value


@dataclass(frozen=True)
class Turn:
    user: str
    assistant: str  # as the model wrote it, tags included, so it keeps the format

    def __post_init__(self) -> None:
        require_text(self.user, "Turn.user")
        require_text(self.assistant, "Turn.assistant")


@dataclass(frozen=True)
class Session:
    profile: str = "default"
    language: str = "en"
    history: tuple[Turn, ...] = field(default_factory=tuple)
    robot_name: str = "Lumi"  # what the owner calls the robot: the wake name, and "You are <name>" in the prompt

    def __post_init__(self) -> None:
        require_text(self.profile, "Session.profile")
        require_text(self.language, "Session.language")
        require_text(self.robot_name, "Session.robot_name")
        if not self.robot_name.strip() or len(self.robot_name) > 40 or "\n" in self.robot_name:
            raise ValueError("robot_name must be a short single-line name")
        if self.profile not in PROFILES:
            raise ValueError(f"unknown profile {self.profile!r}")
        if self.language not in LANGUAGES:
            raise ValueError(f"unsupported language {self.language!r}")
        if type(self.history) is not tuple or not all(type(t) is Turn for t in self.history):
            raise TypeError("Session.history must be a tuple of Turn")

    def with_turn(self, user: str, assistant: str, keep: int) -> "Session":
        hist = (self.history + (Turn(user, assistant),))[-keep:] if keep > 0 else ()
        return Session(self.profile, self.language, hist, self.robot_name)

    def with_language(self, language: str) -> "Session":
        return Session(self.profile, language, self.history, self.robot_name)
