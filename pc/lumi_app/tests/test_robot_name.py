"""The robot's name is one setting: wake names, the model's prompt and the recogniser's hint follow it."""
import pytest

from lumi_app import config as C
from lumi_app.brain import system_prompt
from lumi_app.session import Session


def test_default_name_is_lumi_with_its_whisper_spellings():
    assert C.robot_name({}) == "Lumi"
    names = C.wake_names({})
    assert "lumi" in names and "loomi" in names and "lumi's" in names


def test_another_name_replaces_the_lumi_spellings():
    cfg = {"robot": {"name": "Buddy", "aliases": ["Budi"]}}
    assert C.wake_names(cfg) == ["buddy", "buddy's", "budi"]


def test_owner_list_wins_when_given():
    cfg = {"robot": {"name": "Buddy"}, "conversation": {"names": ["bobo"]}}
    assert C.wake_names(cfg) == ["bobo"]


def test_trigger_answers_to_the_new_name_only():
    trig = C.make_trigger({"robot": {"name": "Buddy"}})
    assert trig.decide("Hey Buddy, what time is it?", 1.0).addressed
    assert not trig.decide("Hey Lumi, what time is it?", 2.0).addressed


def test_prompt_uses_the_name():
    assert "You are Buddy," in system_prompt(Session(robot_name="Buddy"))
    assert "You are Lumi," in system_prompt(Session())


def test_name_travels_with_the_session():
    s = Session(robot_name="Buddy").with_turn("hi", "[happy] hello", 3).with_language("de")
    assert s.robot_name == "Buddy"


@pytest.mark.parametrize("bad", ["", "   ", "a\nb", "x" * 41])
def test_bad_names_are_refused(bad):
    with pytest.raises(ValueError):
        Session(robot_name=bad)


def test_stt_hint_follows_the_name(monkeypatch):
    seen = {}

    class Fake:
        def __init__(self, **kw):
            seen.update(kw)

    monkeypatch.setattr(C, "FasterWhisperSpeechToText", Fake)
    monkeypatch.setattr(C, "_require", lambda *a, **k: None)
    C.make_stt({"robot": {"name": "Buddy"}, "stt": {"backend": "faster-whisper"}})
    assert seen["initial_prompt"] == "Buddy"
