"""Whole turns against the fake robot with fake STT, echo brain and fake TTS."""
import asyncio
import csv

from conftest import make_rig, run, speech, wait_until
from lumi_app.brain import EchoBrain
from lumi_app.conversation import Settings, State
from lumi_app.reactions import Reaction


class SpyBrain(EchoBrain):
    """Echo brain that notes what the robot's face had received when it was called."""

    def __init__(self, head):
        super().__init__()
        self.head = head
        self.commands_at_call: list[list[str]] = []
        self.inputs: list[object] = []

    async def _stream(self, text, session):
        self.commands_at_call.append(list(self.head.commands))
        self.inputs.append(text)
        async for piece in super()._stream(text, session):
            yield piece


def test_full_turn(tmp_path):
    async def go():
        rig = await make_rig(tmp_path, ["Lumi, how are you?"], brain_factory=SpyBrain)
        try:
            rig.head.say(speech(0.5))
            await wait_until(lambda: rig.conv.stats.turns, 10)
            turn = rig.conv.stats.turns[0]
            assert turn.outcome == "ok" and turn.trigger == "name"

            # The thinking face reached the robot before the brain was called (and the listening ring went out).
            assert "face THINK 1" in rig.brain.commands_at_call[0]
            assert rig.brain.commands_at_call[0].index("face LISTEN 0") < rig.brain.commands_at_call[0].index("face THINK 1")
            assert rig.brain.inputs == ["Lumi, how are you?"]

            # One face E per spoken sentence, in order, then the listening face.
            faces = rig.face_commands()
            after = faces[faces.index("face THINK 1") + 1:]
            assert after[0] == "face THINK 0"          # the thinking face ends just before the first sentence is spoken
            after = after[1:]
            spoken = rig.conv.stats.spoken
            assert [s.text for s in spoken] == ["I heard you.", "You said: Lumi, how are you?"]
            assert after[: len(spoken)] == [f"face E {s.emotion}" for s in spoken]
            assert after[: len(spoken)] == ["face E happy", "face E surprised"]
            tail = after[len(spoken):]
            assert tail[:2] == ["face E neutral", "face G 0 0"] and tail[2].startswith("face LISTEN 1 ") and len(tail) == 3   # listening: face, gaze, ring

            # The speaker got the audio of every sentence, in order, intact.
            assert [t for t, _ in rig.tts.outputs] == [s.text for s in spoken]
            assert bytes(rig.head.played) == b"".join(p for _, p in rig.tts.outputs)
            assert turn.spk_end_seen

            # Exactly one CSV row, times in a sensible order.
            rows = list(csv.DictReader(rig.csv.open()))
            assert len(rows) == 1
            r = rows[0]
            assert r["stt"] == "fake" and r["brain"] == "echo" and r["tts"] == "fake"
            t = [float(r[k]) for k in ("vad_end_ms", "transcript_ms", "first_token_ms",
                                         "first_audio_ms", "playback_end_ms")]
            assert t == sorted(t) and t[0] >= 250  # VAD hangover is 300 ms
            assert r["sentences"] == "2" and r["spk_end_seen"] == "1"
            assert rig.conv.state == State.FOLLOW_UP
        finally:
            await rig.close()
    run(go())


def test_not_addressed_without_name(tmp_path):
    async def go():
        rig = await make_rig(tmp_path, ["what a nice day"])
        try:
            rig.head.say(speech(0.5))
            await wait_until(lambda: rig.conv.stats.ignored, 10)
            assert rig.conv.stats.ignored == ["what a nice day"]
            assert rig.conv.stats.turns == []
            assert "face THINK 1" not in rig.head.commands
        finally:
            await rig.close()
    run(go())


def test_half_duplex_gating(tmp_path):
    async def go():
        rig = await make_rig(tmp_path, ["Lumi, tell me something."], seconds_per_char=0.03)
        conv = rig.conv
        try:
            rig.head.say(speech(0.5))
            await wait_until(lambda: conv.state == State.SPEAKING, 10)
            # Talk while Lumi talks (about 1.4 s of reply audio): must be thrown away.
            rig.head.say(speech(0.6))
            await wait_until(lambda: conv.stats.turns, 10)
            t_end = conv.stats.turns[0].t_playback_end
            assert conv.stats.turns[0].spk_end_seen
            assert len(rig.stt.calls) == 1  # only the first utterance was transcribed
            # Talk again straight after EV SPK END: the first 300 ms are muted.
            rig.head.say(speech(0.8))
            await wait_until(lambda: len(conv.stats.transcribed) == 2, 10)
            second = conv.stats.transcribed[1]
            assert second.t_start >= t_end + 0.3
            assert rig.stt.calls[1][0] >= t_end + 0.3
            # The muted onset is not in the audio: about 0.5 s of the 0.8 s are voiced.
            assert second.t_speech_end - second.t_start <= 0.6
        finally:
            await rig.close()
    run(go())


def test_follow_up_window(tmp_path):
    async def go():
        settings = Settings(follow_up_s=1.0)  # 8 s in the product; shortened to keep tests fast
        rig = await make_rig(tmp_path, ["Lumi, hi.", "what time is it", "and now"], settings=settings)
        conv = rig.conv
        try:
            rig.head.say(speech(0.4))
            await wait_until(lambda: len(conv.stats.turns) == 1, 10)
            await asyncio.sleep(0.35)  # past the 300 ms mute
            rig.head.say(speech(0.4))  # no name, inside the window: answered
            await wait_until(lambda: len(conv.stats.turns) == 2, 10)
            assert conv.stats.turns[1].trigger == "followup"
            t_end = conv.stats.turns[1].t_playback_end
            await wait_until(lambda: conv.state == State.IDLE, 5)
            assert conv.state == State.IDLE
            rig.head.say(speech(0.4))  # no name, window over: ignored
            await wait_until(lambda: conv.stats.ignored, 10)
            assert conv.stats.ignored == ["and now"]
            assert len(conv.stats.turns) == 2
            assert conv.stats.transcribed[2].t_speech_end > t_end + 1.0
        finally:
            await rig.close()
    run(go())


def test_double_tap_opens_listening(tmp_path):
    async def go():
        rig = await make_rig(tmp_path, ["what's the weather"])
        conv = rig.conv
        try:
            await rig.head.inject_event("FACE DOUBLE")
            await wait_until(lambda: conv.state == State.LISTENING, 3)
            await wait_until(lambda: rig.face_commands()[-3:-1] == ["face E neutral", "face G 0 0"] and rig.face_commands()[-1].startswith("face LISTEN 1"), 3)
            rig.head.say(speech(0.4))
            await wait_until(lambda: conv.stats.turns, 10)
            assert conv.stats.turns[0].trigger == "double"
        finally:
            await rig.close()
    run(go())


def test_barge_in_by_touch(tmp_path):
    async def go():
        rig = await make_rig(tmp_path, ["Lumi, tell me a long story."], seconds_per_char=0.06)
        conv = rig.conv
        try:
            rig.head.say(speech(0.4))
            await wait_until(lambda: conv.state == State.SPEAKING, 10)
            await asyncio.sleep(0.3)
            await rig.head.inject_event("FACE LONG")
            await wait_until(lambda: conv.stats.turns, 5)
            assert conv.stats.turns[0].outcome == "barge_in"
            await wait_until(lambda: "spk stop" in rig.head.commands, 2)
            await wait_until(lambda: conv.state == State.IDLE, 2)
            total = sum(len(p) for _, p in rig.tts.outputs)
            await asyncio.sleep(0.3)
            assert len(rig.head.played) < total / 2
            # Lumi still works afterwards (short replies now, to keep the test quick).
            rig.tts.seconds_per_char = 0.004
            rig.stt.script.append("Lumi, are you ok?")
            await asyncio.sleep(0.35)
            rig.head.say(speech(0.4))
            await wait_until(lambda: len(conv.stats.turns) == 2, 15)
            assert conv.stats.turns[1].outcome == "ok"
        finally:
            await rig.close()
    run(go())


def test_reactions_and_switch_off(tmp_path):
    async def go():
        table = {"MAD": Reaction(say={"en": "Hey, not nice."})}
        rig = await make_rig(tmp_path, [], reactions=table)
        try:
            await rig.head.inject_event("FACE MAD")
            await wait_until(lambda: rig.tts.outputs and rig.conv.state == State.IDLE
                             and len(rig.head.played) > 0, 5)
            assert rig.tts.outputs[0][0] == "Hey, not nice."
        finally:
            await rig.close()

        rig = await make_rig(tmp_path, [], reactions=table, settings=Settings(reactions=False))
        try:
            await rig.head.inject_event("FACE MAD")
            await asyncio.sleep(0.5)
            assert rig.tts.outputs == [] and len(rig.head.played) == 0
        finally:
            await rig.close()
    run(go())
