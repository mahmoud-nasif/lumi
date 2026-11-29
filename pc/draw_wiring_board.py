#!/usr/bin/env python3
"""Draws docs/wiring_board_v1_wiring.svg (and .png): the printed wiring board from above with every wire.

    uv run --no-project --with cairosvg pc/draw_wiring_board.py      # SVG and PNG
    python3 pc/draw_wiring_board.py                                  # SVG only (no cairosvg)

Board geometry is the same as cad/wiring_board_v1.py (mm, x to the right, y up, USB-C socket at the left edge).
Where the parts lie on the grid is only a suggestion; the pin numbers follow docs/HARDWARE.md.
"""
import pathlib

OUT = pathlib.Path(__file__).resolve().parent.parent / "docs"

S = 6.0                                  # px per mm
XMIN, XMAX, YMIN, YMAX = -36.0, 142.0, -12.0, 120.0
PW, PH = (XMAX - XMIN) * S, (YMAX - YMIN) * S
MARGIN = 36
WIDTH = PW + 2 * MARGIN

RED, BLACK, BLUE, GREEN, PALE = "#dc2626", "#1f2328", "#2563eb", "#0f8a6c", "#c5cbd3"
FONT = "DejaVu Sans, Arial, sans-serif"

PIN0, PITCH = 47.77, 2.54                # first pin of each rail strip
Y_GND, Y_5V = 5.5, 16.5
XI_X0, XI_BOT, XI_TOP = 79.0, 42.0, 58.0  # XIAO pin rows
AMP_PX, AMP_PY0 = 50.5, 42.4             # amp pin column


def rail_pin(k):
    return PIN0 + PITCH * k


class Panel:
    def __init__(self, ox, oy):
        self.ox, self.oy, self.o = ox, oy, []

    def p(self, x, y):
        return self.ox + (x - XMIN) * S, self.oy + (YMAX - y) * S

    def rect(self, x0, y0, x1, y1, fill, stroke="#1f2328", sw=1.2, rx=0.0, dash=None, op=1.0):
        (ax, ay), (bx, by) = self.p(min(x0, x1), max(y0, y1)), self.p(max(x0, x1), min(y0, y1))
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.o.append(f'<rect x="{ax:.1f}" y="{ay:.1f}" width="{bx - ax:.1f}" height="{by - ay:.1f}" rx="{rx * S:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}" opacity="{op}"{d}/>')

    def circle(self, x, y, r, fill, stroke="none", sw=1.0):
        cx, cy = self.p(x, y)
        self.o.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r * S:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')

    def wire(self, pts, color, w=2.6, dash=None, dots=True):
        d = " ".join(("M" if i == 0 else "L") + f"{x:.1f},{y:.1f}" for i, (x, y) in enumerate(self.p(*q) for q in pts))
        ds = f' stroke-dasharray="{dash}"' if dash else ""
        self.o.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{w}" stroke-linejoin="round" stroke-linecap="round"{ds}/>')
        if dots:
            for q in (pts[0], pts[-1]):
                cx, cy = self.p(*q)
                self.o.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{max(w, 2.6) * 0.95:.1f}" fill="{color}" stroke="#ffffff" stroke-width="0.8"/>')

    def text(self, x, y, s, size=12, fill="#1f2328", anchor="start", weight="normal", rot=0, style="normal"):
        cx, cy = self.p(x, y)
        tr = f' transform="rotate({rot} {cx:.1f} {cy:.1f})"' if rot else ""
        self.o.append(f'<text x="{cx:.1f}" y="{cy:.1f}" font-family="{FONT}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" font-weight="{weight}" font-style="{style}"{tr}>{s}</text>')

    def diode(self, x, y, up=True, color=RED):
        """triangle pointing along the current (towards the board it feeds) with the cathode bar"""
        cx, cy = self.p(x, y)
        s = 7.0
        sg = -1 if up else 1
        self.o.append(f'<rect x="{cx - s - 2:.1f}" y="{cy - s - 3:.1f}" width="{2 * s + 4:.1f}" height="{2 * s + 6:.1f}" fill="#ffffff" stroke="none"/>')
        self.o.append(f'<path d="M{cx - s:.1f},{cy - sg * s:.1f} L{cx + s:.1f},{cy - sg * s:.1f} L{cx:.1f},{cy + sg * s:.1f} Z" fill="{color}"/>')
        self.o.append(f'<path d="M{cx - s:.1f},{cy + sg * s:.1f} L{cx + s:.1f},{cy + sg * s:.1f}" stroke="{color}" stroke-width="3"/>')


def base(pn, title, sub):
    """everything that does not change between the two panels: board, parts, pin labels"""
    x0, y0 = pn.p(XMIN, YMAX)
    pn.o.append(f'<rect x="{x0:.1f}" y="{y0 - 44:.1f}" width="{PW:.1f}" height="{PH + 44:.1f}" rx="10" fill="#ffffff" stroke="#d0d7de"/>')
    pn.o.append(f'<text x="{x0 + 16:.1f}" y="{y0 - 16:.1f}" font-family="{FONT}" font-size="19" font-weight="bold" fill="#1f2328">{title}</text>')
    pn.o.append(f'<text x="{x0 + PW - 16:.1f}" y="{y0 - 16:.1f}" font-family="{FONT}" font-size="13" fill="#57606a" text-anchor="end">{sub}</text>')

    # ---- the printed board
    pn.rect(0, 0, 100, 78, "#e7eaee", "#57606a", 1.6, rx=4)
    pn.text(50, 79.6, "printed wiring board (seen from above)", 11, "#57606a", "middle")
    for i in range(8):
        for j in range(5):
            pn.circle(15 + 10 * i, 30 + 10 * j, 2.2, "#ffffff", "#8c959f", 1.0)
    for y in (3.5, 18.5):
        pn.circle(40, y, 2.2, "#ffffff", "#8c959f", 1.0)
    pn.rect(38.9, 3.5, 41.1, 18.5, "#f5e6c8", "#b08900", 0.8, op=0.9)       # the tie over the feed wires
    pn.text(40, 24.2, "cable tie", 9.5, "#7d6200", "middle")
    pn.text(40, 22.3, "over both feed wires", 9.5, "#7d6200", "middle")

    # ---- rails with their header strips
    for yc, lab, col in ((Y_GND, "−", BLACK), (Y_5V, "+", RED)):
        pn.rect(46, yc - 4, 74.8, yc + 4, "#b6bcc4", "#57606a", 1.0, rx=0.5)
        pn.rect(46, yc - 1.5, 72.4, yc + 1.5, "#3b4148", "none", 0)
        for k in range(10):
            pn.rect(rail_pin(k) - 0.55, yc - 0.55, rail_pin(k) + 0.55, yc + 0.55, "#e3b341", "#7d5a00", 0.6)
        pn.text(80.5, yc - 2.3, lab, 30, col, "middle", "bold")
    pn.text(87, Y_5V - 1.2, "5 V rail", 12, RED, "start", "bold")
    pn.text(87, Y_GND - 1.2, "GND rail", 12, BLACK, "start", "bold")

    # ---- USB-C socket (Adafruit 4090) on its seat
    pn.rect(2, 0.84, 16, 21.16, "#1f6f5c", "#0b3d32", 1.0, rx=0.6)
    pn.rect(-1.0, 6.5, 8.5, 15.5, "#c9ced6", "#57606a", 1.0, rx=1.2)
    pn.text(9, 23.0, "USB-C socket", 10.5, "#0b3d32", "middle", "bold")
    pn.rect(12.8, 15.3, 15.2, 17.7, "#e3b341", "#7d5a00", 0.6)
    pn.rect(12.8, 4.3, 15.2, 6.7, "#e3b341", "#7d5a00", 0.6)
    pn.text(12.2, 15.4, "5V", 9, "#ffffff", "end", "bold")
    pn.text(12.2, 4.4, "GND", 9, "#ffffff", "end", "bold")
    pn.wire([(-36, 11), (-1.0, 11)], "#6e7781", 9, dots=False)
    pn.rect(-14, 7.2, -1.0, 14.8, "#8c959f", "#57606a", 1.0, rx=1.5)
    pn.text(-35, 17.5, "USB-C charger", 12, "#1f2328", "start", "bold")
    pn.text(-35, 14.6, "5 V, 3 A", 11, "#57606a")
    pn.text(-35, 3.8, "the only power", 10.5, "#57606a")
    pn.text(-35, 1.2, "cable", 10.5, "#57606a")

    # ---- amp
    pn.rect(34, 40, 52, 60, "#dbeafe", "#1f2328", 1.2, rx=0.8)
    pn.text(35, 61.2, "amp (MAX98357A)", 11, "#1f2328", "start", "bold")
    for k, name in enumerate(("VIN", "GND", "SD", "GAIN", "DIN", "BCLK", "LRC")):
        y = AMP_PY0 + PITCH * k
        pn.rect(AMP_PX - 0.6, y - 0.6, AMP_PX + 0.6, y + 0.6, "#e3b341", "#7d5a00", 0.6)
        pn.text(AMP_PX - 1.3, y - 0.55, name, 9, "#1f2328", "end", "bold" if name in ("VIN", "GND") else "normal")
    for y, name in ((47, "−"), (53, "+")):
        pn.rect(34.6, y - 1.0, 36.6, y + 1.0, "#9aa3ad", "#57606a", 0.6)
        pn.text(37.2, y - 0.6, name, 9.5, "#1f2328")
    pn.rect(43.9, 30, 46.1, 70, "#f5e6c8", "#b08900", 0.8, op=0.75)          # a tie over the amp, hole to hole
    pn.text(45, 72.6, "cable tie through two holes", 9.5, "#7d6200", "middle")

    # ---- XIAO
    pn.rect(76, 41, 97.5, 59, "#dcfce7", "#1f2328", 1.2, rx=0.8)
    pn.rect(95.6, 46, 99.6, 54, "#c9ced6", "#57606a", 1.0, rx=0.8)
    pn.text(86.5, 50.7, "XIAO", 13, "#1f2328", "middle", "bold")
    pn.text(86.5, 47.9, "ESP32-S3 Sense", 9.5, "#57606a", "middle")
    for k, name in enumerate(("D7", "D8", "D9", "D10", "3V3", "GND", "5V")):
        x = XI_X0 + PITCH * k
        pn.rect(x - 0.6, XI_BOT - 0.6, x + 0.6, XI_BOT + 0.6, "#e3b341", "#7d5a00", 0.6)
        pn.text(x + 0.55, XI_BOT + 1.4, name, 8.5, "#1f2328", "start", "bold" if name in ("5V", "GND") else "normal", rot=-90)
    for k, name in enumerate(("D6", "D5", "D4", "D3", "D2", "D1", "D0")):
        x = XI_X0 + PITCH * k
        pn.rect(x - 0.6, XI_TOP - 0.6, x + 0.6, XI_TOP + 0.6, "#e3b341", "#7d5a00", 0.6)
        pn.text(x + 0.55, XI_TOP - 1.4, name, 8.5, "#1f2328", "end", rot=-90)
    pn.text(101.5, 51.2, "XIAO's own USB:", 10, "#57606a")
    pn.text(101.5, 48.6, "PC cable, flashing only", 10, "#57606a")

    # ---- face board (off the plate)
    pn.rect(52, 88, 104, 116, "#ede9fe", "#1f2328", 1.2, rx=3)
    pn.text(78, 108.5, "face board (display)", 13, "#1f2328", "middle", "bold")
    pn.text(78, 105.0, "its labelled pins; it lies next to the plate", 10, "#57606a", "middle")
    for x, name in ((63.01, "VBus"), (66.82, "GND"), (72.0, "TXD"), (79.0, "RXD")):
        pn.rect(x - 0.6, 88.9, x + 0.6, 90.1, "#e3b341", "#7d5a00", 0.6)
        pn.text(x + 0.55, 91.0, name, 8.5, "#1f2328", "start", "bold" if name in ("VBus", "GND") else "normal", rot=-90)

    # ---- servo with its three-wire lead
    pn.rect(114, 6, 140, 34, "#fef3c7", "#1f2328", 1.2, rx=2)
    pn.text(127, 21.5, "SG90 servo", 13, "#1f2328", "middle", "bold")
    pn.text(127, 18.2, "its plug: 3 wires", 10, "#57606a", "middle")
    for y, col in ((26, "#f59e0b"), (20, RED), (14, "#7c4a21")):
        pn.wire([(106, y), (114, y)], col, 3.2, dots=False)
        pn.rect(105.2, y - 0.8, 106.8, y + 0.8, "#e3b341", "#7d5a00", 0.6)
    pn.text(110, 27.3, "orange", 8.5, "#9a6700", "middle")
    pn.text(110, 21.3, "red", 8.5, RED, "middle")
    pn.text(110, 15.3, "brown", 8.5, "#7c4a21", "middle")

    # ---- speaker
    pn.circle(-21, 50, 11.5, "#f1f5f9", "#1f2328", 1.2)
    pn.circle(-21, 50, 4.5, "#cbd5e1", "#57606a", 1.0)
    pn.text(-21, 64.0, "speaker", 13, "#1f2328", "middle", "bold")


def power_wires(pn, pale=False):
    c = (lambda col: PALE) if pale else (lambda col: col)
    w = 1.6 if pale else 2.8
    dots = not pale
    pn.wire([(14, Y_5V), (47.2, Y_5V)], c(RED), w + 1.2, dots=dots)                                   # feed +
    pn.wire([(14, Y_GND), (47.2, Y_GND)], c(BLACK), w + 1.2, dots=dots)                               # feed -
    # 1 amp
    pn.wire([(rail_pin(4), Y_5V), (rail_pin(4), AMP_PY0), (AMP_PX, AMP_PY0)], c(RED), w, dots=dots)
    pn.wire([(rail_pin(5), Y_GND), (rail_pin(5) + 1.27, Y_GND), (rail_pin(5) + 1.27, AMP_PY0 + PITCH), (AMP_PX, AMP_PY0 + PITCH)], c(BLACK), w, dots=dots)
    # 2 face board (red only after the VBus test)
    pn.wire([(rail_pin(6), Y_5V), (rail_pin(6), 89.5)], c(RED), w, dash=None if pale else "9 6", dots=dots)
    pn.wire([(rail_pin(7), Y_GND), (rail_pin(7) + 1.27, Y_GND), (rail_pin(7) + 1.27, 89.5)], c(BLACK), w, dots=dots)
    # 3 XIAO
    pn.wire([(rail_pin(8), Y_5V), (rail_pin(8), 27), (XI_X0 + 6 * PITCH, 27), (XI_X0 + 6 * PITCH, XI_BOT)], c(RED), w, dots=dots)
    pn.wire([(rail_pin(9), Y_GND), (77, Y_GND), (77, 9.5), (XI_X0 + 5 * PITCH, 9.5), (XI_X0 + 5 * PITCH, XI_BOT)], c(BLACK), w, dots=dots)
    # 4 servo
    pn.wire([(rail_pin(9), Y_5V), (rail_pin(9), 22.5), (102, 22.5), (102, 20), (106, 20)], c(RED), w, dots=dots)
    pn.wire([(rail_pin(8), Y_GND), (rail_pin(8), 1.5), (103.5, 1.5), (103.5, 14), (106, 14)], c(BLACK), w, dots=dots)
    if pale:
        return
    pn.diode(rail_pin(6), 78, up=True)
    pn.diode(XI_X0 + 6 * PITCH, 34.5, up=True)
    pn.text(61.5, 77.2, "diode", 10, RED, "end", "bold")
    pn.text(96.3, 35.2, "diode 1N5819,", 10, RED, "start", "bold")
    pn.text(96.3, 32.6, "stripe towards the XIAO", 10, RED)
    # the capacitor across the servo's red and brown
    cx, cy = pn.p(110, 17)
    pn.o.append(f'<path d="M{cx:.1f},{cy - 18:.1f} L{cx:.1f},{cy - 4:.1f} M{cx - 8:.1f},{cy - 4:.1f} L{cx + 8:.1f},{cy - 4:.1f} M{cx - 8:.1f},{cy + 3:.1f} L{cx + 8:.1f},{cy + 3:.1f} M{cx:.1f},{cy + 3:.1f} L{cx:.1f},{cy + 18:.1f}" stroke="#1f2328" stroke-width="2" fill="none"/>')
    pn.text(114, 2.4, "1000 µF soldered across red and brown", 10, "#1f2328", "start", "bold")
    pn.text(114, -0.4, "(stripe on the brown side)", 10, "#57606a")
    # numbers
    for x, y, n in ((30.5, 44.0, "1"), (48.5, 99.0, "2"), (86.5, 62.5, "3"), (127, 37.5, "4")):
        pn.circle(x, y, 2.4, "#1f2328")
        pn.text(x, y - 1.0, n, 13, "#ffffff", "middle", "bold")
    pn.text(22, 18.2, "feed wires, soldered", 10, "#57606a", "start")
    pn.text(-35, 110, "Red = +5 V   Black = GND", 13, "#1f2328", "start", "bold")
    pn.text(-35, 106.2, "Every pin of the + strip is 5 V,", 11.5, "#57606a")
    pn.text(-35, 103.2, "every pin of the − strip is GND:", 11.5, "#57606a")
    pn.text(-35, 100.2, "plug each wire on any free pin.", 11.5, "#57606a")
    pn.text(-35, 94.5, "Wires join only where there is", 11.5, "#57606a")
    pn.text(-35, 91.5, "a dot. Black wires pass over the", 11.5, "#57606a")
    pn.text(-35, 88.5, "+ rail without touching it.", 11.5, "#57606a")
    pn.text(-35, 82.5, "Dashed red (face board): only", 11.5, RED)
    pn.text(-35, 79.5, "after the VBus test. Until then", 11.5, RED)
    pn.text(-35, 76.5, "it keeps its own USB cable.", 11.5, RED)
    pn.text(106, 110, "1  amp: VIN, GND", 11.5, "#1f2328")
    pn.text(106, 106.6, "2  face board: VBus (diode), GND", 11.5, "#1f2328")
    pn.text(106, 103.2, "3  XIAO: 5V (diode), GND", 11.5, "#1f2328")
    pn.text(106, 99.8, "4  servo: red, brown", 11.5, "#1f2328")


def signal_wires(pn):
    w = 2.6
    # I2S: three jumpers drawn as one thick line
    pn.wire([(XI_X0 + 5 * PITCH, XI_TOP), (XI_X0 + 5 * PITCH, 65), (56, 65), (56, AMP_PY0 + 5 * PITCH), (AMP_PX, AMP_PY0 + 5 * PITCH)], BLUE, 5.5)
    pn.text(72.5, 66.4, "3 jumpers", 10.5, BLUE, "end", "bold")
    pn.text(106, 110, "XIAO D0 → amp BCLK", 11.5, BLUE, "start", "bold")
    pn.text(106, 106.6, "XIAO D1 → amp LRC", 11.5, BLUE, "start", "bold")
    pn.text(106, 103.2, "XIAO D2 → amp DIN", 11.5, BLUE, "start", "bold")
    pn.text(106, 99.8, "XIAO D4 → servo orange", 11.5, BLUE, "start", "bold")
    pn.text(106, 96.4, "XIAO D6 → face board RXD", 11.5, BLUE, "start", "bold")
    pn.text(106, 93.0, "XIAO D7 → face board TXD", 11.5, BLUE, "start", "bold")
    pn.text(106, 89.6, "amp + and − → speaker", 11.5, GREEN, "start", "bold")
    # UART
    pn.wire([(XI_X0, XI_TOP), (XI_X0, 89.5)], BLUE, w)
    pn.wire([(XI_X0, XI_BOT), (XI_X0, 38.5), (72, 38.5), (72, 89.5)], BLUE, w)
    pn.text(80.2, 76, "D6 → RXD", 10, BLUE, "start")
    pn.text(71.0, 82, "D7 → TXD", 10, BLUE, "end")
    # servo signal
    pn.wire([(XI_X0 + 2 * PITCH, XI_TOP), (XI_X0 + 2 * PITCH, 61.5), (101, 61.5), (101, 26), (106, 26)], BLUE, w)
    pn.text(102, 40, "D4 → orange", 10, BLUE, "start")
    # speaker
    pn.wire([(35.6, 53), (-10.5, 53)], GREEN, w)
    pn.wire([(35.6, 47), (-10.5, 47)], GREEN, w)
    pn.text(12, 54.4, "2 speaker wires", 10, GREEN, "middle")
    pn.text(-35, 110, "Blue = signal jumpers", 13, BLUE, "start", "bold")
    pn.text(-35, 106.2, "These do not use the rails:", 11.5, "#57606a")
    pn.text(-35, 103.2, "each goes from one pin straight", 11.5, "#57606a")
    pn.text(-35, 100.2, "to one pin, as on the bench now.", 11.5, "#57606a")
    pn.text(-35, 94.5, "Grey = the power wires of", 11.5, "#8c959f")
    pn.text(-35, 91.5, "picture 1, already in place.", 11.5, "#8c959f")
    pn.text(-35, 85.5, "Read the names printed on your", 11.5, "#57606a")
    pn.text(-35, 82.5, "boards: the pin order of your", 11.5, "#57606a")
    pn.text(-35, 79.5, "amp may differ from the drawing.", 11.5, "#57606a")


def insets(ox, oy):
    """three small explanations, drawn in plain pixels"""
    o = []
    bw, bh, gap = (PW - 2 * 24) / 3, 300, 24

    def box(i, title):
        x = ox + i * (bw + gap)
        o.append(f'<rect x="{x:.1f}" y="{oy:.1f}" width="{bw:.1f}" height="{bh}" rx="10" fill="#ffffff" stroke="#d0d7de"/>')
        o.append(f'<text x="{x + 14:.1f}" y="{oy + 26:.1f}" font-family="{FONT}" font-size="15" font-weight="bold" fill="#1f2328">{title}</text>')
        return x

    def t(x, y, s, size=11.5, fill="#1f2328", anchor="start", weight="normal"):
        o.append(f'<text x="{x:.1f}" y="{y:.1f}" font-family="{FONT}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" font-weight="{weight}">{s}</text>')

    # A: making a strip
    x = box(0, "A  Make a rail strip (two of them)")
    bx, by = x + 70, oy + 130
    o.append(f'<rect x="{bx}" y="{by}" width="230" height="22" fill="#3b4148"/>')
    for k in range(10):
        px = bx + 9 + 23.5 * k
        o.append(f'<rect x="{px:.1f}" y="{by - 52}" width="5" height="52" fill="#e3b341" stroke="#7d5a00" stroke-width="0.6"/>')
        o.append(f'<rect x="{px:.1f}" y="{by + 22}" width="5" height="26" fill="#e3b341" stroke="#7d5a00" stroke-width="0.6"/>')
        o.append(f'<circle cx="{px + 2.5:.1f}" cy="{by + 38}" r="4.2" fill="#aeb6bf" stroke="#6e7781" stroke-width="0.6"/>')
    o.append(f'<path d="M{bx - 4},{by + 38} L{bx + 232},{by + 38}" stroke="#b87333" stroke-width="3.2"/>')
    o.append(f'<path d="M{x + 14},{by + 38} L{bx - 4},{by + 38}" stroke="{RED}" stroke-width="5" stroke-linecap="round"/>')
    t(bx + 115, by - 62, "long pins up: the jumpers plug on here", 11.5, "#1f2328", "middle")
    t(bx + 115, by + 68, "one bare wire soldered along all 10 short pins", 11.5, "#1f2328", "middle")
    t(x + 14, by + 22, "feed wire", 11, RED)
    t(x + 14, oy + 232, "10 pins cut from a header strip. After soldering, the whole", 11.5, "#57606a")
    t(x + 14, oy + 249, "strip is one connection. Keep the solder as narrow as the", 11.5, "#57606a")
    t(x + 14, oy + 266, "black plastic, or it will not slide into the channel.", 11.5, "#57606a")
    t(x + 14, oy + 286, "Feed of the + strip: socket 5V. Of the − strip: socket GND.", 11.5, "#1f2328", "start", "bold")

    # B: the strip in its channel, end view
    x = box(1, "B  The strip in its channel (seen from the end)")
    cx, base_y = x + 120, oy + 232
    o.append(f'<rect x="{cx - 95}" y="{base_y}" width="190" height="30" fill="#e7eaee" stroke="#57606a"/>')            # plate
    o.append(f'<path d="M{cx - 40},{base_y} L{cx - 40},{base_y - 76} L{cx - 9},{base_y - 76} L{cx - 9},{base_y - 72} L{cx - 18},{base_y - 63} L{cx - 18},{base_y} Z" fill="#b6bcc4" stroke="#57606a"/>')
    o.append(f'<path d="M{cx + 40},{base_y} L{cx + 40},{base_y - 76} L{cx + 9},{base_y - 76} L{cx + 9},{base_y - 72} L{cx + 18},{base_y - 63} L{cx + 18},{base_y} Z" fill="#b6bcc4" stroke="#57606a"/>')
    o.append(f'<rect x="{cx - 15}" y="{base_y - 62}" width="30" height="30" fill="#3b4148"/>')                           # header body
    o.append(f'<rect x="{cx - 3.5}" y="{base_y - 134}" width="7" height="72" fill="#e3b341" stroke="#7d5a00" stroke-width="0.6"/>')
    o.append(f'<rect x="{cx - 3.5}" y="{base_y - 32}" width="7" height="30" fill="#e3b341" stroke="#7d5a00" stroke-width="0.6"/>')
    o.append(f'<circle cx="{cx + 7}" cy="{base_y - 12}" r="5" fill="#b87333"/>')                                         # the bridge wire
    o.append(f'<rect x="{cx - 14}" y="{base_y - 170}" width="28" height="70" rx="3" fill="#111827" opacity="0.85"/>')    # jumper housing
    o.append(f'<path d="M{cx},{base_y - 170} L{cx},{base_y - 196}" stroke="{RED}" stroke-width="5" stroke-linecap="round"/>')
    t(cx + 52, base_y - 150, "jumper wire, plugged", 11.5)
    t(cx + 52, base_y - 134, "on from above", 11.5)
    t(cx + 52, base_y - 72, "lips: the strip cannot", 11.5)
    t(cx + 52, base_y - 56, "come out when a", 11.5)
    t(cx + 52, base_y - 40, "jumper is pulled off", 11.5)
    t(cx + 52, base_y - 8, "bridge wire", 11.5, "#8a4b12")
    t(x + 14, oy + 286, "Slide the strip in from the socket side, then tie the feed wires.", 11.5, "#1f2328", "start", "bold")

    # C: tying a board to the grid, side view cut through two holes
    x = box(2, "C  Tie anything to the grid (cut through two holes)")
    px0, py0 = x + 40, oy + 170
    o.append(f'<rect x="{px0}" y="{py0}" width="300" height="34" fill="#e7eaee" stroke="#57606a"/>')
    for hx in (px0 + 55, px0 + 225):
        o.append(f'<rect x="{hx}" y="{py0 - 1}" width="22" height="36" fill="#ffffff" stroke="none"/>')
    o.append(f'<rect x="{px0 + 55}" y="{py0 + 20}" width="192" height="15" fill="#ffffff" stroke="none"/>')              # groove
    o.append(f'<rect x="{px0 + 92}" y="{py0 - 22}" width="118" height="22" fill="#dbeafe" stroke="#1f2328"/>')           # a board
    o.append(f'<path d="M{px0 + 66},{py0 + 28} L{px0 + 66},{py0 - 30} Q{px0 + 66},{py0 - 38} {px0 + 76},{py0 - 38} L{px0 + 226},{py0 - 38} Q{px0 + 236},{py0 - 38} {px0 + 236},{py0 - 30} L{px0 + 236},{py0 + 28} Z" fill="none" stroke="#b08900" stroke-width="5" stroke-linejoin="round"/>')
    t(px0 + 151, py0 - 6, "amp, XIAO, ...", 11, "#1f2328", "middle")
    t(px0 + 151, py0 - 48, "cable tie 2.5 mm", 11.5, "#7d6200", "middle")
    t(px0 + 151, py0 + 52, "groove under the plate: the tie runs in it,", 11.5, "#57606a", "middle")
    t(px0 + 151, py0 + 68, "so the plate still lies flat on the table", 11.5, "#57606a", "middle")
    t(x + 14, oy + 286, "Down one hole, along the groove, up the next hole, over the part.", 11.5, "#1f2328", "start", "bold")
    return o


def main():
    title_h = 96
    pa = Panel(MARGIN, title_h + 44)
    pb = Panel(MARGIN, title_h + 44 + PH + 70)
    base(pa, "1  Power: from the one socket, through the two rails, to everything", "do this first")
    power_wires(pa)
    base(pb, "2  Signals: plain jumpers from pin to pin", "then these")
    power_wires(pb, pale=True)
    signal_wires(pb)
    ins_y = title_h + 44 + 2 * PH + 70 + 30
    height = ins_y + 300 + 36

    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH:.0f}" height="{height:.0f}" viewBox="0 0 {WIDTH:.0f} {height:.0f}">',
           f'<rect width="{WIDTH:.0f}" height="{height:.0f}" fill="#f6f8fa"/>',
           f'<text x="{MARGIN}" y="44" font-family="{FONT}" font-size="25" font-weight="bold" fill="#1f2328">Lumi wiring board v1: where every wire goes</text>',
           f'<text x="{MARGIN}" y="70" font-family="{FONT}" font-size="13.5" fill="#57606a">The plate only holds things. The two strips of header pins are the "breadboard": one strip is +5 V, the other is GND, and everything that needs power plugs onto them.</text>',
           f'<text x="{MARGIN}" y="89" font-family="{FONT}" font-size="13.5" fill="#57606a">No USB-C socket breakout yet? Solder the two feed wires to the XL4015 output (set to 5.1 V) instead. Where the parts lie on the grid is up to you.</text>']
    svg += pa.o + pb.o + insets(MARGIN, ins_y) + ["</svg>"]
    OUT.mkdir(exist_ok=True)
    path = OUT / "wiring_board_v1_wiring.svg"
    path.write_text("\n".join(svg), encoding="utf-8")
    print("wrote", path)
    try:
        import cairosvg
    except ImportError:
        print("no cairosvg: PNG not written (uv run --no-project --with cairosvg pc/draw_wiring_board.py)")
        return
    png = OUT / "wiring_board_v1_wiring.png"
    cairosvg.svg2png(url=str(path), write_to=str(png), scale=1.5)
    print("wrote", png)


if __name__ == "__main__":
    main()
