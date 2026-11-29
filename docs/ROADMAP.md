# Roadmap, requirements and tests

Lumi is built in phases, and every phase ends in tests, not opinions. *If it is not a test, it is not
done.*

## Phases

| Phase | Goal | Done when |
|---|---|---|
| **0 — Prototype** *(now)* | The interior works on the bench, then inside the printed body | Bench tests T1–T8 pass |
| **1 — Kit v1** | USB-C only, plug-in wiring, no glue, PC app in English and German, a build guide, print files | Someone who did not design Lumi builds one from the guide |
| 2 — Reach | A custom all-in-one board; an optional hosted brain that still only ever sees text | — |
| 3 — Range | A kid-safe profile; other figures (cat, bear …) as parts packs on the same core | Kid-safety test set passes |

## Requirements

Each requirement is written so it can be tested. Numbers are first values to tune.

| ID | Requirement | Test | Status |
|---|---|---|---|
| R1 | Runs from one USB-C 5 V 3 A supply with everything active, no reset in 30 min | `pc/power_soak.py`: camera stream + speech + head motion for 30 min | tool ready, not run |
| R2 | The PC app sends **only text** to the language model | automated: non-text refused; a captured API request body holds text only | ✅ covered by tests |
| R3 | Answers a spoken question within 3 s, end of speech → first spoken word (EN and DE) | 20 questions per language, latency log per turn | measuring |
| R4 | Detects its wake word at 1 m in a quiet room, ≥ 19 of 20 times | 20 attempts per language | open |
| R5 | A first-time builder finishes the kit in ≤ 60 min with one screwdriver | three people who have not seen the design | phase 1 |
| R6 | Premium kit assembles with plug connectors only, zero solder joints | count joints in the build guide | phase 1 |
| R7 | The kid profile refuses every item of the forbidden-question set | run the full set before every release | phase 3 |
| R8 | Touchable surfaces stay below 45 °C after 30 min of video streaming at 25 °C | thermometer on chest and back | open |

## Bench tests (phase 0)

| # | Test | Pass criterion | Status |
|---|---|---|---|
| T1 | Camera stream to PC | ≥ 10 fps at VGA for 10 min, no resets | ✅ 23.6 fps over 600 s (OV3660) |
| T2 | Face detection on that stream | ≥ 90 % of frames with a face at 50 cm | ✅ 99.9 % (YuNet on the PC) |
| T3 | Microphone over Wi-Fi | speech intelligible, VAD triggers reliably | ✅ transcribed word-for-word by Whisper `base`; wake word not tried |
| T4 | Speaker | clear speech at normal volume, no brown-outs | 🟡 tones play steadily; speech quality not judged yet |
| T5 | Thermals in the closed body | below datasheet limits while streaming | ⬜ open (XIAO measured 62–70 °C on the bench) |
| T6 | Face animation | smooth on the 480 × 480 display | ✅ 19.5–20.3 fps |
| T7 | Board link | commands and events, no drops at ≥ 115200 baud | ✅ 1000/1000 lines at 115200, 460800, 921600 |
| T8 | Pan servo | smooth face tracking, holds position | 🟡 signal verified, servo moves; tracking not built |

## Software work packages

| | Package | State |
|---|---|---|
| ✅ | **Lumi link v1** on the XIAO: control, mic and speaker streams, mouth sync, servo, HTTP | built and running |
| ✅ | **PC app v0**: conversation loop, swappable STT / LLM / TTS, latency log, fake robot | 81 tests pass |
| ✅ | **Updates over Wi-Fi** for both boards (face board relayed over UART) | XIAO 6 s, face board 30 s |
| ✅ | **Whole-robot check** over Wi-Fi (`system_check.py`) | run on the robot |
| 🟡 | Voice states on the face: listening ring, thinking hand, speaking motion | built; final look being judged on the real screen |
| ⬜ | Head follows a face: PC face detection drives gaze, then the servo | next |
| ⬜ | Pick the speech, model and voice backends on measured numbers; wake word | evaluation with the latency log |
| ⬜ | Wi-Fi setup without recompiling | for the kit |

## Hardware milestones

- [x] Hardware chosen, boards on the bench
- [x] CAD v6 (core + skin, screws, no supports) modelled, fit-checked, print rules pass
- [x] Printed wiring board for the tray designed and checked
- [ ] Print the screw coupon, then the core; wire and test the core on its tray
- [ ] Print the skin, assemble, run R1 (soak) and R8 (heat) in the closed body
- [ ] First release with print files
