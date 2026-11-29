"""Load the TOML config and build the backends it names.

Secrets never live in the config: the Anthropic key comes from the environment variable
named by ``brain.anthropic.api_key_env``. A config that contains a key is refused.
"""
from __future__ import annotations

import os
import tomllib
from pathlib import Path
from typing import Any

from .brain import AnthropicBrain, Brain, EchoBrain, OllamaBrain
from .conversation import Settings
from .link import LumiLink
from .stt import FakeSpeechToText, FasterWhisperSpeechToText, SpeechToText
from .trigger import NameOrWindowTrigger
from .tts import FakeTextToSpeech, PiperTextToSpeech, TextToSpeech
from .vad import EnergyVAD, VoiceActivityDetector

APP_DIR = Path(__file__).resolve().parent.parent
_SECRET_KEYS = {"api_key", "apikey", "key", "token", "secret", "password"}

EXTRA_HINT = {
    "faster-whisper": "uv sync --extra stt",
    "piper": "uv sync --extra tts",
    "anthropic": "uv sync --extra anthropic",
}


class ConfigError(Exception):
    pass


def load(path: str | Path | None = None) -> dict[str, Any]:
    """Load ``path``, else ``config.toml``, else ``config.example.toml`` (next to the app)."""
    if path is None:
        path = APP_DIR / "config.toml"
        if not path.exists():
            path = APP_DIR / "config.example.toml"
    with open(path, "rb") as f:
        cfg = tomllib.load(f)
    _refuse_secrets(cfg)
    cfg["_path"] = str(path)
    return cfg


def _refuse_secrets(node: Any, where: str = "") -> None:
    if isinstance(node, dict):
        for k, v in node.items():
            if k.lower() in _SECRET_KEYS and isinstance(v, str) and v:
                raise ConfigError(f"{where}{k}: keys do not belong in the config; "
                                  "set an environment variable instead")
            _refuse_secrets(v, f"{where}{k}.")


def section(cfg: dict[str, Any], *names: str) -> dict[str, Any]:
    node: Any = cfg
    for n in names:
        node = node.get(n, {}) if isinstance(node, dict) else {}
    return node if isinstance(node, dict) else {}


def make_link(cfg: dict[str, Any], host: str | None = None) -> LumiLink:
    c = section(cfg, "link")
    # the robot's address: --host, else LUMI_HOST (firmware/config/.env, loaded by lumi_conf), else [link] host
    return LumiLink(host=host or os.environ.get("LUMI_HOST") or c.get("host", "lumi-head.local"),
                    control_port=int(c.get("control_port", 8100)),
                    mic_port=int(c.get("mic_port", 8101)),
                    speaker_port=int(c.get("speaker_port", 8102)),
                    reply_timeout=float(c.get("reply_timeout_s", 5.0)))


def make_vad(cfg: dict[str, Any]) -> VoiceActivityDetector:
    c = dict(section(cfg, "vad"))
    backend = c.pop("backend", "energy")
    if backend != "energy":
        raise ConfigError(f"unknown vad backend {backend!r} (available: energy)")
    return EnergyVAD(**c)


def make_stt(cfg: dict[str, Any]) -> SpeechToText:
    backend = section(cfg, "stt").get("backend", "fake")
    if backend == "fake":
        c = section(cfg, "stt", "fake")
        return FakeSpeechToText(c.get("transcripts", []), c.get("default", ""))
    if backend == "faster-whisper":
        _require("faster_whisper", backend)
        kw = dict(section(cfg, "stt", "faster_whisper"))
        kw.setdefault("initial_prompt", robot_name(cfg))  # biases recognition towards the robot's name
        return FasterWhisperSpeechToText(**kw)
    raise ConfigError(f"unknown stt backend {backend!r} (available: fake, faster-whisper)")


def make_brain(cfg: dict[str, Any]) -> Brain:
    backend = section(cfg, "brain").get("backend", "echo")
    if backend == "echo":
        return EchoBrain()
    if backend == "ollama":
        return OllamaBrain(**section(cfg, "brain", "ollama"))
    if backend == "anthropic":
        _require("anthropic", backend)
        return AnthropicBrain(**section(cfg, "brain", "anthropic"))
    raise ConfigError(f"unknown brain backend {backend!r} (available: echo, ollama, anthropic)")


def make_tts(cfg: dict[str, Any]) -> TextToSpeech:
    backend = section(cfg, "tts").get("backend", "fake")
    if backend == "fake":
        return FakeTextToSpeech(**section(cfg, "tts", "fake"))
    if backend == "piper":
        _require("piper", backend)
        c = dict(section(cfg, "tts", "piper"))
        return PiperTextToSpeech(voices=c.pop("voices", {}), base_dir=APP_DIR, **c)
    raise ConfigError(f"unknown tts backend {backend!r} (available: fake, piper)")


# Spellings Whisper produces for "Lumi" (the default name); another name only gets itself and its possessive, plus the owner's own list.
_LUMI_SPELLINGS = ["lumi", "lumie", "lumee", "lumy", "lummy", "loomi", "loomy", "lumi's", "lu mi", "lou me", "loo me", "lummi"]


def robot_name(cfg: dict[str, Any]) -> str:
    """The name the owner gave the robot ([robot] name, default Lumi)."""
    return str(section(cfg, "robot").get("name", "Lumi")).strip() or "Lumi"


def wake_names(cfg: dict[str, Any]) -> list[str]:
    """What counts as being addressed. [conversation] names, when present, is the owner's own complete list; otherwise it is built from
    the robot's name (plus the known Whisper spellings for Lumi) and [robot] aliases."""
    explicit = section(cfg, "conversation").get("names")
    if explicit is not None:
        return list(explicit)
    name = robot_name(cfg).lower()
    names = [name, f"{name}'s"] + [str(a).lower() for a in section(cfg, "robot").get("aliases", [])]
    if name == "lumi":
        names += _LUMI_SPELLINGS
    return list(dict.fromkeys(names))


def make_trigger(cfg: dict[str, Any]) -> NameOrWindowTrigger:
    c = section(cfg, "conversation")
    return NameOrWindowTrigger(wake_names(cfg), bool(c.get("fuzzy_names", True)), float(c.get("fuzzy_threshold", 0.85)))


def make_settings(cfg: dict[str, Any]) -> Settings:
    c, s = section(cfg, "conversation"), section(cfg, "session")
    return Settings(
        follow_up_s=float(c.get("follow_up_s", 8.0)),
        double_tap_listen_s=float(c.get("double_tap_listen_s", 8.0)),
        mute_after_speech_s=float(c.get("mute_after_speech_s", 0.3)),
        reactions=bool(c.get("reactions", True)),
        barge_in_events=tuple(c.get("barge_in_events", ["DOUBLE", "LONG"])),
        playback_timeout_margin_s=float(c.get("playback_timeout_margin_s", 3.0)),
        playback_ahead_s=float(c.get("playback_ahead_s", 0.5)),
        history_turns=int(s.get("history_turns", 6)),
        profile=s.get("profile", "default"),
        default_language=s.get("default_language", "en"),
        robot_name=robot_name(cfg),
    )


def backend_names(cfg: dict[str, Any]) -> dict[str, str]:
    """For the latency log: which backends (and models) produced a row."""
    stt = section(cfg, "stt").get("backend", "fake")
    if stt == "faster-whisper":
        stt += ":" + section(cfg, "stt", "faster_whisper").get("model", "base")
    brain = section(cfg, "brain").get("backend", "echo")
    if brain in ("ollama", "anthropic"):
        brain += ":" + section(cfg, "brain", brain).get("model", "?")
    tts = section(cfg, "tts").get("backend", "fake")
    vad = section(cfg, "vad").get("backend", "energy")
    return {"vad": vad, "stt": stt, "brain": brain, "tts": tts}


def use_fake_backends(cfg: dict[str, Any]) -> None:
    """``--fake-backends``: everything heavy replaced by the test doubles."""
    cfg.setdefault("stt", {})["backend"] = "fake"
    cfg.setdefault("brain", {})["backend"] = "echo"
    cfg.setdefault("tts", {})["backend"] = "fake"


def _require(module: str, backend: str) -> None:
    import importlib.util

    if importlib.util.find_spec(module) is None:
        raise ConfigError(f"backend {backend!r} needs an optional extra: "
                          f"{EXTRA_HINT.get(backend, 'uv sync --all-extras')}")
