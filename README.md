<div align="center">

<img src="docs/images/lumi_hero.png" alt="Lumi, a bunny-shaped desk robot with a round screen face" width="360">

# Lumi

**A little desk companion that listens, talks back and pulls faces at you —
while every bit of its thinking stays on your own computer.**

![Status: in development](https://img.shields.io/badge/status-in%20development-orange)
![Phase 0: prototype](https://img.shields.io/badge/phase-0%20%C2%B7%20prototype-blue)
![ESP32-S3 ×2](https://img.shields.io/badge/hardware-ESP32--S3%20%C3%972-red)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB)
![Vibe-coded, engineered](https://img.shields.io/badge/vibe--coded-and%20engineered-8A2BE2)

[What it is](#what-lumi-is) · [Features](#features) · [How it works](#how-it-works) · [Status](#status) · [Try it](#try-it-without-hardware) · [Build it](#build-your-own) · [Roadmap](docs/ROADMAP.md)

</div>

> [!WARNING]
> **Lumi is under active development.** The electronics run on the bench and the software is real
> and tested, but the printed body has not been assembled yet, there are no print files to download,
> and things change weekly. Star or watch the repo to follow along — the first release lands with
> the first validated print.

---

## What Lumi is

Lumi is a 3D-printed desk robot shaped like a seated bunny. Its head is a round touch screen that
shows its face; behind the chest sit a camera, a microphone and a speaker, and a small servo turns
its head towards you.

Talk to Lumi and it answers out loud in English or German, with a face to match every sentence. Pet
its screen and it melts. Tap it seven times and it gets properly annoyed. Shake it and it gets dizzy.
Leave it alone too long and it gets sad, then falls asleep snoring.

The brain is your own computer: speech recognition and the voice run locally, and the language
model is your choice — a local one through Ollama, or a hosted one with your own API key. **Audio and
camera frames never leave your network. Only text does.**

## Features

<table>
<tr>
<td width="50%" valign="top">

### 🎭 A face with feelings
Twelve hand-tuned expressions on a 480 × 480 round display, animated on springs at 20 fps: breathing,
blinking, a glint that follows its gaze, a snoring mouth, rolling tears, spiral dizzy eyes.

</td>
<td width="50%" valign="top">

### 🗣️ Real conversation
Wake it by name, then just talk. Streaming replies mean the first sentence plays while the rest is
still being written. Interrupt with a double tap. English and German.

</td>
</tr>
<tr>
<td valign="top">

### 🔒 Private by architecture
Speech-to-text and text-to-speech run on your PC. A rule enforced in code and in the tests: only
`str` ever reaches the language model.

</td>
<td valign="top">

### 👆 Touch and motion
Tap, double-tap, hold, stroke, swipe, scratch-to-tickle. The IMU knows when it is shaken or spun.
Every gesture has its own reaction.

</td>
</tr>
<tr>
<td valign="top">

### 🔌 One cable
A single USB-C socket powers everything. After the first flash, both boards update **over Wi-Fi** —
even the face board, which has no Wi-Fi of its own.

</td>
<td valign="top">

### 🖨️ Made to be printed
Designed to print on a hobby printer with **no supports and no brim**. Screws, not glue. Every part passes
an automated printability check before it is exported.

</td>
</tr>
</table>

<div align="center">
<img src="docs/images/faces.png" alt="Lumi's twelve faces: neutral, happy, love, surprised, sad, angry, sleepy, dizzy, wink, cool, laugh, thinking" width="100%">
</div>

## How it works

```mermaid
flowchart LR
    subgraph Lumi["Lumi"]
        direction TB
        XIAO["<b>XIAO ESP32-S3 Sense</b><br/>camera · mic · speaker · servo"]
        FACE["<b>Face board</b><br/>round display · touch · IMU"]
        XIAO <-->|UART| FACE
    end
    subgraph PC["Your computer — Lumi app"]
        direction TB
        STT["Speech-to-text<br/>faster-whisper"]
        BRAIN["Conversation loop<br/>emotion per sentence"]
        TTS["Voice<br/>Piper"]
        STT --> BRAIN --> TTS
    end
    LLM["Language model<br/>Ollama (local) or<br/>hosted, your key"]
    XIAO -- "mic audio" --> STT
    TTS -- "speech + faces" --> XIAO
    BRAIN <-. "text only" .-> LLM
```

1. Lumi streams its microphone to the PC over Wi-Fi.
2. The PC finds where speech starts and ends, transcribes it locally, and checks whether Lumi was
   addressed (its name, or a follow-up within a few seconds).
3. The transcript — text only — goes to the language model, which answers with an emotion tag per
   sentence: `[happy] Nice to see you!`
4. Each sentence is spoken locally, streamed back to Lumi, and played with its face. The robot itself
   moves the mouth to the loudness of the sound, so lips stay in sync even over Wi-Fi.

## Under the hood

<img src="docs/images/lumi_v6_exploded.png" alt="Exploded view of Lumi's printed parts" width="320" align="right">

| | |
|---|---|
| **Main board** | Seeed XIAO ESP32-S3 Sense — camera, PDM mic, Wi-Fi |
| **Face** | Waveshare ESP32-S3-Touch-LCD-2.1B — 2.1″ round IPS, touch, IMU |
| **Audio** | MAX98357A I2S amp + 40 mm 3 W speaker in the head |
| **Motion** | SG90 pan servo inside a bearing tower |
| **Power** | one USB-C socket, 5 V 3 A |
| **Body** | 26 printed parts, M2 screws, PLA/PETG |
| **Firmware** | C++ / Arduino on PlatformIO |
| **PC app** | Python 3.11, asyncio, uv |
| **CAD** | parametric Python, build123d |

The body is a **core + skin** design: a base tray carries the entire interior and works on its own
on the bench; the shell drops over it at the end. Details: [CAD](docs/CAD.md) ·
[Hardware](docs/HARDWARE.md) · [Face](docs/FACE.md) · [Parts list](docs/BOM.md).

<br clear="right"/>

## Status

| Works today | Built, being tuned | Next |
|---|---|---|
| Camera stream: 23.6 fps VGA, 10 min, no resets | Voice states on the face: listening ring, thinking hand, talking motion | Print and assemble the v6 body |
| Face detection on the PC: 99.9 % of frames | End-to-end voice turns on the robot | Head follows your face |
| Microphone over Wi-Fi, transcribed word-for-word | Speaker volume and sound in the head | Wake word, latency tuning (target < 3 s) |
| 12 faces, touch and shake reactions at 20 fps | Pan servo motion | 30-minute power soak on one socket |
| UART link: 1000/1000 lines up to 921 600 baud | | Build guide and first release |
| Wi-Fi updates: XIAO in 6 s, face board in 30 s | | |
| PC app: 81 automated tests passing | | |

The full plan with requirements and test criteria: **[ROADMAP.md](docs/ROADMAP.md)**.

## Vibe-coded, engineered

Lumi is built by one person pair-programming with an AI (Claude Code) — the firmware, the PC app,
the CAD, the face renderer and these docs. "Vibe-coded" is the honest word for the speed.
**It is not the word for the method.** The AI writes fast; the process keeps it honest:

- **Requirements you can test.** Product requirements (R1–R8) and bench tests (T1–T8) each have a
  measurable pass criterion; features are specified as *Given / When / Then*.
- **Machines check the machine.** Every printed part passes an automated design-for-manufacturing
  check (first layer, islands, overhangs, bridges, wall and pin thickness) before export, and a fit
  check proves no two parts collide — with the shell lowered over the core at nine heights.
- **Tests before hardware.** The PC app runs against a simulated robot (`fake_head.py`): 81 tests
  cover the link protocol, the turn pipeline, barge-in, half-duplex audio gating and the
  text-only rule.
- **Render on the host.** The face firmware's real C++ renderer compiles on the PC, so every
  expression is checked before it is flashed.
- **Measured, not guessed.** Frame rates, latencies, transfer times and temperatures in these docs
  were measured on the hardware; guesses are labelled as first values.
- **Decisions on record.** Every design choice is logged with the options considered and why the
  others lost — six CAD generations and twenty decision records so far. That engineering journal is
  kept private; the results are here.

## Try it without hardware

The PC app ships with a stand-in robot, so you can run a full conversation loop on any machine.
You need [uv](https://docs.astral.sh/uv/).

```bash
cd pc/lumi_app
uv sync
uv run pytest                                              # 81 tests, about 25 s

# terminal 1: a fake robot on localhost (type FACE DOUBLE, FACE MAD … to inject touch events)
uv run python fake_head.py --mic-wav your_speech.wav

# terminal 2: the brain, with stand-in backends (no models, no network)
uv run python -m lumi_app --host 127.0.0.1 --fake-backends
```

Real speech recognition, voices and language models: see [`pc/lumi_app/README.md`](pc/lumi_app/README.md).

## Build your own

> Not recommended yet — the body has not been printed and validated. If you want to experiment anyway:

1. **Parts:** [docs/BOM.md](docs/BOM.md).
2. **Secrets:** copy `firmware/config/.env.example` to `firmware/config/.env` and fill in your Wi-Fi
   details and an update password. Nothing secret ever goes into a source file.
3. **Vendor drivers:** download Waveshare's demo package and run
   `python3 firmware/tools/fetch_waveshare_drivers.py <zip>` (why: [vendor README](firmware/face_board/src/vendor/README.md)).
4. **Flash** each board once over USB with [PlatformIO](https://platformio.org/):
   `pio run -t upload` in `firmware/xiao_head` and `firmware/face_board`. Afterwards updates go over Wi-Fi.
5. **Wire** it as in [docs/HARDWARE.md](docs/HARDWARE.md) and run `python3 pc/lumi_app/system_check.py`.
6. **Talk:** `uv run --all-extras python -m lumi_app` in `pc/lumi_app`.

## Repository

```
cad/            parametric CAD: current model head_v6.py, fit and print-rule checks, wiring board
docs/           hardware, face, CAD, parts list, roadmap
firmware/
  xiao_head/    main board: camera, mic, speaker, servo, Wi-Fi link, OTA for both boards
  face_board/   the face: renderer, touch, IMU, UART protocol, OTA over UART
  common/       shared OTA frame protocol (with host tests)
  config/       build-time configuration; secrets live in .env (git-ignored)
  tools/        vendor-driver fetcher
pc/
  lumi_app/     the brain: conversation loop, STT / LLM / TTS backends, fake robot, tests
  host_face/    compiles the face renderer on the PC
  *.py          face design and sprite baking, camera and mic bench tools, power soak
```

## Contributing

Lumi is a one-person project in an early phase, so the design moves fast. Issues with questions,
ideas and findings are very welcome; please open an issue before a large pull request.
See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

Not chosen yet. Until a `LICENSE` file is added, all rights are reserved. Third-party components keep
their own licences, and vendor files that may not be redistributed are fetched by scripts instead of
being committed.

## Acknowledgements

[Seeed Studio](https://www.seeedstudio.com/) (XIAO ESP32-S3 Sense) ·
[Waveshare](https://www.waveshare.com/) (ESP32-S3-Touch-LCD-2.1) ·
[Adafruit](https://www.adafruit.com/) (amp, speaker and USB-C breakouts and their CAD) ·
[faster-whisper](https://github.com/SYSTRAN/faster-whisper) ·
[Piper](https://github.com/rhasspy/piper) ·
[OpenCV YuNet](https://github.com/opencv/opencv_zoo) ·
[build123d](https://github.com/gumyr/build123d) ·
[PlatformIO](https://platformio.org/) ·
[Claude Code](https://claude.com/claude-code)

<div align="center"><sub>Made with patience, PETG and a lot of measuring by <a href="https://github.com/mahmoud-nasif">Mahmoud Nasif</a>.</sub></div>
