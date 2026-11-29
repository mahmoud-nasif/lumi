# CAD — the printed body

Lumi's body is parametric Python CAD ([build123d](https://github.com/gumyr/build123d)), run through
cadgen. The current model is **v6**, `cad/head_v6.py`.

![Lumi v6, exploded](images/lumi_v6_exploded.png)

> **Status:** v6 is modelled, fit-checked and passes the automated print rules on every part.
> **It has not been printed yet.** Print files will be published as release assets once a first
> print has been assembled and checked.

## 1. Concept: core + skin

- A **base tray** (the floor and bottom 12 mm of the body) carries the entire interior: servo frame,
  bearing tower, head adapter, camera pod, amplifier and wiring.
- The **core stands and works on its own**: wire it, flash it, test it on the bench.
- The **body shell** is a bell that drops straight down over the finished core and is screwed from below.
- **Screws, not snaps.** M2 everywhere, self-tapping into printed pilots. No snap arms, no glue on the
  structure.
- **No supports, no brim.** Every part has a flat face to print on.
- The servo only turns the head; a **bearing tower** carries its weight, and lifting Lumi by the head
  loads the shell, not the servo.

## 2. Parts and print plates

| Plate | Parts (print orientation) |
|---|---|
| `core_1_grey` | base tray, servo frame, bearing tower, head adapter, camera pod, camera strap, display plate, speaker cup, screw test coupon |
| `skin_1_grey_body` | body shell (rim down) |
| `skin_2_grey_head` | head front (face down), rear cap (grille down) |
| `skin_3_white` | 2 ears, 2 arms, 2 feet, tail |
| `skin_4_pink` | 2 ear inlays, 2 cheeks, collar with bow |
| `skin_5_dark` | lens bezel, 2 chest buttons |

Materials and screws: [BOM.md](BOM.md).

## 3. Assembly order

1. **Tray:** USB-C breakout on its posts (2 × M2 × 6); amp and wiring board tied to the saddles.
2. **Frame:** servo into the cutout (its own screws), frame onto the tray (4 × M2 × 10 from below),
   bearing tower over the servo (4 × M2 × 10). Horn on the servo, head adapter on the horn.
3. **Camera pod:** XIAO stack into the pod from behind, camera can into the square socket, strap over
   the heat sink (2 × M2 × 8); pod onto the tray's two spigots (2 × M2 × 8).
   *The core is now complete — wire it and test it.*
4. Arms and tail onto the shell from inside (M2 × 8 each); buttons and lens bezel press in.
5. **Shell** straight down over the core, 4 × M2 × 12 from below. Feet onto the tray.
6. Collar over the neck rim.
7. **Head:** head front onto the adapter (3 × M2 × 8), display with its plate, speaker in its cup with a
   foam ring, cables down through the pan joint.
8. Ears into the cap, cap on (M2 × 8 each side), cheeks pressed over the screw heads.

### How the camera stays aligned

The camera module is not fixed to the XIAO stack, so the pod positions it: an 8.88 mm square socket
holds the 8.62 mm camera can (± 0.13 mm), and socket, lens and the shell's window are built on one
axis. The pod sits on two Ø6 spigots (± 0.1 mm), the shell on the tray's ring (± 0.2 mm): worst case,
the lens is about 0.5 mm off the centre of its Ø8 window.

## 4. Print rules

Every exported part is checked automatically by `cad/dfm_check_v6.py` (0.2 mm layers, 0.42 mm lines).

| # | Rule | Limit |
|---|---|---|
| R1 | Flat first layer | ≥ 60 mm² (≥ 150 mm² for parts taller than 15 mm), mean width ≥ 1.6 mm |
| R2 | Nothing starts in mid-air | 0 islands |
| R3 | Every layer carried by the one below | overhang ≤ 45–56°, bridges ≤ 10 mm and held on both sides |
| R4 | No thin walls | ≥ 1.2 mm (three lines) |
| R5 | No thin pins | ≥ Ø3 mm |

**Result:** 22 of 22 v6 parts pass. The fit check (`cad/check_v6.py`) finds no overlaps between
printed parts and electronics, and lowers the shell over the core at nine heights without contact.
Smallest gaps: camera pod to shell 0.54 mm, camera can to shell 0.84 mm.

## 5. Commands

```bash
cadgen run cad/head_v6.py                 # build every part, print volumes, viewer links (ONLY=a,b for some)
cadgen run cad/check_v6.py                # fit check
cadgen run cad/exports_v6.py              # 3MF plates and a GLB preview into exports/v6/
cd cad && python3 make_project_v6.py      # per-part STLs and the two Bambu Studio projects
uv run --no-project cad/dfm_check_v6.py   # print rules R1–R5 on exports/v6/STL
```

The full assembly is heavy for the OCCT kernel: run the engine under a memory cap, e.g.
`systemd-run --user --scope -p MemoryMax=6000M -p MemorySwapMax=0 cadgen ...`. The electronics come
from vendor 3D models that are not redistributed: see [`cad/vendor/README.md`](../cad/vendor/README.md).

## 6. Files

| File | Role |
|---|---|
| `head_v6.py` | **current model** (core + skin) |
| `check_v6.py`, `dfm_check_v6.py` | fit check, print-rule check |
| `exports_v6.py`, `make_project_v6.py`, `stl_parts_v6.py`, `show_v6.py` | exports, Bambu projects, single parts, viewer |
| `head_v2.py` … `head_v5.py` | earlier generations; v6 imports their outline, head geometry and electronics placement, so they stay |
| `wiring_board_v3.py` (+ `check_wiring_*`, `wiring_plugged_v3.py`) | the printed wiring board for the tray |
| `bambu_a1_pla_settings.json` | slicer settings used for the plates |

Units are mm, Z up, +X forward; the face is tilted up 10°; the pan axis is Z.

## 7. Open points

1. Nothing printed yet: pilot diameter, press fits and the 0.2 mm pocket clearances are first values.
2. The SG90 horn pocket follows the vendor model's double-arm horn — check yours.
3. The amp and wiring board have no dedicated mounts on purpose; they are tied to saddles.
4. Speaker: 2.4 mm gap to the grille for a 3 mm foam ring; not heard in the shell yet.
