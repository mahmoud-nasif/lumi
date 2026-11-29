#!/usr/bin/env python3
"""Draws docs/wiring_board_v3_wiring.svg (and .png): the wiring board v3 lid from above with every pin's job, a cut through the
stack (how it is built), and the board's place on the v6 tray.

    uv run --no-project --with cairosvg pc/draw_wiring_board_v3.py      # SVG and PNG
    python3 pc/draw_wiring_board_v3.py                                  # SVG only

Geometry numbers are those of cad/wiring_board_v3.py (v6 world frame: +x to the front, +y to the left; drawn with +x to the right).
The wire list follows docs/HARDWARE.md.
"""
import math
import pathlib

OUT = pathlib.Path(__file__).resolve().parent.parent / "docs"
FONT = "DejaVu Sans, Arial, sans-serif"
RED, BLACK, BLUE, GREY, AMBER = "#dc2626", "#1f2328", "#2563eb", "#57606a", "#b7791f"

P = 2.54
COL = [-10.0 + (k - 3) * P for k in range(7)]
ROW_P, ROW_S = (12.37, 9.83), (-12.37, -9.83)
X0, X1, Y0, Y1 = -20.5, 0.5, -15.0, 15.0

DK = "#8f1d1d"
# power rows, left to right: OUT-FACE | +5V | +5V | OUT-XIAO | empty | GND | GND      (x, y, colour, label, job)
POWER = [
    (COL[1], ROW_P[0], RED, "a", "anode of the FACE diode"), (COL[2], ROW_P[0], RED, "a", "anode of the XIAO diode"),
    (COL[1], ROW_P[1], RED, "1", "amp VIN"), (COL[2], ROW_P[1], RED, "2", "servo red"),
    (COL[0], ROW_P[0], DK, "k", "FACE out: cathode of the FACE diode"), (COL[0], ROW_P[1], DK, "F", "FACE out: wire to face board VBus *"),
    (COL[3], ROW_P[0], DK, "k", "XIAO out: cathode of the XIAO diode"), (COL[3], ROW_P[1], DK, "X", "XIAO out: wire to XIAO 5V"),
    (COL[5], ROW_P[0], BLACK, "1", "amp GND"), (COL[6], ROW_P[0], BLACK, "3", "XIAO GND"),
    (COL[5], ROW_P[1], BLACK, "2", "servo brown"), (COL[6], ROW_P[1], BLACK, "4", "face board GND"),
]
SIGNALS = [("D0", "amp BCLK"), ("D1", "amp LRC"), ("D2", "amp DIN"), ("D4", "servo orange"), ("D6", "face board RXD"), ("D7", "face board TXD")]

o = []


def add(s):
    o.append(s)


def text(x, y, s, size=12, fill=BLACK, anchor="start", weight="normal", rot=0):
    tr = f' transform="rotate({rot} {x:.1f} {y:.1f})"' if rot else ""
    add(f'<text x="{x:.1f}" y="{y:.1f}" font-family="{FONT}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" font-weight="{weight}"{tr}>{s}</text>')


def rect(x, y, w, h, fill, stroke=BLACK, sw=1.2, rx=0.0, op=1.0, dash=None):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    add(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}" opacity="{op}"{d}/>')


def circle(x, y, r, fill, stroke="none", sw=1.0):
    add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')


def line(x0, y0, x1, y1, col, w=1.5, dash=None):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    add(f'<path d="M{x0:.1f},{y0:.1f} L{x1:.1f},{y1:.1f}" stroke="{col}" stroke-width="{w}" fill="none" stroke-linecap="round"{d}/>')


W, H = 1500, 1120
add(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">')
rect(0, 0, W, H, "#ffffff", "none", 0)
text(30, 40, "Wiring board v3: what plugs in where", 23, weight="bold")
text(30, 64, "Lid seen from above, as it lies on the tray (front of the robot to the right). Female Dupont ends plug onto the pins.", 13, GREY)

# ======================================================================================================================
# panel 1: the lid from above
# ======================================================================================================================
S = 17.0
OX, OY = 900.0, 370.0          # pixel of world (0, 0)


def px(x):
    return OX + x * S


def py(y):
    return OY - y * S


rect(px(X0), py(Y1), (X1 - X0) * S, (Y1 - Y0) * S, "#e9ecef", "#3b4148", 1.8, rx=1.5 * S)
for sx0, sx1, toward in ((-26.0, -20.0, -1), (0.0, 6.0, 1)):        # tabs over the saddles
    rect(px(sx0), py(3.2), (sx1 - sx0) * S, 6.4 * S, "#dfe3e8", "#3b4148", 1.0)
    wx0 = -24.4 if toward < 0 else 0.5
    rect(px(wx0), py(1.6), 3.9 * S, 3.2 * S, "#ffffff", "#3b4148", 1.0)
    text(px((sx0 + sx1) / 2), py(-4.6), "tie", 11, AMBER, "middle", "bold")
for x in (-15.0, -5.0):                                              # screw bosses
    circle(px(x), py(0), 3.5 * S, "#d5dae0", "#3b4148", 1.0)
    circle(px(x), py(0), 1.7 * S, "#ffffff", "#3b4148", 1.0)
    text(px(x), py(0) + 4, "M3", 11, GREY, "middle", "bold")
IN_Y = 7.4
for x0, x1, y, col, lab, tx_, anchor in ((-13.81, -23.5, 7.1, RED, "USB-C VBUS in (back wall)", -23.8, "end"),
                                        (-2.38, 3.5, 11.1, BLACK, "USB-C GND in (front wall)", 3.8, "start")):
    line(px(x0), py(y if col == RED else y), px(x1), py(y), col, 3.0, dash="6 3")     # supply wire under the lid (dashed), soldered to the node
    if col == RED:
        line(px(x0), py(9.2), px(x0), py(y), col, 3.0, dash="6 3")
    text(px(tx_), py(y) + 4, lab, 11, col, anchor, "bold")
text(px(-13.81), py(4.4) + 6, "+5V", 15, RED, "middle", "bold")
text(px(-3.65), py(4.4) + 6, "GND", 15, BLACK, "middle", "bold")
text(px(COL[0]), py(IN_Y) + 5, "FACE", 11, DK, "middle", "bold")
text(px(COL[3]), py(IN_Y) + 5, "XIAO", 11, DK, "middle", "bold")


def pin(x, y, col, label=None):
    rect(px(x) - 0.65 * S, py(y) - 0.65 * S, 1.3 * S, 1.3 * S, "#2b2f33", "none", 0)
    rect(px(x) - 0.32 * S, py(y) - 0.32 * S, 0.64 * S, 0.64 * S, "#e3b341", "#7d5a00", 0.6)
    if label:
        circle(px(x), py(y), 9.5, col, "#ffffff", 1.5)
        text(px(x), py(y) + 4.5, label, 12, "#ffffff", "middle", "bold")


for x, y, col, lab, _ in POWER:
    pin(x, y, col, lab)
for c in range(6):
    for y in ROW_S:
        pin(COL[c], y, BLUE)
for a_x, k_x in ((COL[1], COL[0]), (COL[2], COL[3])):                # each diode: anode on +5V (a), cathode on its OUT column (k)
    y = ROW_P[0] + 1.75
    line(px(a_x), py(ROW_P[0]) - 10, px(a_x), py(y), "#8a9099", 1.6)
    line(px(k_x), py(ROW_P[0]) - 10, px(k_x), py(y), "#8a9099", 1.6)
    line(px(a_x), py(y), px(k_x), py(y), "#8a9099", 1.6)
    xm = (a_x + k_x) / 2
    rect(px(xm) - 0.9 * S, py(y) - 0.45 * S, 1.8 * S, 0.9 * S, "#1f2328", "none", 0, rx=2)
    bx = px(xm) + (-0.9 * S if k_x < a_x else 0.9 * S - 4)                       # cathode band on the OUT side
    rect(bx, py(y) - 0.45 * S, 4, 0.9 * S, "#d9dde2", "none", 0)

# row captions
text(px(X1) + 12, py(ROW_S[0]) + 4, "outer row: wire from the XIAO", 12, BLUE)
text(px(X1) + 12, py(ROW_S[1]) + 4, "inner row: wire to the device", 12, BLUE)
text(px(X0), py(Y1) - 12, "21 x 30 mm (32 mm with the tie tabs), 8.2 mm high on the tray floor", 12, GREY)

# ---- tables on the left -------------------------------------------------------------------------------------------------
tx, ty = 30, 110
text(tx, ty, "Power: +5V pin  ->  diode  ->  OUT column  ->  board", 15, weight="bold")
text(tx, ty + 20, "A block = one node. OUT column: its two pins joined underneath.", 12, GREY)
for i, (_, _, col, lab, job) in enumerate(POWER):
    y = ty + 46 + i * 22
    circle(tx + 10, y - 4, 9, col, "#ffffff", 1)
    text(tx + 10, y + 0.5, lab, 11, "#ffffff", "middle", "bold")
    text(tx + 28, y, job, 12.5)
text(tx, ty + 46 + 12 * 22, "Diode stripe (cathode) on the k pin.", 11.5, GREY)
text(tx, ty + 46 + 13 * 22 - 4, "USB-C supply: soldered to the node, in through the side walls. * after test 1", 11.5, GREY)

sy = 720
text(tx, sy, "Signals: each column joins its two pins", 15, weight="bold")
text(tx, sy + 20, "X row (outer) = from the XIAO pin, inner row = to the device", 12, GREY)
for i, (d, dev) in enumerate(SIGNALS):
    y = sy + 46 + i * 24
    text(tx, y, f"{d}", 13, BLUE, weight="bold")
    text(tx + 40, y, f"XIAO {d}  →  {dev}", 13)

# ======================================================================================================================
# panel 2: cut through a power block (how the stack goes together)
# ======================================================================================================================
cx, cy, CS = 470.0, 1040.0, 22.0       # pixel of (y = 8.4 .. 13.8 cut, z = 0 base bottom)
text(cx - 20, 690, "Cut through a node (across the rows)", 15, weight="bold")


def cz(z):
    return cy - z * CS


def cyy(y):
    return cx + (y - 7.0) * CS


rect(cyy(7.0), cz(7.04), 7.6 * CS, 7.04 * CS, "#e9ecef", "#3b4148", 1.2)                       # base
rect(cyy(8.4), cz(7.04), 5.4 * CS, (7.04 - 4.5) * CS, "#ffffff", "none", 0)                     # body pocket
rect(cyy(ROW_P[1] - 0.67), cz(4.5), (ROW_P[0] - ROW_P[1] + 1.34) * CS, 3.3 * CS, "#ffffff", "none", 0)   # one closed slot per node
rect(cyy(7.0), cz(8.24), 7.6 * CS, 1.2 * CS, "#3b4148", "#1f2328", 1.0)                          # lid
for yr in ROW_P:
    rect(cyy(yr - 1.27), cz(7.04), 2.54 * CS, 2.54 * CS, "#1f2328", "#000000", 0.8)              # header body
    rect(cyy(yr - 0.65), cz(8.24), 1.3 * CS, 1.2 * CS, "#ffffff", "none", 0)                     # lid hole
    rect(cyy(yr - 0.32), cz(13.14), 0.64 * CS, (13.14 - 1.5) * CS, "#e3b341", "#7d5a00", 0.8)    # pin
    add(f'<ellipse cx="{cyy(yr):.1f}" cy="{cz(1.85):.1f}" rx="{0.6 * CS:.1f}" ry="{0.35 * CS:.1f}" fill="#c0c6cc" stroke="#57606a"/>')
line(cyy(ROW_P[1]), cz(1.85), cyy(ROW_P[0]), cz(1.85), "#8a9099", 3.0)                           # bare wire along the tail tips
labels = [(13.14, "pin, 4.9 mm above the lid: the Dupont end goes here"), (7.64, "lid (1.2 mm, square holes)"),
          (5.8, "header body, clamped by the lid"), (4.5, "body rests on a printed ledge"),
          (1.85, "bare wire soldered along the tail tips = the node"), (0.6, "base, sits on the tray floor")]
for z, s in labels:
    line(cyy(13.9), cz(z), cyy(14.6), cz(z), GREY, 1.0)
    text(cyy(14.8), cz(z) + 4, s, 12, BLACK)

# ======================================================================================================================
# panel 3: on the tray
# ======================================================================================================================
TX, TY, TS = 1240.0, 815.0, 3.6
text(1050, 625, "Where it lies on the v6 tray", 15, weight="bold")
text(1050, 643, "plan view, front (camera) to the right", 11.5, GREY)


def wx(x, y):
    return TX + x * TS, TY - y * TS


circle(TX, TY, 40.0 * TS, "#f3f5f7", GREY, 1.6)
a, b = wx(17.5, 15.9)
rect(a, b, 14.0 * TS, 42.4 * TS, "#dbeafe", "#2563eb", 1.0, op=0.8)
text(*wx(24.5, 18.0), "pod", 10.5, "#1d4ed8", "middle")
for ang in (72, -72, 125, -125):
    circle(*wx(26 * math.cos(math.radians(ang)), 26 * math.sin(math.radians(ang))), 4.5 * TS, "#e5d9f2", "#7e57c2", 1.0)
for ang in (90, -90, 145, -145):
    circle(*wx(36 * math.cos(math.radians(ang)), 36 * math.sin(math.radians(ang))), 3.5 * TS, "#fdebd0", "#b9770e", 1.0)
a, b = wx(-40.8, 8.0)
rect(a, b, 13.8 * TS, 16.0 * TS, "#1f6f5c", "#0b3d32", 1.0, op=0.85)
text(*wx(-34.0, -11.5), "USB-C", 10, "#0b3d32", "middle", "bold")
for sx, sy_ in ((-24.0, 0.0), (4.0, 0.0), (-10.0, 30.0), (-10.0, -30.0)):
    w_, h_ = (4.0, 12.0) if sy_ == 0 else (12.0, 4.0)
    a, b = wx(sx - w_ / 2, sy_ + h_ / 2)
    rect(a, b, w_ * TS, h_ * TS, "#e8e2d0", "#8c7b45", 1.0)
a, b = wx(X0, Y1)
rect(a, b, (X1 - X0) * TS, (Y1 - Y0) * TS, "#cfd5dc", "#1f2328", 1.6)
a, b = wx(-16.4, 6.2)
rect(a, b, 22.5 * TS, 12.4 * TS, "none", "#c2410c", 1.3, dash="5 4")
a, b = wx(5.2, -6.7)
rect(a, b, 5.8 * TS, 5.9 * TS, "none", "#c2410c", 1.2, dash="3 3")
text(*wx(8.0, -15.5), "cable opening", 9.5, "#c2410c", "middle")
text(*wx(-5.0, 2.5), "servo above", 9.5, "#c2410c", "middle")
notes = ["Case x -20.5..0.5, y -15..15 (v6 world); 1.5 mm to the two saddles,",
         "0.8 mm to the frame-leg pads; checked against the tray STL.",
         "Two cable ties through the saddles at the ends hold it down.",
         "Plugged Dupont ends reach about z 25, the deck is at z 35;",
         "no pin under the servo (its body comes down to z 19.75).",
         "Spare saddles (top and bottom) are for the amp."]
for i, s in enumerate(notes):
    text(1050, 985 + i * 18, s, 11.5, GREY)
add("</svg>")

svg = "\n".join(o)
(OUT / "wiring_board_v3_wiring.svg").write_text(svg)
print("wrote", OUT / "wiring_board_v3_wiring.svg")
try:
    import cairosvg
    cairosvg.svg2png(bytestring=svg.encode(), write_to=str(OUT / "wiring_board_v3_wiring.png"), scale=1.3)
    print("wrote", OUT / "wiring_board_v3_wiring.png")
except ImportError:
    print("cairosvg not available: SVG only")
