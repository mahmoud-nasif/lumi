#!/usr/bin/env python3
"""Draws docs/wiring_board_v2_wiring.svg (and .png): the power wiring board v2 from above (which wire goes under which screw) and
its place on the v6 tray.

    uv run --no-project --with cairosvg pc/draw_wiring_board_v2.py      # SVG and PNG
    python3 pc/draw_wiring_board_v2.py                                  # SVG only

The geometry is read from cad/wiring_board_v2.py as text constants (no CAD kernel needed); the wire list follows docs/HARDWARE.md.
"""
import math
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "docs"
src = (ROOT / "cad" / "wiring_board_v2.py").read_text()


def const(name):
    """a number from a line 'NAME = 1.5' or 'A, NAME, B = 1, 1.5, 2' of the CAD file"""
    for m in re.finditer(r"^([A-Z_0-9, ]+?)\s*=\s*([-0-9., ]+?)\s*(?:#.*)?$", src, re.M):
        names = [n.strip() for n in m.group(1).split(",")]
        vals = [v.strip() for v in m.group(2).split(",")]
        if name in names and len(names) == len(vals):
            return float(vals[names.index(name)])
    raise KeyError(name)


L, W = const("L"), const("W")
CH_X0, PITCH = const("CH_X0"), const("PITCH")
LIP_W, DIV_W, BAND_W = const("LIP_W"), const("DIV_W"), const("BAND_W")
STRIP_W, STRIP_L = const("STRIP_W"), const("STRIP_L")
CH_W = STRIP_W + 0.4
Y_P5V = LIP_W
Y_GND = LIP_W + CH_W + DIV_W + BAND_W + DIV_W
TERM_X = [CH_X0 + 0.2 + PITCH / 2 + PITCH * k for k in range(5)]

RED, BLACK, BLUE, GREEN, ORANGE, PALE = "#dc2626", "#1f2328", "#2563eb", "#0f8a6c", "#d97706", "#c5cbd3"
FONT = "DejaVu Sans, Arial, sans-serif"
o = []


def add(s):
    o.append(s)


def text(x, y, s, size=12, fill="#1f2328", anchor="start", weight="normal", rot=0):
    tr = f' transform="rotate({rot} {x:.1f} {y:.1f})"' if rot else ""
    add(f'<text x="{x:.1f}" y="{y:.1f}" font-family="{FONT}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" font-weight="{weight}"{tr}>{s}</text>')


def rect(x, y, w, h, fill, stroke="#1f2328", sw=1.2, rx=0, op=1.0, dash=None):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    add(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}" opacity="{op}"{d}/>')


def circle(x, y, r, fill, stroke="none", sw=1.0, dash=None):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}/>')


def line(x0, y0, x1, y1, col, w=2.0, dash=None):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    add(f'<path d="M{x0:.1f},{y0:.1f} L{x1:.1f},{y1:.1f}" stroke="{col}" stroke-width="{w}" stroke-linecap="round" fill="none"{d}/>')


# ======================================================================================================================
# panel 1: the board from above, board frame (x right, y up). +5 V strip at the bottom, GND strip at the top
# ======================================================================================================================
S = 17.0
BX, BY = 70.0, 290.0          # pixel position of the board's lower-left corner


def px(x):
    return BX + x * S


def py(y):
    return BY + (W - y) * S


WIDTH, HEIGHT = 1560, 1080
add(f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}">')
rect(0, 0, WIDTH, HEIGHT, "#ffffff", "none", 0)
text(30, 38, "Power wiring board v2: which wire goes under which screw", 22, weight="bold")
text(30, 60, "Seen from above, 31.4 x 22.4 mm, as printed. Power only: the six signal wires go straight from the XIAO to their device.", 13, "#57606a")

# board body
rect(px(0), py(W), L * S, W * S, "#e7eaee", "#57606a", 1.6, rx=2 * S * 0.5)
rect(px(CH_X0), py(W), (STRIP_L + 0.4) * S, LIP_W * S, "#cfd5dc", "none", 0)
# channels with the steel strips
for y0, name, col in ((Y_P5V, "+5V", RED), (Y_GND, "GND", BLACK)):
    rect(px(CH_X0), py(y0 + CH_W), (STRIP_L + 0.4) * S, CH_W * S, "#d5dae0", "#8c959f", 0.8)
    rect(px(CH_X0 + 0.2), py(y0 + CH_W / 2 + STRIP_W / 2), STRIP_L * S, STRIP_W * S, "#aeb6c0", "#57606a", 1.0)      # the steel strip
    text(px(2.8), py(y0 + CH_W / 2) + 6, name, 15, col, "middle", "bold")
    for x in TERM_X:
        circle(px(x), py(y0 + CH_W / 2), 1.9 * S * 0.5 + 1.5, "#7a828c", "#3b4148", 1.2)                       # M2 pan head
        line(px(x) - 5, py(y0 + CH_W / 2), px(x) + 5, py(y0 + CH_W / 2), "#2f353b", 1.6)
# dividers
for y0 in (Y_P5V + CH_W, Y_GND - DIV_W):
    rect(px(CH_X0), py(y0 + DIV_W), (STRIP_L + 0.4) * S, DIV_W * S, "#b6bcc4", "#57606a", 0.8)
# legend
rows = ("SRV", "FCE", "IN", "XIA", "AMP")
for x, r in zip(TERM_X, rows):
    text(px(x) + 4, py(W / 2) + 4, r, 14, "#57606a", "middle", "bold", rot=-90)

# wires and callouts: +5 V below, GND above
who = {
    "SRV": ("servo red (orange = signal, D4, not on the board)", "servo brown"),
    "FCE": ("face board 5 V via 1N5819 (only after test 1)", "face board GND"),
    "IN": ("USB-C socket 5V pad", "USB-C socket GND pad"),
    "XIA": ("XIAO 5V via 1N5819 (stripe to the XIAO)", "XIAO GND"),
    "AMP": ("amp VIN", "amp GND"),
}
for i, (x, r) in enumerate(zip(TERM_X, rows)):
    # +5 V: leave downwards, then run to a label column on the left, staggered
    ly = py(0) + 38 + i * 30
    line(px(x), py(Y_P5V + CH_W / 2), px(x), ly, RED, 2.6)
    line(px(x), ly, 640, ly, RED, 2.6)
    circle(px(x), py(Y_P5V + CH_W / 2), 4.0, RED, "#ffffff", 1.0)
    text(650, ly + 4, f"{who[r][0]}", 13, RED, "start", "bold" if r != "SRV" else "bold")
    ly2 = py(W) - 38 - (4 - i) * 30
    line(px(x), py(Y_GND + CH_W / 2), px(x), ly2, BLACK, 2.6)
    line(px(x), ly2, 640, ly2, BLACK, 2.6)
    circle(px(x), py(Y_GND + CH_W / 2), 4.0, BLACK, "#ffffff", 1.0)
    text(650, ly2 + 4, f"{who[r][1]}", 13, BLACK, "start", "bold")

# strip tips
text(px(0), py(W) - 12, "header end", 11, "#57606a")
# dimension arrows
y_dim = py(0) + 20 + 5 * 30 + 16
line(px(0), y_dim, px(L), y_dim, "#57606a", 1.2)
text(px(L / 2), y_dim - 4, "31.4 mm", 12, "#57606a", "middle")
x_dim = px(0) - 24
line(x_dim, py(W), x_dim, py(0), "#57606a", 1.2)
text(x_dim - 6, py(W / 2), "22.4 mm", 12, "#57606a", "middle", rot=-90)

# ---- cap and signal notes
ny = y_dim + 36
text(30, ny, "Not on the board", 15, weight="bold")
notes = [
    ("1000 µF capacitor: solder it straight across the servo's red and brown wires, at the servo (stripe = minus).", BLACK),
    ("Signals, one wire each: XIAO D0 to amp BCLK, D1 to LRC, D2 to DIN; D4 to the servo's orange wire; D6 (TX) to face RXD, D7 (RX) to face TXD.", BLUE),
    ("The 1N5819 diodes sit in the wire of XIAO 5V and (after test 1) face board VBus; stripe towards the board that is fed.", BLACK),
]
for i, (t, c) in enumerate(notes):
    text(30, ny + 24 + i * 22, "• " + t, 12.5, c)

# ======================================================================================================================
# panel 2: place on the tray (world frame: +x front = lens side, y to the left, seen from above)
# ======================================================================================================================
TX, TY, TS = 1330.0, 470.0, 3.9   # centre of the tray in the drawing and px per mm


def wx(x, y):
    return TX - y * TS, TY - x * TS      # world x up the page, world y to the left


text(1130, 150, "Where it lies on the v6 tray", 16, weight="bold")
text(1130, 170, "plan view of the tray floor; front (lens) at the top", 11.5, "#57606a")
circle(TX, TY, 40.0 * TS, "#f3f5f7", "#57606a", 1.6)                       # tray inner wall (about r 40)
# pod foot, pod outline (front)
px0, py0 = wx(31.5, 15.9)
rect(px0, py0, 42.4 * TS, 14.0 * TS, "#dbeafe", "#2563eb", 1.2, op=0.8)
text(TX - 5.0 * TS, TY - 25.0 * TS, "camera pod", 11, "#1d4ed8", "middle")
# bearing tower footprint of the legs
for a_deg, lab in ((72, ""), (-72, ""), (125, ""), (-125, "")):
    ax, ay = 26.0 * math.cos(math.radians(a_deg)), 26.0 * math.sin(math.radians(a_deg))
    cx, cy = wx(ax, ay)
    circle(cx, cy, 4.5 * TS, "#e5d9f2", "#7e57c2", 1.2)
# shell screw columns
for a_deg in (90, -90, 145, -145):
    ax, ay = 36.0 * math.cos(math.radians(a_deg)), 36.0 * math.sin(math.radians(a_deg))
    cx, cy = wx(ax, ay)
    circle(cx, cy, 3.5 * TS, "#fdebd0", "#b9770e", 1.0)
# USB socket at the back
ux0, uy0 = wx(-27.0, 8.0)
rect(ux0, uy0, 16.0 * TS, 13.8 * TS, "#1f6f5c", "#0b3d32", 1.0, op=0.85)
text(TX, TY + 36.5 * TS, "USB-C", 10.5, "#0b3d32", "middle", "bold")
# saddles
for sx, sy in ((-24.0, 0.0), (4.0, 0.0)):
    cx, cy = wx(sx, sy)
    rect(cx - 6 * TS, cy - 2 * TS, 12 * TS, 4 * TS, "#e8e2d0", "#8c7b45", 1.0)
# servo (hangs at z >= 22 mm: it is above the board) and the cable opening
sx0, sy0 = wx(6.2, 6.1)
rect(sx0, sy0, 12.2 * TS, 22.7 * TS, "none", "#c2410c", 1.4, dash="5 4")
text(TX + 8 * TS, TY - 8 * TS, "servo (above)", 10.5, "#c2410c", "end")
cx0, cy0 = wx(11.0, -6.7)
rect(cx0, cy0, 5.9 * TS, 5.8 * TS, "none", "#c2410c", 1.2, dash="3 3")
text(cx0 + 5.9 * TS / 2, cy0 - 5, "cable opening", 10, "#c2410c", "middle")
# the board: world x_w = 1.2 - y, y_w = x - 15.7 (x_b along the rails)
# corners of the board footprint in world: x_w in [-21.2, 1.2], y_w in [-15.7, 15.7]
c0x, c0y = wx(1.2, 15.7)
rect(c0x, c0y, L * TS, 22.4 * TS, "#e7eaee", "#1f2328", 1.8, op=0.95)
# rails inside the footprint: +5 V strip at the front (x_w near 1.2), GND at the rear
for yb, col, name in ((Y_P5V + CH_W / 2, RED, "+5V"), (Y_GND + CH_W / 2, BLACK, "GND")):
    xw = 1.2 - yb
    a, b = wx(xw, -15.7 + CH_X0 + 0.2), wx(xw, -15.7 + CH_X0 + 0.2 + STRIP_L)
    line(a[0], a[1], b[0], b[1], col, 5.0)
    text(wx(xw, -15.7 + 2.5)[0], wx(xw, -15.7 + 2.5)[1] + 4, name, 10.5, col, "middle", "bold")
text(TX + 20 * TS, TY + 14 * TS, "wiring board", 12, weight="bold", anchor="start")
text(TX + 20 * TS, TY + 14 * TS + 16, "stuck to the floor", 11, "#57606a")
text(TX + 20 * TS, TY + 14 * TS + 30, "with foam tape,", 11, "#57606a")
text(TX + 20 * TS, TY + 14 * TS + 44, "0.8 mm from both saddles", 11, "#57606a")
text(1130, 700, "Clear of: frame legs (purple), shell screws, pod, saddles,", 11.5, "#57606a")
text(1130, 716, "servo body (z >= 22 mm; the board is 10.5 mm high on the floor).", 11.5, "#57606a")
text(1130, 746, "Assembly: wire the board before the frame goes on", 11.5, "#57606a")
text(1130, 762, "(CAD_V6.md step 1); the wires leave through the cable opening.", 11.5, "#57606a")
add("</svg>")

svg = "\n".join(o)
(OUT / "wiring_board_v2_wiring.svg").write_text(svg)
print("wrote", OUT / "wiring_board_v2_wiring.svg")
try:
    import cairosvg
    cairosvg.svg2png(bytestring=svg.encode(), write_to=str(OUT / "wiring_board_v2_wiring.png"), scale=1.4)
    print("wrote", OUT / "wiring_board_v2_wiring.png")
except ImportError:
    print("cairosvg not available: SVG only")
