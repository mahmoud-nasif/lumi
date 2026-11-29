"""Rule R2: only text may leave the PC towards a language model.

1. The Brain entry point refuses anything that is not ``str`` (bytes, arrays, ...).
2. In a full turn, the backend receives ``str`` only (covered in test_conversation too).
3. The hosted backend's real HTTP request body, captured by a local fake API server,
   contains only text: no image, audio or document blocks, no binary payloads.
"""
import asyncio
import json
import os
from pathlib import Path

import numpy as np
import pytest

from conftest import make_rig, run, speech, wait_until
from lumi_app.brain import AnthropicBrain, EchoBrain, OllamaBrain
from lumi_app.session import Session, Turn

FORBIDDEN_KEYS = {"image", "audio", "input_audio", "document", "source", "data", "media_type",
                  "file_id", "image_url"}
FORBIDDEN_TYPES = {"image", "audio", "input_audio", "document", "file", "container_upload"}


@pytest.mark.parametrize("bad", [b"pcm", bytearray(b"pcm"), memoryview(b"pcm"),
                                 np.zeros(16, np.int16), 42, None])
def test_brain_refuses_non_text(bad):
    async def go():
        async for _ in EchoBrain().reply(bad, Session()):
            pass
    with pytest.raises(TypeError):
        asyncio.run(go())


def test_str_subclass_and_bad_session_refused():
    class Sneaky(str):
        payload = b"\x00" * 100

    async def go(text, session):
        async for _ in EchoBrain().reply(text, session):
            pass
    with pytest.raises(TypeError):
        asyncio.run(go(Sneaky("hi"), Session()))
    with pytest.raises(TypeError):
        asyncio.run(go("hi", {"audio": b"x"}))
    with pytest.raises(TypeError):
        Turn(b"hi", "ok")
    with pytest.raises(TypeError):
        Session(history=[Turn("a", "b")])  # must be a tuple of Turn


def test_only_str_reaches_the_backend_in_a_turn(tmp_path):
    class Recorder(EchoBrain):
        def __init__(self):
            super().__init__()
            self.seen = []

        async def _stream(self, text, session):
            self.seen.append((type(text), type(session.history), session.profile, session.language))
            async for p in super()._stream(text, session):
                yield p

    async def go():
        rig = await make_rig(tmp_path, ["Lumi, hello."], brain=Recorder())
        try:
            rig.head.say(speech(0.4))
            await wait_until(lambda: rig.conv.stats.turns, 10)
            assert rig.brain.seen == [(str, tuple, "default", "en")]
        finally:
            await rig.close()
    run(go())


def scan(node, path="body"):
    """Every leaf of the JSON body is a str/int/float/bool/None; no media keys or block types."""
    if isinstance(node, dict):
        for k, v in node.items():
            assert k not in FORBIDDEN_KEYS, f"{path}.{k}"
            if k == "type":
                assert v not in FORBIDDEN_TYPES, f"{path}.type={v}"
            scan(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            scan(v, f"{path}[{i}]")
    else:
        assert isinstance(node, (str, int, float, bool, type(None))), path


SSE = [
    {"type": "message_start", "message": {
        "id": "msg_test", "type": "message", "role": "assistant", "model": "claude-opus-5-5",
        "content": [], "stop_reason": None, "stop_sequence": None,
        "usage": {"input_tokens": 10, "output_tokens": 1}}},
    {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
    {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "[happy] Hello "}},
    {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "there. [wink] Bye."}},
    {"type": "content_block_stop", "index": 0},
    {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None},
     "usage": {"output_tokens": 8}},
    {"type": "message_stop"},
]


async def fake_api():
    """A local stand-in for the Messages API that records each request and streams SSE."""
    captured: list[dict] = []

    async def handler(reader, writer):
        head = await reader.readuntil(b"\r\n\r\n")
        lines = head.decode().split("\r\n")
        headers = {l.split(":", 1)[0].lower(): l.split(":", 1)[1].strip() for l in lines[1:] if ":" in l}
        body = await reader.readexactly(int(headers.get("content-length", 0)))
        captured.append({"path": lines[0].split()[1], "headers": headers, "body": json.loads(body)})
        writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\n"
                     b"Cache-Control: no-cache\r\nConnection: close\r\n\r\n")
        for ev in SSE:
            writer.write(f"event: {ev['type']}\ndata: {json.dumps(ev)}\n\n".encode())
        await writer.drain()
        writer.close()

    srv = await asyncio.start_server(handler, "127.0.0.1", 0)
    return srv, srv.sockets[0].getsockname()[1], captured


def test_anthropic_request_body_is_text_only():
    anthropic = pytest.importorskip("anthropic")

    async def go():
        srv, port, captured = await fake_api()
        client = anthropic.AsyncAnthropic(api_key="test-key-not-real",
                                          base_url=f"http://127.0.0.1:{port}", max_retries=0)
        brain = AnthropicBrain(client=client)
        session = Session("default", "de", (Turn("Hallo Lumi", "[happy] Hallo!"),))
        out = "".join([p async for p in brain.reply("Wie geht es dir?", session)])
        srv.close()
        return out, captured

    out, captured = asyncio.run(go())
    assert out == "[happy] Hello there. [wink] Bye."
    assert len(captured) == 1
    req = captured[0]
    assert req["path"].startswith("/v1/messages")
    body = req["body"]
    scan(body)
    assert set(body) <= {"model", "max_tokens", "system", "messages", "output_config", "fallbacks",
                         "stream"}
    assert body["model"] == "claude-opus-5-5" and body["fallbacks"] == "default"
    assert all(type(m["content"]) is str for m in body["messages"])
    assert [m["role"] for m in body["messages"]] == ["user", "assistant", "user"]
    assert "German" in body["system"]
    assert "server-side-fallback-2026-07-01" in req["headers"].get("anthropic-beta", "")
    # Nothing about the owner travels along: no login name or home path in body or headers.
    sent = json.dumps(req)
    assert str(Path.home()) not in sent
    if os.environ.get("USER"):
        assert os.environ["USER"] not in sent


def test_ollama_request_body_is_text_only():
    body = OllamaBrain().build_request("hi", Session())
    scan(body)
    assert all(type(m["content"]) is str for m in body["messages"])
