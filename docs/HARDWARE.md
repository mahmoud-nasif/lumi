# Hardware

Architecture, pin map, power and wiring of the Lumi prototype. The printed body is in
[CAD.md](CAD.md), the parts list in [BOM.md](BOM.md), the face board in [FACE.md](FACE.md).

> **Prototype status.** Everything below is the bench prototype. Values marked *first value* are
> starting points that still need confirming on real hardware.

## 1. Architecture

Two ESP32-S3 boards share the work. Neither runs speech recognition or a language model: that happens
on the owner's PC, and only text ever leaves it.

```mermaid
flowchart LR
    subgraph Robot["Lumi (one USB-C socket)"]
        XIAO["XIAO ESP32-S3 Sense<br/>camera · mic · speaker amp · servo · Wi-Fi"]
        FACE["Waveshare 2.1B face board<br/>480×480 round display · touch · IMU"]
        XIAO <-- "UART 115200–921600 baud<br/>commands ⇄ events" --> FACE
    end
    PC["Lumi app on your PC<br/>speech-to-text · voice · vision · memory"]
    LLM["Language model<br/>local (Ollama) or hosted (your key)"]
    XIAO <-- "Wi-Fi: Lumi link v1" --> PC
    PC <-- "text only" --> LLM
```

| Board | Owns |
|---|---|
| **Seeed XIAO ESP32-S3 Sense** (main) | Wi-Fi link to the PC, camera (OV3660 stock, OV5640 optional), PDM microphone, I2S speaker amp, pan servo, its own and the face board's firmware updates |
| **Waveshare ESP32-S3-Touch-LCD-2.1B** (face) | the animated face, capacitive touch, IMU (shake, spin), idle timers |

Audio and video never cross the UART: only short text commands one way (`E happy`, `G 30 -10`,
`MOUTH 60`) and events back (`TAP`, `SHAKE`, `LONELY`).

## 2. XIAO ESP32-S3 Sense pin map

| Pin | GPIO | Use |
|---|---|---|
| D0 | 1 | I2S BCLK → MAX98357A |
| D1 | 2 | I2S LRC → MAX98357A |
| D2 | 3 | I2S DIN → MAX98357A |
| D3 | 4 | free |
| D4 | 5 | servo signal (PWM, SG90) |
| D5 | 6 | free (reserved for a future half-duplex servo bus) |
| D6 | 43 | UART TX → face board RXD |
| D7 | 44 | UART RX ← face board TXD |
| D8–D10 | 7–9 | free (shared with the SD slot) |

On the Sense expansion board the camera and the PDM microphone (CLK GPIO42, DATA GPIO41) use internal
pins. The microphone's sound port faces the same way as the lens, about 9.3 mm from the lens centre;
the CAD puts a Ø2.4 mm hole in the chest over it.

![Microphone and lens positions on the XIAO Sense](images/xiao_sense_mic_lens.png)

### MAX98357A amplifier (Adafruit 3006)

| Amp pin | Connects to | Note |
|---|---|---|
| VIN | 5 V rail | |
| GND | GND | |
| BCLK / LRC / DIN | D0 / D1 / D2 | |
| SD | 3V3 | **must not float**: left open, the amp cuts in and out. Tied high = left channel (the firmware plays both channels the same) |
| GAIN | open | 9 dB |
| + / − | speaker | Adafruit 3968, 40 mm, 4 Ω, 3 W, in the head's rear cap |

## 3. Face board (Waveshare ESP32-S3-Touch-LCD-2.1B)

ESP32-S3R8, 480×480 round IPS with curved glass (ST7701 over RGB), CST820 touch, QMI8658 IMU, TCA9554
IO expander, 16 MB flash, 8 MB PSRAM.

- **Link to the XIAO:** the board's labelled 4-pin UART header (GND, TXD, RXD) — XIAO D6 → RXD,
  D7 → TXD, common ground. Verified: 1000 of 1000 lines at 115200, 460800 and 921600 baud.
- **Power:** through its native USB-C port (labelled "USB") for now. Whether the VBus pin of the
  12-pin header accepts 5 V is not yet confirmed — test it before feeding it (see §5).
- The port labelled "UART" is a separate USB bridge and disables the 4-pin UART header while connected.
- First flash over USB; after that the face board is updated **over Wi-Fi through the XIAO** (§7).

## 4. Power

**Target:** one USB-C socket (Adafruit 4090) feeding one 5 V rail. A 5 V 3 A charger is the only
power supply.

```
 USB-C charger 5 V 3 A
        │
 [USB-C socket, Adafruit 4090]  VBUS ──┬── 1N5819 ─► XIAO 5V pin
                                      ├── 1N5819 ─► face board VBus   (only once confirmed as an input)
                                      ├──────────► amp VIN
                                      └──────────► servo red   ══ 1000 µF across red/brown at the servo
                                GND ──┴── all grounds
```

The Schottky diodes stop a PC cable plugged into a board from back-feeding the rail.

**Peak budget (5 V):** XIAO streaming 0.5 A + face board with backlight 0.5 A + amp loud 0.8 A +
margin 0.4 A ≈ **2.2 A**, before the servo. Requirement R1 (30 min with everything running, no
reset) checks the margin: `python3 pc/power_soak.py`.

| Stage | Power | Use |
|---|---|---|
| 0 — today | one USB cable per board from the PC | face, camera, link, quiet tones |
| 1 — bench, one socket | 5 V source on a shared rail (lever connectors or the printed wiring board) | every test including the 30 min soak |
| 2 — in the body | the USB-C breakout on the base tray, same circuit | the finished robot; updates over Wi-Fi only |

![Power wiring](images/power_wiring_v4.png)

## 5. Wiring

![Bench wiring](images/bench_wiring_2026-11-15.png)

### Printed wiring board (v3, for the base tray)

`cad/wiring_board_v3.py` is a small closed case in the breadboard pattern (base 21 × 30 × 7 mm plus
lid) that lies on the tray between two cable-tie saddles. Male header pins stand up through the lid,
jumpers plug on with female Dupont ends, and each node is joined underneath by one bare wire.

| Row | Pins |
|---|---|
| Power, left to right | OUT-FACE · +5V · +5V · OUT-XIAO · (empty) · GND · GND |
| Signals | D0, D1, D2 → amp · D4 → servo · D6, D7 ↔ face board |

Each board takes its 5 V as *+5V pin → 1N5819 plug → OUT column → wire to the board*. Each signal
column sits in its own slot, walled off by a 1.2 mm rib, so neighbouring signals cannot short.

![Wiring board v3](images/wiring_board_v3_wiring.png)

**Before feeding the face board from the rail:** with the board unpowered, check continuity between
the 12-pin header's VBus pin and the 5 V contact of a USB cable plugged into its "USB" port. A beep
means VBus is the board's USB 5 V line and can be fed through a 1N5819; no beep means power it
through its USB-C port instead.

## 6. Lumi link v1 (XIAO ↔ PC over Wi-Fi)

The source of truth is `firmware/xiao_head/src/link.h`; the PC side is [`pc/lumi_app`](../pc/lumi_app).

| Port | What |
|---|---|
| 80 | HTTP: `/status`, `/capture`, `/control`, `/face?c=<cmd>`, `/tone`, `/servo?deg=30..150`, `/face_ota`, `/xiao_ota` |
| 81 | HTTP `/stream` — MJPEG camera stream |
| 8100 | control: text commands, one reply line each; events `EV HELLO`, `EV FACE <event>`, `EV SPK START/END` |
| 8101 | microphone: raw s16le mono 16 kHz, from connect on |
| 8102 | speaker: the PC writes raw s16le mono 16 kHz; 1 s buffer in PSRAM, TCP paces the sender |

- **Mouth sync:** while sound plays, the XIAO sends `MOUTH n` (loudness over 60 ms windows) to the face
  board, so the PC never has to time the mouth.
- **Barge-in:** `spk stop` silences the speaker at once and drains what is still in flight.
- **Volume:** `vol 0..100`, capped at 60 % of full scale for the small speaker on 5 V.

## 7. Firmware updates over Wi-Fi

Both boards are flashed over USB once. After that:

- **XIAO:** `python3 pc/lumi_app/face_ota.py --target xiao` posts the image to `/xiao_ota` with a
  token; the XIAO writes its other app slot, checks the MD5 and restarts (1.25 MB in about 6 s).
- **Face board** (it has no Wi-Fi in this design): `python3 pc/lumi_app/face_ota.py` posts the image to
  the XIAO, which relays it over the UART at 921600 baud in 4 KB frames, each with a CRC-32 and up to
  four retries. The face board writes its spare slot, checks the MD5 and restarts — 1.55 MB in about
  30 s. The panel is switched off during the transfer (flash writes stall its PSRAM scan-out). Frame
  protocol: `firmware/common/lumi_ota/lumi_ota_proto.h`, with host tests next to it.

Secrets — Wi-Fi credentials, the update password, the robot's address and serial numbers — live in
`firmware/config/.env` only (template: `.env.example`). `firmware/config/pio_env.py` injects them at
build time; no source file contains them. The update password guards against the local network only:
it is stored in the firmware image.

## 8. Known open points

- Face board VBus as a 5 V input: unconfirmed (test above).
- About 8 % of the 4 KB OTA frames are retried at 921600 baud (UART FIFO overruns); costs about 5 s per update.
- An image that passes the MD5 but does not boot is not rolled back yet: keep a USB port reachable.
- The XIAO's USB data link drops off the PC now and then; Wi-Fi keeps working.
