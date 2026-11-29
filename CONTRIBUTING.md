# Contributing to Lumi

Thanks for your interest! Lumi is an early, one-person project, so the design still changes quickly.

- **Questions, ideas, findings:** open an issue. Measurements from your own hardware are gold.
- **Pull requests:** please open an issue first for anything larger than a small fix, so we can agree
  on the approach before you spend time on it.

## Ground rules

1. **Secrets never go into source.** Wi-Fi details, update passwords, API keys and serial numbers live
   in `firmware/config/.env` (git-ignored; template `.env.example`) or in environment variables.
2. **Only text goes to a language model** (requirement R2). Anything that sends audio or images to a
   model will not be merged; the tests enforce this.
3. **Specify behaviour as Given / When / Then** and add a test where one is possible.
4. **Measure, then write it down.** Numbers in the docs are measured on hardware; unconfirmed values are
   labelled as first values.
5. **Docs move with the code.** A change to wiring, pins or power updates `docs/HARDWARE.md`; to the face,
   `docs/FACE.md`; to printed parts, `docs/CAD.md`; to parts, `docs/BOM.md`.
6. **Printed parts pass the print rules.** Run `cad/dfm_check_v6.py`; every part must report PASS on R1–R5.
7. **No third-party files we may not redistribute.** Vendor drivers and 3D models are fetched by
   scripts, not committed.

## Development setup

| Area | Tooling | Check |
|---|---|---|
| PC app | Python 3.11–3.12, [uv](https://docs.astral.sh/uv/) | `cd pc/lumi_app && uv run pytest` |
| Firmware | [PlatformIO](https://platformio.org/) | `pio run` in each `firmware/*` project |
| OTA protocol | g++ | host tests in `firmware/common/lumi_ota/` |
| CAD | build123d via cadgen | `cad/check_v6.py`, `cad/dfm_check_v6.py` |

The face firmware needs Waveshare's drivers once:
`python3 firmware/tools/fetch_waveshare_drivers.py <ESP32-S3-Touch-LCD-2.1-Demo.zip>`.

## Working with AI assistants

Lumi is developed with Claude Code. [`CLAUDE.md`](CLAUDE.md) is the project briefing an agent reads first
(layout, commands, hazards, conventions). AI-assisted contributions are welcome under the same rules as
any other: you are responsible for what you submit, and it must pass the checks above.
