"""SUPERSEDED by cad/wiring_board_v3.py (2026-11-22); not printed, kept for reference.
Lumi power wiring board v2 (2026-11-22): a small plate with two steel-strip bus bars and M2 screw terminals, made to lie on the v6 tray.
    ~/.local/bin/cadgen +0.8.2 run cad/wiring_board_v2.py            # build, print the checks and the viewer link
    STL=1 ~/.local/bin/cadgen +0.8.2 run cad/wiring_board_v2.py      # also write exports/wiring_board_v2/STL/*.stl
    uv run --no-project cad/dfm_check_v6.py --root exports/wiring_board_v2

Idea taken from the ESP32-C3 breadboard holder (Tower 3D): a printed body with the metal rail in slots. The owner's rails are flat
nickel-plated steel strips 5 x 100 mm with no spring fork, so a pin cannot be pushed in. Each strip is a bus bar instead: cut to
22.5 mm, drilled with five Ø2.2 holes (printed drill jig), and every wire is clamped under an M2 x 4 pan-head screw that cuts its
thread into a Ø1.7 pilot of the plate. The ESP stays in its pod; only POWER passes through the board. The six signals (D0 D1 D2 D4
D6 D7) go straight from the XIAO to the amp, servo and face board, one wire each, so they need no conductor.

Two parts, both print flat with supports off:
  wiring_board   plate 31.4 x 22.4 x 4 mm, 7.5 mm high at the dividers
  drill_jig      5.6 mm recess for the strip underneath, five Ø2.3 guide holes; lay it over a strip and drill through it

Board frame: x along the rails (header end at x = 0), y across (+5 V strip at the low-y edge, GND at the high-y edge), z up, bed at z = 0.
Placement on the tray (world): x_world = 1.2 - y, y_world = x - 15.7 (a rotation of 90 degrees); see BOARD_WORLD_*.
Units mm.
"""
import os
from pathlib import Path

import build123d as bd
from cadgen import model

GREY = "#8c959f"

# ---- plate -----------------------------------------------------------------------------------------------------------------------
L, W, T = 31.4, 22.4, 4.0
CORNER_R = 2.0

# ---- terminals -------------------------------------------------------------------------------------------------------------------
PITCH, N_TERM = 4.5, 5                                # M2 head is Ø3.8: 0.7 mm between heads
STRIP_W, STRIP_L = 5.0, 22.5                          # the owner's strip, cut to length
CH_W, CH_L = STRIP_W + 0.4, STRIP_L + 0.4             # channel with 0.2 mm play all round
CH_X0 = 7.0                                           # header zone (the "+5V" / "GND" texts) lies before it
STRIP_X0 = CH_X0 + 0.2
TERM_X = [STRIP_X0 + PITCH / 2 + PITCH * k for k in range(N_TERM)]
M2_PILOT, PILOT_Z0 = 1.7, 0.8                         # blind pilot for the self-cutting M2 x 4, 0.8 mm of floor left under its tip
STRIP_HOLE_D = 2.2                                    # drilled into the strip; the first hole is 2.25 mm from the strip's end

# ---- layout across the plate -----------------------------------------------------------------------------------------------------
LIP_W, LIP_H = 1.2, 0.6                               # outer lip: holds the strip sideways, a wire passes over it (strip 0.3 + wire 0.8 > 0.6)
DIV_W, DIV_H = 1.6, 3.5                               # divider walls between the strips and the legend: no stray strand can bridge + and -
BAND_W = 6.0                                          # legend between the dividers; the same row order serves both strips
CH_Y = {"p5v": LIP_W, "gnd": LIP_W + CH_W + DIV_W + BAND_W + DIV_W}      # low edge of each channel
assert abs(CH_Y["gnd"] + CH_W + LIP_W - W) < 0.01, (CH_Y, W)
STOP_L, STOP_H = 1.3, 1.6                             # end stops in front of and behind each strip

# ---- legend, left to right along the rails (suggestion; the text on the plate fixes it) -----------------------------------------------
ROWS = ("SRV", "FCE", "IN", "XIA", "AMP")             # servo, face board, feed from the USB-C socket, XIAO, amp
TEXT_H, TEXT_CUT = 2.4, 0.5

# ---- placement on the tray (world coordinates of the v6 model) -------------------------------------------------------------------------
BOARD_WORLD = {"x_of_y0": 1.2, "y_of_x0": -15.7}      # x_world = 1.2 - y, y_world = x - 15.7

# ---- drill jig -------------------------------------------------------------------------------------------------------------------
JIG_L, JIG_W, JIG_T = 27.0, 12.0, 4.0
JIG_REC_W, JIG_REC_L, JIG_REC_D = STRIP_W + 0.5, STRIP_L + 0.4, 1.0       # recess on the underside (the bed side) for the strip
JIG_HOLE_D = 2.3


def box_w(x0, x1, y0, y1, z0, z1):
    return bd.Pos((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2) * bd.Box(abs(x1 - x0), abs(y1 - y0), abs(z1 - z0))


def cyl(r, z0, z1, x, y):
    return bd.Pos(x, y, (z0 + z1) / 2) * bd.Cylinder(r, abs(z1 - z0))


def fuse(parts):
    out = parts[0]
    for p in parts[1:]:
        out = out + p
    return out


def plate():
    sk = bd.Pos(L / 2, W / 2, 0) * bd.RectangleRounded(L, W, CORNER_R)
    return bd.extrude(sk, T)


def text_cut(s, x, y, rot, size=TEXT_H):
    """text engraved TEXT_CUT deep into the top face, centred on (x, y), turned by rot degrees (counter-clockwise seen from above)"""
    t = bd.extrude(bd.Text(s, size, font_style=bd.FontStyle.BOLD, align=(bd.Align.CENTER, bd.Align.CENTER)), TEXT_CUT)
    return bd.Pos(x, y, T - TEXT_CUT) * bd.Rot(0, 0, rot) * t


def features():
    x1 = CH_X0 + CH_L
    out = []
    for yc in CH_Y.values():
        out.append(box_w(CH_X0, x1, yc - 0.0, yc + CH_W, T - 0.1, T))                                    # (channel floor is the plate itself)
    out.append(box_w(CH_X0, x1, 0.0, LIP_W, T - 0.1, T + LIP_H))                                         # outer lips
    out.append(box_w(CH_X0, x1, W - LIP_W, W, T - 0.1, T + LIP_H))
    d1 = CH_Y["p5v"] + CH_W
    d2 = CH_Y["gnd"] - DIV_W
    out.append(box_w(CH_X0, x1, d1, d1 + DIV_W, T - 0.1, T + DIV_H))                                      # dividers
    out.append(box_w(CH_X0, x1, d2, d2 + DIV_W, T - 0.1, T + DIV_H))
    for yc in CH_Y.values():                                                                            # end stops, only across the channel
        out.append(box_w(CH_X0 - STOP_L, CH_X0, yc, yc + CH_W, T - 0.1, T + STOP_H))
        out.append(box_w(x1, x1 + STOP_L, yc, yc + CH_W, T - 0.1, T + STOP_H))
    return out


def cuts():
    out = []
    for yc in CH_Y.values():
        for x in TERM_X:
            out.append(cyl(M2_PILOT / 2, PILOT_Z0, T + 1.0, x, yc + CH_W / 2))
    band_y = CH_Y["p5v"] + CH_W + DIV_W + BAND_W / 2
    for x, s in zip(TERM_X, ROWS):
        out.append(text_cut(s, x, band_y, 90.0))
    ys = {k: v + CH_W / 2 for k, v in CH_Y.items()}
    out.append(text_cut("+5V", CH_X0 / 2 - 0.4, ys["p5v"], 0.0))
    out.append(text_cut("GND", CH_X0 / 2 - 0.4, ys["gnd"], 0.0))
    return out


def board_body():
    b = plate() + fuse(features())
    b = b - fuse(cuts())
    b.label = "wiring_board"
    b.color = GREY
    return b


def jig_body():
    j = bd.extrude(bd.Pos(JIG_L / 2, JIG_W / 2, 0) * bd.RectangleRounded(JIG_L, JIG_W, 1.5), JIG_T)
    rec = box_w((JIG_L - JIG_REC_L) / 2, (JIG_L + JIG_REC_L) / 2, (JIG_W - JIG_REC_W) / 2, (JIG_W + JIG_REC_W) / 2, -1.0, JIG_REC_D)
    x0 = (JIG_L - JIG_REC_L) / 2 + 0.2 + 2.25                                    # first hole 2.25 from the strip's end (strip starts 0.2 into the recess)
    holes = [cyl(JIG_HOLE_D / 2, -1.0, JIG_T + 1.0, x0 + PITCH * k, JIG_W / 2) for k in range(N_TERM)]
    j = j - rec - fuse(holes)
    j.label = "drill_jig"
    j.color = GREY
    return j


@model
def wiring_board():
    b = board_body()
    bb = b.bounding_box()
    assert abs(bb.size.X - L) < 0.01 and abs(bb.size.Y - W) < 0.01, bb.size
    assert abs(bb.max.Z - (T + DIV_H)) < 0.01 and abs(bb.min.Z) < 0.01, (bb.min.Z, bb.max.Z)
    assert len(b.solids()) == 1, len(b.solids())
    return b


@model
def drill_jig():
    j = jig_body()
    assert len(j.solids()) == 1
    return j


if __name__ == "__main__":
    for name, doc in (("wiring_board", wiring_board()), ("drill_jig", drill_jig())):
        sh = doc.shape
        print(f"{name}: volume {sh.volume / 1000:.2f} cm3 (PLA about {sh.volume / 1000 * 1.24:.1f} g solid), bbox {sh.bounding_box().size}", flush=True)
        if os.environ.get("STL"):
            out = Path(__file__).resolve().parent.parent / "exports" / "wiring_board_v2" / "STL"
            out.mkdir(parents=True, exist_ok=True)
            bd.export_stl(sh, str(out / f"{name}.stl"), tolerance=0.01, angular_tolerance=0.1)
            print("wrote", out / f"{name}.stl", flush=True)
