"""Small units: audio helpers, energy VAD, name trigger, config safety."""
import numpy as np
import pytest

from lumi_app import audio
from lumi_app.config import APP_DIR, ConfigError, _refuse_secrets, load
from lumi_app.conversation import Settings
from lumi_app.trigger import NameOrWindowTrigger
from lumi_app.vad import EnergyVAD


def frames(pcm: bytes, size: int = 640):
    for i in range(0, len(pcm), size):
        yield pcm[i : i + size]


def noise(seconds: float, lsb: float = 3.0) -> bytes:
    rng = np.random.default_rng(0)
    return rng.normal(0, lsb, int(seconds * audio.SAMPLE_RATE)).astype("<i2").tobytes()


def feed(vad: EnergyVAD, pcm: bytes, t0: float = 0.0):
    out, t = [], t0
    for f in frames(pcm):
        t += 0.02
        u = vad.process(f, t)
        if u:
            out.append(u)
    return out


def test_vad_finds_one_utterance_with_timing():
    vad = EnergyVAD(end_silence_ms=300)
    pcm = noise(0.5) + audio.tone(220, 0.6, 0.05) + noise(0.6)
    utts = feed(vad, pcm)
    assert len(utts) == 1
    u = utts[0]
    assert 0.45 <= u.t_start <= 0.6
    assert 1.05 <= u.t_speech_end <= 1.2
    assert u.t_detected - u.t_speech_end == pytest.approx(0.3, abs=0.03)


def test_vad_ignores_clicks_and_works_on_a_quiet_mic():
    vad = EnergyVAD(end_silence_ms=300)
    assert feed(vad, noise(0.5) + audio.tone(220, 0.08, 0.3) + noise(0.6)) == []
    # A quiet PDM-like signal: -50 dBFS speech over a -80 dBFS floor still triggers.
    quiet = noise(0.5, 1.0) + audio.tone(220, 0.5, 0.003) + noise(0.6, 1.0)
    assert len(feed(EnergyVAD(end_silence_ms=300), quiet)) == 1


def test_normalise_and_resample():
    x = audio.pcm_to_float(audio.tone(440, 0.5, 0.01))
    y = audio.normalise(x)
    assert np.max(np.abs(y)) == pytest.approx(0.9, abs=0.01)
    r = audio.resample(np.zeros(22050, np.float32), 22050, 16000)
    assert r.size == 16000


@pytest.mark.parametrize("text", ["Lumi, how are you?", "hey LUMI!", "Lümi?", "lumis turn",
                                  "Lou me, come here", "Loomy what's up", "hi lumie"])
def test_name_variants_are_recognised(text):
    trig = NameOrWindowTrigger(["lumi", "loomy", "lou me"])
    assert trig.contains_name(text)


@pytest.mark.parametrize("text", ["lucky me", "hello there", "illuminate the room", "lemon"])
def test_other_words_are_not_the_name(text):
    assert not NameOrWindowTrigger(["lumi"]).contains_name(text)


def test_window_decides_by_utterance_end_time():
    trig = NameOrWindowTrigger(["lumi"])
    trig.open_window(until=10.0, reason="followup")
    assert trig.decide("what time is it", 9.9).addressed
    assert not trig.decide("what time is it", 10.1).addressed
    assert trig.decide("lumi what time is it", 99.0).reason == "name"


def test_defaults_match_the_spec():
    s = Settings()
    assert s.follow_up_s == 8.0 and s.double_tap_listen_s == 8.0 and s.mute_after_speech_s == 0.3


def test_config_refuses_keys_and_example_loads():
    with pytest.raises(ConfigError):
        _refuse_secrets({"brain": {"anthropic": {"api_key": "sk-ant-xyz"}}})
    cfg = load(APP_DIR / "config.example.toml")
    assert cfg["brain"]["anthropic"]["api_key_env"] == "ANTHROPIC_API_KEY"
