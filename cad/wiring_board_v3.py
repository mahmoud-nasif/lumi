"""Lumi wiring board v3 (2026-11-22): a closed two-part case (base + lid) in the breadboard pattern, made to lie on the v6 tray.
    ~/.local/bin/cadgen +0.8.2 run cad/wiring_board_v3.py            # build, print the checks and the viewer links
    STL=1 ~/.local/bin/cadgen +0.8.2 run cad/wiring_board_v3.py      # also write exports/wiring_board_v3/STL/*.stl
    uv run --no-project cad/dfm_check_v6.py --root exports/wiring_board_v3

Diodes (2026-11-24, final): the power rows read left to right  OUT-FACE | +5V | +5V | OUT-XIAO | (empty) | GND | GND.
    Each 1N5819 plugs on top: anode lead in a 1-pin female Dupont on a +5V pin (outer row), cathode lead in a 1-pin female Dupont on the
    outer pin of its OUT column. The two pins of an OUT column are joined underneath (like a signal column); the wire to the board plugs
    on the inner OUT pin. So: +5V pin -> diode -> OUT column -> wire to the board. Each OUT column is its own closed slot.
    The supply (USB-C VBUS / GND) is soldered to the bare wire of each block and enters through the side of the base (2026-11-25):
    +5V through the back (-x) wall along y 7, GND through the front (+x) wall between its rows.

No steel strip (2026-11-25): drilling the strip was not practical. Every node (+5V, GND, each OUT column, each signal column) is now the
    same: male header tails in one closed slot, one bare wire soldered along the tail tips. Header bodies rest on printed ledges at the old
    seat height, so the lid printed on 2026-11-24 still fits (its two top holes are no longer used). Contacts: male pins + female jumper ends.

Owner's choices (2026-11-22): steel strip + male pins; power AND the six signals on the board.
  - Power: +5V and GND are each 2 x 2 pins (two 1 x 2 male headers); a bare wire along the four tail tips makes the node.
  - Signals: two 1 x 6 male headers side by side; the two pins of each column are joined underneath by a short bare wire link,
    each link in its own closed slot (1.2 mm ribs between the columns, so D0..D7 cannot touch under the headers, 2026-11-24).
    Outer row = XIAO side, inner row = device side. A one-to-one junction needs no strip.
  - The lid has a 1.3 mm square hole over every pin (the breadboard pattern; holes only where there is a contact). The pins stand
    4.9 mm above the lid; the female Dupont ends in use plug on.
  - Lid to base: 2 x M3 x 8 into Ø2.6 pilots. The pins themselves line the lid up. The lid clamps the header bodies, so a pulled
    jumper cannot lift a header.
  - Fixed to the tray with two 2.5 mm cable ties through the tray's saddles at (-24, 0) and (4, 0): each tie goes through the saddle,
    up its outer face, over the crossbar of the lid's tab and down through the tab's window.

Model frame = v6 world frame in x and y (the case lies at x -20.5..0.5, y -15..15 on the tray); z = 0 at the tray floor
(world z = 3.0). Print: base bottom down, lid underside down, jig recess down; supports off.

Height budget (world z): lid top 11.2, Dupont housings to about 25, wire bends to about 31; frame deck underside 35.0.
No pin within |y| 8.6 because the SG90 body hangs down to z 19.75 over |y| 6.2 (head_v3 SERVOS: tab top 37.98 - 18.23).
"""
import os
from pathlib import Path

import build123d as bd
from cadgen import model

GREY = "#8c959f"
DARK = "#3b4148"

# ---- case outline -------------------------------------------------------------------------------------------------------------
X0, X1, Y0, Y1 = -20.5, 0.5, -15.0, 15.0              # 1.5 mm from both saddles (room for the tie), 0.8 mm from the leg pads
CORNER_R = 1.5

# ---- parts that go in ----------------------------------------------------------------------------------------------------------
P = 2.54
STRIP_T = 0.3                                         # no strip any more (2026-11-25): kept as part of the seat height so the printed lid still fits
BODY_H = 2.54                                         # plastic body of a male header
TAIL = 3.0                                            # short tail under the body (standard 11.5 mm header)
PIN_UP = 6.1                                          # long pin above the body
CAV = 3.0                                             # room under the strip / bodies: tails are not trimmed
FLOOR = 1.2
SEAT_P = FLOOR + CAV                                  # strip underside
SEAT = SEAT_P + STRIP_T                               # header body underside (power and signals at the same height)
H_BASE = SEAT + BODY_H                                # base top = lid underside = header body top
LID_T = 1.2
H_LID = H_BASE + LID_T
HOLE_SQ = 1.3                                         # square hole over each pin (0.64 pin, +-0.33 for the stack-up)

# ---- grid --------------------------------------------------------------------------------------------------------------------
XC = -10.0
COL = [XC + (k - 3) * P for k in range(7)]           # seven columns, -17.62 .. -2.38
ROW_P = (12.37, 9.83)                                 # power rows (outer, inner), +y side
ROW_S = (-12.37, -9.83)                               # signal rows (outer = XIAO side, inner = device side), -y side
STRIP_YC = (ROW_P[0] + ROW_P[1]) / 2                  # 11.1: centre of the steel pieces
STRIP_W = 5.0
PIECE_L = P + 2 * 1.15                                # 4.84: two columns, first and last hole 1.15 mm from the piece's ends
BLOCKS = {"p5v": (1, 2), "gnd": (5, 6)}               # columns of each power block (column 4 stays empty: it parts OUT-XIAO from GND)
OUTS = {"out_face": 0, "out_xiao": 3}                 # OUT columns: outer pin = diode cathode, inner pin = wire to the board, joined underneath
SIG_COLS = (0, 1, 2, 3, 4, 5)
SIG_NAMES = ("D0", "D1", "D2", "D4", "D6", "D7")
POCKET_PLAY = 0.2
IN_HOLE_D = 2.2                                       # lid hole of the 2026-11-24 lid (no longer used; kept so the printed lid matches)
IN_Y = 7.4                                            # y of the two supply holes (between the inner power row and the middle)
IN_X = {"p5v": (COL[1] + COL[2]) / 2, "gnd": (COL[5] + COL[6]) / 2}
CH_W = 1.6                                            # supply wire channel (22 AWG, about 1.4 over the insulation)
SUP_Y_P5V = 7.1                                       # +5V supply runs along y 7.1 to the back wall: +y is blocked by a frame-leg pad, below y 6.9 the wire meets the saddle
TUN_H = 2.0                                           # the back run is a tunnel near the floor (an open channel left a 0.6 mm wall to the header pocket)
SUP_Y_GND = (ROW_P[0] + ROW_P[1]) / 2                 # GND supply leaves the front wall between its two rows (y 11.1)
RIB_T = 1.2                                           # rib between two signal columns (print rule R4: no wall under 1.2); slot = P - RIB_T = 1.34
SLOT_W = P - RIB_T

# ---- screws, labels, tie tabs -----------------------------------------------------------------------------------------------------
SCREWS = ((-15.0, 0.0), (-5.0, 0.0))
M3_PILOT, M3_CLR, BOSS_D, BOSS_H = 2.6, 3.4, 7.0, 1.6   # M3 x 8: 1.2 + 1.6 in the lid, 5.2 in the base; pilot 6.0 deep
TEXT_CUT = 0.4
TAB_W, TAB_ARM, TAB_T = 6.4, 1.6, 2.4                 # tab over each saddle: two arms and a crossbar, window between
SADDLES = ((-24.0, -26.0, -22.0), (4.0, 2.0, 6.0))    # x centre, x min, x max (turned 90 deg: 4 x 12 mm, tunnel along x)
CROSSBAR = 1.6

# ---- drill jig for the power pieces ---------------------------------------------------------------------------------------------------
JIG_L, JIG_W, JIG_T = 8.84, 11.0, 4.5                 # stop wall 4.0 + piece 4.84: the open end face is the cut line
JIG_STOP = 4.0
JIG_REC_W, JIG_REC_D = STRIP_W + 0.5, 0.9
JIG_HOLE_D = 1.2                                      # guide for a Ø1.0 drill


def box_w(x0, x1, y0, y1, z0, z1):
    return bd.Pos((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2) * bd.Box(abs(x1 - x0), abs(y1 - y0), abs(z1 - z0))


def cyl(r, z0, z1, x, y):
    return bd.Pos(x, y, (z0 + z1) / 2) * bd.Cylinder(r, abs(z1 - z0))


def fuse(parts):
    out = parts[0]
    for p in parts[1:]:
        out = out + p
    return out


def outline(z0, z1):
    sk = bd.Pos((X0 + X1) / 2, (Y0 + Y1) / 2, 0) * bd.RectangleRounded(X1 - X0, Y1 - Y0, CORNER_R)
    return bd.Pos(0, 0, z0) * bd.extrude(sk, z1 - z0)


def text_cut(s, x, y, z_top, rot, size):
    t = bd.extrude(bd.Text(s, size, font_style=bd.FontStyle.BOLD, align=(bd.Align.CENTER, bd.Align.CENTER)), TEXT_CUT + 0.5)
    return bd.Pos(x, y, z_top - TEXT_CUT) * bd.Rot(0, 0, rot) * t


def pins():
    """(x, y, net) of every pin"""
    out = []
    for net, cols in BLOCKS.items():
        out += [(COL[c], y, net) for c in cols for y in ROW_P]
    for c, name in zip(SIG_COLS, SIG_NAMES):
        out += [(COL[c], y, name) for y in ROW_S]
    for net, c in OUTS.items():
        out += [(COL[c], y, net) for y in ROW_P]
    return out


def block_x(cols, half):
    return COL[cols[0]] - half, COL[cols[-1]] + half


# ======================================================================================================================
def base_body():
    b = outline(0.0, H_BASE)
    cuts = []
    yp0, yp1 = STRIP_YC - STRIP_W / 2 - POCKET_PLAY, STRIP_YC + STRIP_W / 2 + POCKET_PLAY      # 8.4 .. 13.8
    # header bodies: one pocket over OUT-FACE, +5V, OUT-XIAO (columns 0..3), one over GND (5, 6); column 4 stays solid
    for c0, c1 in ((0, 3), (5, 6)):
        cuts.append(box_w(COL[c0] - P / 2 - POCKET_PLAY, COL[c1] + P / 2 + POCKET_PLAY, yp0, yp1, SEAT, H_BASE + 1.0))
    for net, cols in BLOCKS.items():                                                         # block node: four tails + one bare wire, one closed slot
        cuts.append(box_w(COL[cols[0]] - SLOT_W / 2, COL[cols[-1]] + SLOT_W / 2, ROW_P[1] - 0.67, ROW_P[0] + 0.67, FLOOR, SEAT + 0.01))
    # supply wires through the side walls (open to the lid side so the wire is laid in, the lid closes the channel)
    xp = IN_X["p5v"]
    cuts.append(box_w(xp - CH_W / 2, xp + CH_W / 2, yp0 - 0.1, ROW_P[1] - 0.6, FLOOR, SEAT + 0.01))                    # from the +5V slot south (under the body)
    cuts.append(box_w(xp - CH_W / 2, xp + CH_W / 2, SUP_Y_P5V - CH_W / 2, yp0 + 0.1, FLOOR, H_BASE + 1.0))              # ... open to the lid side (grab the wire here)
    cuts.append(box_w(X0 - 1.0, xp + CH_W / 2, SUP_Y_P5V - CH_W / 2, SUP_Y_P5V + CH_W / 2, FLOOR, FLOOR + TUN_H))        # ... tunnel west out of the back wall
    xg = COL[BLOCKS["gnd"][-1]] + SLOT_W / 2 - 0.1
    cuts.append(box_w(xg, X1 + 1.0, SUP_Y_GND - CH_W / 2, SUP_Y_GND + CH_W / 2, FLOOR, SEAT + 0.01))                    # GND out of the front wall
    cuts.append(box_w(COL[BLOCKS["gnd"][-1]] + P / 2 + POCKET_PLAY - 0.01, X1 + 1.0, SUP_Y_GND - CH_W / 2, SUP_Y_GND + CH_W / 2, FLOOR, H_BASE + 1.0))
    for net, c in OUTS.items():                                                              # OUT column: both tails + the link, its own closed slot
        cuts.append(box_w(COL[c] - SLOT_W / 2, COL[c] + SLOT_W / 2, ROW_P[1] - 0.67, ROW_P[0] + 0.67, FLOOR, SEAT + 0.01))
    sx0, sx1 = block_x(SIG_COLS, P / 2 + 0.15)
    sy0, sy1 = ROW_S[0] - P / 2 - 0.15, ROW_S[1] + P / 2 + 0.15                              # -13.79 .. -8.41
    cuts.append(box_w(sx0, sx1, sy0, sy1, SEAT, H_BASE + 1.0))                               # header bodies
    for c in SIG_COLS:                                                                       # one closed slot per signal: tails + wire link + solder
        cuts.append(box_w(COL[c] - SLOT_W / 2, COL[c] + SLOT_W / 2, sy0 + 0.55, sy1 - 0.55, FLOOR, SEAT + 0.01))   # ribs between the slots
    for x, y in SCREWS:
        cuts.append(cyl(M3_PILOT / 2, H_BASE - 6.0, H_BASE + 1.0, x, y))
    b = b - fuse(cuts)
    b.label = "wiring_base"
    b.color = GREY
    return b


def tab(sx0, sx1, toward):
    """U-shaped tab from the case end over a saddle: two arms, a crossbar above the saddle, a window for the tie"""
    end = X1 if toward > 0 else X0
    far = sx1 if toward > 0 else sx0                                   # outer face of the saddle: the tie rises there
    xa, xb = (end - 0.5, far) if toward > 0 else (far, end + 0.5)
    hw = TAB_W / 2
    out = [box_w(xa, xb, -hw, -hw + TAB_ARM, H_BASE, H_BASE + TAB_T), box_w(xa, xb, hw - TAB_ARM, hw, H_BASE, H_BASE + TAB_T)]
    cb = (far - CROSSBAR, far) if toward > 0 else (far, far + CROSSBAR)
    out.append(box_w(cb[0], cb[1], -hw, hw, H_BASE, H_BASE + TAB_T))
    return fuse(out)


def lid_body():
    lid = outline(H_BASE, H_LID)
    lid = lid + fuse([cyl(BOSS_D / 2, H_LID - 0.1, H_LID + BOSS_H, x, y) for x, y in SCREWS])
    lid = lid + tab(SADDLES[1][1], SADDLES[1][2], +1) + tab(SADDLES[0][1], SADDLES[0][2], -1)
    cuts = [box_w(x - HOLE_SQ / 2, x + HOLE_SQ / 2, y - HOLE_SQ / 2, y + HOLE_SQ / 2, H_BASE - 1.0, H_LID + 1.0) for x, y, _ in pins()]
    cuts += [cyl(M3_CLR / 2, H_BASE - 1.0, H_LID + BOSS_H + 1.0, x, y) for x, y in SCREWS]
    cuts += [cyl(IN_HOLE_D / 2, H_BASE - 1.0, H_LID + 1.0, IN_X[n], IN_Y) for n in IN_X]                 # supply wires come up here
    cuts.append(text_cut("+5V", IN_X["p5v"], 4.9, H_LID, 0.0, 2.2))
    cuts.append(text_cut("GND", IN_X["gnd"], 4.9, H_LID, 0.0, 2.2))
    cuts.append(text_cut("FACE", COL[OUTS["out_face"]], IN_Y, H_LID, 0.0, 1.5))
    cuts.append(text_cut("XIAO", COL[OUTS["out_xiao"]], IN_Y, H_LID, 0.0, 1.5))
    for c, name in zip(SIG_COLS, SIG_NAMES):
        cuts.append(text_cut(name, COL[c], -6.3, H_LID, 90.0, 2.0))
    lid = lid - fuse(cuts)
    lid.label = "wiring_lid"
    lid.color = DARK
    return lid


def jig_body():
    """drill jig for a power piece: the strip slides in from the open end to the stop; drill the four holes; cut along the open face"""
    j = box_w(0.0, JIG_L, 0.0, JIG_W, 0.0, JIG_T)
    yc = JIG_W / 2
    j = j - box_w(JIG_STOP, JIG_L + 1.0, yc - JIG_REC_W / 2, yc + JIG_REC_W / 2, -1.0, JIG_REC_D)
    holes = [cyl(JIG_HOLE_D / 2, -1.0, JIG_T + 1.0, JIG_STOP + 1.15 + P * k, yc + dy) for k in range(2) for dy in (-P / 2, P / 2)]
    j = j - fuse(holes)
    j.label = "strip_drill_jig"
    j.color = GREY
    return j


@model
def wiring_base():
    b = base_body()
    assert len(b.solids()) == 1, len(b.solids())
    bb = b.bounding_box()
    assert abs(bb.max.Z - H_BASE) < 0.01 and abs(bb.min.Z) < 0.01
    return b


@model
def wiring_lid():
    lid = lid_body()
    assert len(lid.solids()) == 1, len(lid.solids())
    return lid


@model
def strip_drill_jig():
    return jig_body()


@model
def wiring_board_v3():
    """the closed case as it sits on the tray (floor at z 0), with the strips and headers as simple stand-ins"""
    parts = [base_body(), lid_body()]
    inside = []
    for x, y, net in pins():
        body = box_w(x - P / 2 + 0.02, x + P / 2 - 0.02, y - P / 2 + 0.02, y + P / 2 - 0.02, SEAT, SEAT + BODY_H)
        pin = box_w(x - 0.32, x + 0.32, y - 0.32, y + 0.32, SEAT - TAIL, SEAT + BODY_H + PIN_UP)
        h = body + pin
        h.label, h.color = f"pin_{net}_{x:.1f}_{y:.1f}", ("#dc2626" if net == "p5v" else "#1f2328" if net == "gnd" else "#8f1d1d" if net.startswith("out") else "#e3b341")
        inside.append(h)
    return bd.Compound(children=parts + inside)


if __name__ == "__main__":
    out = Path(__file__).resolve().parent.parent / "exports" / "wiring_board_v3" / "STL"
    for name, fn, flip in (("wiring_base", base_body, False), ("wiring_lid", lid_body, False)):          # the strip drill jig is no longer needed
        sh = fn()
        bb = sh.bounding_box()
        print(f"{name}: volume {sh.volume / 1000:.2f} cm3, bbox {bb.size.X:.1f} x {bb.size.Y:.1f} x {bb.size.Z:.2f}, z {bb.min.Z:.2f}..{bb.max.Z:.2f}", flush=True)
        if os.environ.get("STL"):
            out.mkdir(parents=True, exist_ok=True)
            pr = bd.Pos(0, 0, -bb.min.Z) * sh                     # print orientation: lowest face on the bed
            bd.export_stl(pr, str(out / f"{name}.stl"), tolerance=0.01, angular_tolerance=0.1)
            print("wrote", out / f"{name}.stl", flush=True)
    print(f"heights: base {H_BASE:.2f}, lid top {H_LID:.2f}, boss top {H_LID + BOSS_H:.2f} (world +3.0); pins stand {PIN_UP - LID_T:.2f} above the lid", flush=True)
