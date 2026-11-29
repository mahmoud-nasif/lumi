"""Shared helpers: a fake robot on free ports, a connected link, a running conversation."""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Awaitable, Callable

from fake_head import FakeHead
from lumi_app.audio import tone
from lumi_app.brain import Brain, EchoBrain
from lumi_app.conversation import Conversation, Settings
from lumi_app.latency import LatencyLog
from lumi_app.link import LumiLink
from lumi_app.reactions import Reaction
from lumi_app.stt import FakeSpeechToText
from lumi_app.trigger import NameOrWindowTrigger
from lumi_app.tts import FakeTextToSpeech
from lumi_app.vad import EnergyVAD

BACKENDS = {"vad": "energy", "stt": "fake", "brain": "echo", "tts": "fake"}


def speech(seconds: float) -> bytes:
    """Stand-in for a spoken utterance: a clear tone well above the mic noise."""
    return tone(220, seconds, 0.2)


async def wait_until(pred: Callable[[], bool], timeout: float = 10.0, step: float = 0.01) -> None:
    end = time.monotonic() + timeout
    while not pred():
        if time.monotonic() > end:
            raise AssertionError("condition not reached within %.1f s" % timeout)
        await asyncio.sleep(step)


async def start_head(**kw) -> FakeHead:
    kw.setdefault("control_port", 0)
    kw.setdefault("mic_port", 0)
    kw.setdefault("speaker_port", 0)
    head = FakeHead(**kw)
    await head.start()
    return head


def link_for(head: FakeHead, **kw) -> LumiLink:
    return LumiLink("127.0.0.1", head.ports["control"], head.ports["mic"], head.ports["speaker"], **kw)


@dataclass
class Rig:
    head: FakeHead
    link: LumiLink
    conv: Conversation
    stt: FakeSpeechToText
    tts: FakeTextToSpeech
    brain: Brain
    task: asyncio.Task
    csv: Path

    def face_commands(self) -> list[str]:
        return [c for c in self.head.commands if c.startswith("face ")]

    async def close(self) -> None:
        self.task.cancel()
        await asyncio.gather(self.task, return_exceptions=True)
        await self.link.close()
        await self.head.stop()


async def make_rig(tmp_path: Path, transcripts: list[str], settings: Settings | None = None,
                   brain: Brain | None = None, seconds_per_char: float = 0.004,
                   reactions: dict[str, Reaction] | None = None,
                   brain_factory: Callable[[FakeHead], Brain] | None = None) -> Rig:
    head = await start_head()
    link = link_for(head)
    await link.connect()
    stt = FakeSpeechToText(transcripts)
    tts = FakeTextToSpeech(seconds_per_char=seconds_per_char, min_s=0.15)
    if brain_factory is not None:
        brain = brain_factory(head)
    brain = brain or EchoBrain()
    csv = tmp_path / "logs" / "turns.csv"
    conv = Conversation(link, EnergyVAD(end_silence_ms=300), stt, brain, tts,
                        NameOrWindowTrigger(["lumi", "loomy"]), LatencyLog(csv, BACKENDS),
                        settings or Settings(), reactions)
    task = asyncio.create_task(conv.run())
    await asyncio.sleep(0.1)  # let the mic stream start
    return Rig(head, link, conv, stt, tts, brain, task, csv)


def run(coro: Awaitable) -> None:
    asyncio.run(asyncio.wait_for(coro, 25))
