"""Reads firmware/config/.env, the single file for Lumi's secrets and configuration. Standard library only.

    import lumi_env
    lumi_env.apply()            # puts the values into os.environ, keeping variables that are already set
    lumi_env.get("LUMI_HOST")   # one value (environment first, then the file), or the default

The file format is KEY=value, one per line, '#' starts a comment, no quotes, the value is everything after the first '='.
"""
from __future__ import annotations

import os
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parent / ".env"


def read(path: Path | None = None) -> dict[str, str]:
    values: dict[str, str] = {}
    p = path or ENV_FILE
    if not p.is_file():
        return values
    for raw in p.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if key:
            values[key] = value.strip()
    return values


def apply(path: Path | None = None) -> dict[str, str]:
    """Sets os.environ for every key of the file that is not set (or empty) there already; returns what the file holds."""
    values = read(path)
    for k, v in values.items():
        if v and not os.environ.get(k):
            os.environ[k] = v
    return values


def get(key: str, default: str = "") -> str:
    return os.environ.get(key) or read().get(key, default) or default
