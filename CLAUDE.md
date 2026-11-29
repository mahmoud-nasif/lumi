# Lumi — briefing for AI coding agents

Lumi is a desk robot: a 3D-printed seated bunny with a round touch-screen face, camera, microphone,
speaker and a pan servo. Two ESP32-S3 boards in the robot, the "brain" on the owner's PC.
Start with `README.md`, then the doc for the area you touch:

| Area | Doc | Code |
|---|---|---|
| Wiring, pins, power, Wi-Fi link, OTA | `docs/HARDWARE.md` | `firmware/xiao_head/` |
| The face: looks, triggers, protocol, sprites | `docs/FACE.md` | `firmware/face_board/`, `pc/face_*.py`, `pc/make_face_assets.py` |
| Printed body | `docs/CAD.md` | `cad/head_v6.py` |
| Parts | `docs/BOM.md` | |
| Phases, requirements, tests | `docs/ROADMAP.md` | |
| PC app | `pc/lumi_app/README.md` | `pc/lumi_app/` |

## Rules

- **Secrets:** only in `firmware/config/.env` (read by `firmware/config/pio_env.py` for builds and
  `firmware/config/lumi_env.py` for the PC tools). Never write a secret, IP address or serial number
  into a source file or a doc.
- **R2:** only text may reach a language model. The `Brain` interface refuses non-`str` input; keep it so.
- **Acceptance criteria** as Given / When / Then; add a test where one is possible.
- **Docs move with the code:** update the doc of the area in the same change.
- **Measured vs guessed:** state which numbers were measured; label the rest as first values.
- **Vendor files are not committed:** Waveshare drivers come from `firmware/tools/fetch_waveshare_drivers.py`;
  vendor 3D models (`cad/vendor/*.xbf`) are local only.
- Flash boards by USB serial number (`XIAO_SERIAL`, `FACE_SERIAL` in `.env`), never by `ttyACM` index.
  `python3 firmware/flash.py xiao|face` does this; after the first flash use the Wi-Fi updates
  (`pc/lumi_app/face_ota.py`).

## CAD

- Current model **v6** (`cad/head_v6.py`, core + skin). It imports `head_v4.py` and `head_v5.py` (which
  import `head_v2.py`, `head_v3.py`); do not edit those for v6 work.
- Units mm, Z up, +X forward, face tilted up 10°, pan axis Z.
- Every new or changed printed part must pass `uv run --no-project cad/dfm_check_v6.py` (R1–R5: flat first
  layer, no islands, overhang ≤ 45°, bridges ≤ 10 mm, walls ≥ 1.2 mm, pins ≥ Ø3) and `cad/check_v6.py`.
- **Memory hazards (the OCCT kernel can freeze the machine):**
  1. Never call `.located()` or walk `world_parts()` on `head_v2().shape` (≈ 10 s and 1.2 GB per child).
     Use the world-space helpers: `h.head_front().shape`, `h.env_list()`, `h.clamps_world()`.
  2. Start the cadgen engine under a cap: `systemd-run --user --scope -p MemoryMax=6000M -p MemorySwapMax=0
     -E CADGEN_ENGINE_MEMORY_MB=5000 cadgen ...` (stay at 4500M with less than ≈ 6 GB free). Run long checks in
     the background. Never snapshot the whole v4 assembly.
  3. A sphere with its pole on Z gives wrong booleans in this kernel: use `ball(r)` from `head_v2.py`, box
     first (`box & ball`), and check a new part's volume against an analytic estimate.

## Hardware facts worth knowing

- XIAO ESP32-S3 Sense: I2S amp on D0–D2, servo on D4, UART to the face board on D6 (TX) / D7 (RX).
  The amp's SD pin must be tied to 3V3.
- Face board (Waveshare 2.1B): UART protocol at the top of `firmware/face_board/src/main.cpp`; reachable
  from the PC as `http://<robot>/face?c=<command>`.
- Print: Bambu A1 class, PLA/PETG, PETG near the XIAO (it runs 62–70 °C). M2 screws into Ø1.7 pilots.
