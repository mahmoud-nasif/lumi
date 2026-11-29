"""Brains: text in, streamed text out. Audio and images can never reach them (rule R2).

``Brain.reply`` is the only entry point. It checks that the input is ``str`` and the
session is a text-only ``Session`` before any backend code runs, so a backend cannot be
handed bytes by mistake. Backends implement ``_stream``.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import threading
import urllib.request
from abc import ABC, abstractmethod
from typing import Any, AsyncIterator

from .emotion import EMOTIONS
from .session import Session, require_text

log = logging.getLogger(__name__)

LANGUAGE_NAMES = {"en": "English", "de": "German"}

_PROMPT = """You are {name}, a small bunny-shaped desk robot with a round face display. \
You talk with people through a speaker, so everything you write is read aloud.

Rules for every answer:
- Answer in {language}, the language the person just used.
- Keep it short: one to three short sentences, as in a friendly spoken chat.
- Start every sentence with exactly one emotion tag in square brackets, chosen from: \
{emotions}. Example: [happy] Nice to see you. [surprised] You got a new plant!
- Plain spoken words only: no lists, no markdown, no emoji, no URLs, no code.
- Spell out numbers and symbols the way you would say them.
- If you did not understand, say so briefly and ask again.
{profile_rules}"""

_PROFILE_RULES = {
    "default": "",
    # Placeholder for the later kids profile; the field already travels with every session.
    "kids": "- You are talking with a child: use simple words, be kind and patient, avoid "
            "scary or adult topics, and suggest asking a grown-up for anything risky.\n",
}

_APOLOGY = {
    "en": "[sad] Sorry, I can't think right now. Please try again in a moment.",
    "de": "[sad] Entschuldige, ich kann gerade nicht nachdenken. Versuch es gleich noch einmal.",
}
_DECLINE = {
    "en": "[sad] Sorry, I can't help with that one.",
    "de": "[sad] Tut mir leid, dabei kann ich nicht helfen.",
}


def system_prompt(session: Session) -> str:
    return _PROMPT.format(name=session.robot_name,
                          language=LANGUAGE_NAMES[session.language],
                          emotions=", ".join(EMOTIONS),
                          profile_rules=_PROFILE_RULES[session.profile])


def chat_messages(text: str, session: Session) -> list[dict[str, str]]:
    """History plus the new user text, as plain role/content strings."""
    msgs: list[dict[str, str]] = []
    for t in session.history:
        msgs.append({"role": "user", "content": t.user})
        msgs.append({"role": "assistant", "content": t.assistant})
    msgs.append({"role": "user", "content": text})
    return msgs


class Brain(ABC):
    name = "base"

    async def reply(self, text: str, session: Session) -> AsyncIterator[str]:
        """Stream the reply as text deltas. Refuses anything that is not text."""
        require_text(text, "brain input")
        if type(session) is not Session:
            raise TypeError("session must be a lumi_app.session.Session")
        async for delta in self._stream(text, session):
            yield require_text(delta, "brain output")

    @abstractmethod
    def _stream(self, text: str, session: Session) -> AsyncIterator[str]: ...

    async def warm_up(self) -> None:
        """Optional: load models or open connections before the first turn."""


class EchoBrain(Brain):
    """For tests: answers with two tagged sentences, streamed in small pieces."""

    name = "echo"

    def __init__(self, delay_s: float = 0.0) -> None:
        self.delay_s = delay_s
        self.calls: list[tuple[str, Session]] = []

    async def _stream(self, text: str, session: Session) -> AsyncIterator[str]:
        self.calls.append((text, session))
        heard = "Ich habe dich gehört." if session.language == "de" else "I heard you."
        said = "Du hast gesagt:" if session.language == "de" else "You said:"
        reply = f"[happy] {heard} [surprised] {said} {text.strip()}"
        for i in range(0, len(reply), 7):  # stream like a model would
            if self.delay_s:
                await asyncio.sleep(self.delay_s)
            yield reply[i : i + 7]


class OllamaBrain(Brain):
    """Local model through Ollama's HTTP API (``/api/chat``, streamed NDJSON)."""

    name = "ollama"

    def __init__(self, url: str = "http://127.0.0.1:11434", model: str = "llama3.2:3b",
                 keep_alive: str = "30m", timeout_s: float = 60.0,
                 options: dict[str, Any] | None = None) -> None:
        self.url = url.rstrip("/")
        self.model = model
        self.keep_alive = keep_alive
        self.timeout_s = timeout_s
        self.options = options or {}

    def build_request(self, text: str, session: Session) -> dict[str, Any]:
        return {
            "model": self.model,
            "stream": True,
            "keep_alive": self.keep_alive,
            "options": self.options,
            "messages": [{"role": "system", "content": system_prompt(session)},
                         *chat_messages(text, session)],
        }

    async def warm_up(self) -> None:
        """Load the model into memory now (it can take a minute the first time), so turn one is not the one that waits."""
        def load() -> None:
            body = json.dumps({"model": self.model, "prompt": "", "keep_alive": self.keep_alive, "stream": False}).encode()
            req = urllib.request.Request(f"{self.url}/api/generate", data=body, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=max(self.timeout_s, 240.0)) as resp:
                resp.read()
        try:
            await asyncio.to_thread(load)
        except Exception as e:  # the app still starts; the first turn then reports the problem
            log.warning("ollama warm-up failed: %s", e)

    async def _stream(self, text: str, session: Session) -> AsyncIterator[str]:
        body = json.dumps(self.build_request(text, session)).encode()
        loop = asyncio.get_running_loop()
        q: asyncio.Queue[object] = asyncio.Queue()
        done = object()

        def worker() -> None:  # urllib blocks, so it reads the stream in a thread
            try:
                req = urllib.request.Request(f"{self.url}/api/chat", data=body,
                                             headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                    for line in resp:
                        if not line.strip():
                            continue
                        chunk = json.loads(line)
                        piece = chunk.get("message", {}).get("content", "")
                        if piece:
                            loop.call_soon_threadsafe(q.put_nowait, piece)
                        if chunk.get("done"):
                            break
            except Exception as e:  # network, HTTP or JSON errors end the reply
                loop.call_soon_threadsafe(q.put_nowait, e)
            finally:
                loop.call_soon_threadsafe(q.put_nowait, done)

        threading.Thread(target=worker, daemon=True).start()
        got_text = False
        while True:
            item = await q.get()
            if item is done:
                break
            if isinstance(item, Exception):
                log.error("ollama: %s", item)
                if not got_text:
                    yield _APOLOGY[session.language]
                break
            got_text = True
            yield str(item)


class AnthropicBrain(Brain):
    """Claude through the official SDK, streamed. The key comes from the environment only."""

    name = "anthropic"

    def __init__(self, model: str = "claude-opus-5-5", effort: str = "low",
                 max_tokens: int = 4096, fallbacks: str = "default",
                 api_key_env: str = "ANTHROPIC_API_KEY", client: Any = None) -> None:
        self.model = model
        self.effort = effort
        self.max_tokens = max_tokens
        self.fallbacks = fallbacks
        self.api_key_env = api_key_env
        self._client = client  # tests inject a client pointed at a local fake server

    def _get_client(self) -> Any:
        if self._client is None:
            import anthropic  # lazy: optional extra

            key = os.environ.get(self.api_key_env)
            # With no key set the SDK falls back to its own credential chain (ant auth login).
            self._client = anthropic.AsyncAnthropic(api_key=key) if key else anthropic.AsyncAnthropic()
        return self._client

    def build_request(self, text: str, session: Session) -> dict[str, Any]:
        """The complete request body: system prompt plus text messages, nothing else.

        Thinking is left at the model default (adaptive on Claude Opus 5.5, which cannot
        turn it off); ``effort: low`` keeps the time to first word short for chat.
        """
        params: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": system_prompt(session),
            "messages": chat_messages(text, session),
            "output_config": {"effort": self.effort},
        }
        if self.fallbacks:
            # Server-side refusal fallback: a declined request is re-run on a fallback model
            # inside the same call instead of simply stopping.
            params["betas"] = ["server-side-fallback-2026-07-01"]
            params["fallbacks"] = self.fallbacks
        return params

    async def _stream(self, text: str, session: Session) -> AsyncIterator[str]:
        import anthropic  # lazy: optional extra

        client = self._get_client()
        params = self.build_request(text, session)
        api = client.beta.messages if "betas" in params else client.messages
        got_text = False
        try:
            async with api.stream(**params) as stream:
                async for piece in stream.text_stream:
                    got_text = True
                    yield piece
                final = await stream.get_final_message()
            if final.stop_reason == "refusal":
                # The whole fallback chain declined. Partial text may already be spoken.
                log.info("anthropic: refusal (%s)", getattr(final, "stop_details", None))
                yield " " + _DECLINE[session.language]
            elif not got_text:
                yield _APOLOGY[session.language]
        except anthropic.AuthenticationError as e:
            log.error("anthropic: authentication failed, check %s: %s", self.api_key_env, e)
            yield _APOLOGY[session.language]
        except anthropic.RateLimitError as e:
            log.error("anthropic: rate limited: %s", e)
            yield _APOLOGY[session.language]
        except anthropic.APIStatusError as e:
            log.error("anthropic: HTTP %s: %s", e.status_code, e)
            yield _APOLOGY[session.language]
        except anthropic.APIConnectionError as e:
            log.error("anthropic: connection failed: %s", e)
            yield _APOLOGY[session.language]
