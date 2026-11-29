# Lumi PC app (v0)

Lumi's brain runs on the PC. The robot (XIAO ESP32-S3 + face board) is a server speaking
**Lumi link v1**: control on TCP 8100, microphone PCM on 8101, speaker PCM on 8102
(s16le, mono, 16 kHz). This app listens, decides whether it is being talked to, asks a
language model, and speaks the answer with one face expression per sentence.

Only text ever goes to a language model (rule R2): speech to text and text to speech run
locally, and the brain interface refuses anything that is not `str`.

## Install

```bash
cd "pc/lumi_app"
uv sync                      # light core: numpy (+ pytest and anthropic for the tests)
uv sync --extra stt          # + faster-whisper (CPU, int8)
uv sync --extra tts          # + Piper
uv sync --all-extras         # everything (stt, tts, anthropic, mic)
```

Note: a plain `uv sync` removes extras that were installed earlier. `uv run` keeps them.
The packages stay in the uv cache, so reinstalling is fast.

Piper voices (about 63 MB each) go in `voices/` (git-ignored):

```bash
uv run --extra tts python -m piper.download_voices en_US-lessac-medium de_DE-thorsten-medium --data-dir voices
```

The Whisper model (`base`: 145 MB) downloads into the Hugging Face cache the first time
it loads. Settings: copy `config.example.toml` to `config.toml` (git-ignored) and edit
it. Keys are never put in the config. Set them in the environment:

```bash
export ANTHROPIC_API_KEY=...   # only for brain.backend = "anthropic"
```

## Run against the fake robot

Terminal 1 (a stand-in robot on localhost; type `FACE DOUBLE`, `FACE MAD`, ... to inject events):

```bash
uv run python fake_head.py --mic-wav some_speech.wav --record played.wav
```

Terminal 2:

```bash
uv run python link_check.py --host 127.0.0.1                     # every step should PASS
uv run python -m lumi_app --host 127.0.0.1 --fake-backends       # no models, no network
uv run --extra stt --extra tts python -m lumi_app --host 127.0.0.1   # real STT/TTS, brain from config
```

`fake_head.py` scales the WAV down by 10 (`--mic-gain 0.1`) to imitate the quiet PDM
microphone. `--mic-device` uses the PC's microphone (needs `--extra mic`).

## Run against the real robot

```bash
uv run python link_check.py                       # host lumi-head.local; --host <ip> if mDNS fails
uv run --all-extras python -m lumi_app            # config.toml, else config.example.toml
```

`link_check.py` prints the mic level. If utterances are missed or noise triggers them,
tune `[vad] min_level_dbfs` and the margins from that number.

## How it behaves

States: idle -> listening -> thinking -> speaking -> follow-up -> idle.

- An utterance (cut out by the voice activity detector) is transcribed. It counts as
  addressed to Lumi when it contains the name (`[conversation] names`, also near
  misses), or when it ends inside a listening window: 8 s after Lumi stops speaking, or
  8 s after a double tap on the face (`EV FACE DOUBLE`).
- Faces: thinking `face G -60 -60` before the brain is called; one `face E <emotion>`
  per sentence just before its audio; listening `face E neutral` + `face G 0 0` while a
  window is open. Speech in the room while idle does not change the face.
- Half-duplex: mic audio is thrown away from the first reply byte until 300 ms after
  `EV SPK END`.
- Barge-in by touch: `DOUBLE` or `LONG` while Lumi thinks or speaks stops the reply (the
  PC stops writing, then `spk stop`, then waits up to 1.5 s for the robot's `EV SPK END`).
  `DOUBLE` then opens a listening window.
- Reactions without the model (`lumi_app/reactions.py`): `MAD`, `WAKE`, `TICKLE`,
  `LONELY` say a short line. Turn them off with `reactions = false`.
- The model answers with a tag per sentence, `[happy] Nice to see you.` Unknown or
  missing tags become `neutral`; tags are never spoken. The reply is streamed and cut
  into sentences, so the first sentence plays while the rest is still being written.

## Backends (chosen in the config)

| Part | Backends | Notes |
|---|---|---|
| Voice activity | `energy` | Adaptive noise floor, no model. Whisper's bundled Silero VAD (`vad_filter`) cleans up inside each utterance. |
| Speech to text | `faster-whisper`, `fake` | CPU int8, model configurable, languages limited to en/de, audio normalised first. |
| Brain | `anthropic`, `ollama`, `echo` | Anthropic: `claude-opus-5-5`, streamed, `effort = "low"`, server-side refusal fallback on, key from `ANTHROPIC_API_KEY`. Ollama: local `/api/chat`. |
| Text to speech | `piper`, `fake` | One voice per language, resampled to 16 kHz. |

The hooks for more: `VoiceActivityDetector` (`vad.py`), `Trigger` (`trigger.py`: the
place for a real wake word later), `SpeechToText`, `Brain`, `TextToSpeech`.

## Latency log

One row per answered turn in `logs/turns.csv` (git-ignored): the backends used, then
milliseconds from the end of speech to VAD end, transcript, first model token, first
audio sent and `EV SPK END`. All times come from a monotonic clock. Ignored utterances
are not logged.

## Files

| File | Purpose |
|---|---|
| `lumi_app/link.py` | Asyncio client: reconnects, command/reply matching, events, mic frames, paced playback, `stop_speaking` |
| `lumi_app/conversation.py` | The state machine and turn pipeline (brain -> sentences -> TTS -> speaker) |
| `lumi_app/vad.py`, `trigger.py` | Utterance detection; "is this for Lumi?" |
| `lumi_app/stt.py`, `brain.py`, `tts.py` | Backends behind small interfaces |
| `lumi_app/emotion.py` | Emotion-tag parser and streaming sentence splitter |
| `lumi_app/session.py` | Text-only session (profile, language, history) |
| `lumi_app/reactions.py`, `latency.py`, `config.py`, `audio.py` | Reaction table, CSV log, config loading, PCM helpers |
| `fake_head.py` | Stand-in robot for tests and offline work |
| `link_check.py` | Protocol check against the robot or the fake |
| `system_check.py` | Whole-robot check over Wi-Fi (XIAO, UART link, face board, update readiness; `--looks --tone --servo` for the steps a person watches) |
| `hw_check.py` | Servo and speaker health check (servo read-back and limits, tones heard by the XIAO's own microphone, both under load) |
| `face_ota.py` | Update the face board over Wi-Fi through the XIAO (`--check` asks whether it is ready) |

## Tests

```bash
uv run pytest          # about 25 s, light dependencies only
```

Covered (all against `fake_head.py` with the fake backends): the link client (hello,
commands, events between replies, late replies, playback and `EV SPK END`, stale END,
`spk stop`, reconnect, mic pacing, line rules); a full turn (thinking gaze before the
brain, one face per sentence, audio in order, CSV row); not addressed without the name;
half-duplex gating; the follow-up window (shortened to 1 s in the test, default 8 s);
double tap; barge-in; reactions on and off; the emotion parser; `link_check.py` against
the fake; rule R2 (non-text refused, only `str` reaches a backend, and the Anthropic
request body captured by a local fake API server holds text only).

Not covered by tests: the real robot and its Wi-Fi timing, real speech through the
energy VAD, faster-whisper and Piper (smoke-tested by hand once), real Anthropic and
Ollama calls, the mic level of the real PDM microphone, German voice output.
