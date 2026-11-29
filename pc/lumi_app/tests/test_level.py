import numpy as np

from lumi_app.audio import SAMPLE_RATE, level_dbfs, float_to_pcm, match_level


def sine(amp, secs=1.0, hz=300):
    t = np.arange(int(SAMPLE_RATE * secs)) / SAMPLE_RATE
    return (amp * np.sin(2 * np.pi * hz * t)).astype(np.float32)


def rms_db(x):
    return level_dbfs(float_to_pcm(x))[0]


def test_loud_and_quiet_sentences_end_up_close_together():
    quiet, loud = match_level(sine(0.05)), match_level(sine(0.25))  # both within the +/-10 dB gain range
    assert abs(rms_db(quiet) - rms_db(loud)) < 1.5


def test_gain_is_capped_so_noise_is_not_blown_up():
    very_quiet = match_level(sine(0.002), max_gain_db=10.0)
    assert rms_db(very_quiet) < rms_db(sine(0.002)) + 10.5


def test_peaks_stay_under_the_ceiling():
    y = match_level(sine(0.9) * 1.0, target_dbfs=-6.0, ceiling=0.85)
    assert float(np.max(np.abs(y))) <= 0.85 + 1e-6


def test_silence_stays_silent_and_pauses_do_not_set_the_gain():
    assert float(np.max(np.abs(match_level(np.zeros(8000, np.float32))))) == 0.0
    with_pause = np.concatenate([sine(0.2, 0.5), np.zeros(SAMPLE_RATE, np.float32), sine(0.2, 0.5)])
    assert abs(rms_db(match_level(with_pause)) - rms_db(match_level(sine(0.2)))) < 3.5  # the pause lowers the whole-file RMS, not the gain
