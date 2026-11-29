"""3D picture of the finished wiring of board v3 (2026-11-24): the case with every Dupont end plugged on, every wire coloured by job, and stand-ins for
what the wires go to. A VISUALISATION: the real parts are the board (wiring_board_v3.py) and the SG90 envelope; the other boards are boxes whose
positions are chosen to make the wires readable, not their place in the robot, and the wire routes are schematic (layered heights, no bend radius check).
    ~/.local/bin/cadgen +0.8.2 run cad/wiring_final_v3.py
Model frame = wiring_board_v3 frame (tray floor z 0; deck underside z 32). Wires run between z 24 and 31, under the deck.
"""
import math

import build123d as bd
from cadgen import model

import wiring_board_v3 as w

R_WIRE = 0.45
HOUSING = 2.54
HOUSING_H = 14.0
Z_TOP = w.H_LID + HOUSING_H - 0.5                     # where the wire leaves the Dupont housing

RED, BLACK, DK_RED = "#d62828", "#22262b", "#8f1d1d"
SIG_COL = {"D0": "#f4d03f", "D1": "#2e86de", "D2": "#27ae60", "D4": "#e67e22", "D6": "#a569bd", "D7": "#ec7063"}


def seg(p, q, col, label, r=R_WIRE):
    d = [q[i] - p[i] for i in range(3)]
    n = math.sqrt(sum(c * c for c in d))
    if n < 1e-6:
        return None
    mid = [(p[i] + q[i]) / 2 for i in range(3)]
    pl = bd.Plane(origin=tuple(mid), z_dir=tuple(c / n for c in d))
    s = pl.location * bd.Cylinder(r, n + 2 * r)       # overlaps the next segment at the bend
    s.label, s.color = label, col
    return s


def wire(points, col, label):
    return [x for x in (seg(points[i], points[i + 1], col, f"{label}") for i in range(len(points) - 1)) if x is not None]


def housing(x, y, col, label):
    h = w.box_w(x - HOUSING / 2, x + HOUSING / 2, y - HOUSING / 2, y + HOUSING / 2, w.H_LID, w.H_LID + HOUSING_H)
    h.label, h.color = label, col
    return h


def device(name, x0, x1, y0, y1, z0, z1, col):
    d = w.box_w(x0, x1, y0, y1, z0, z1)
    d.label, d.color = name, col
    return d


def pad(x, y, z, col, label):
    p = w.box_w(x - 0.6, x + 0.6, y - 0.6, y + 0.6, z, z + 1.2)
    p.label, p.color = label, col
    return p


@model
def wiring_final_v3():
    board = w.wiring_board_v3().shape
    kids = [board]
    COLP = w.COL
    zr = [24.0]                                       # next routing height; each wire gets its own level

    def route(start, end_xy_z, col, label, via=None):
        z = zr[0]
        zr[0] += 0.27
        pts = [start, (start[0], start[1], z)]
        if via:
            pts += [(vx, vy, z) for vx, vy in via]
        pts += [(end_xy_z[0], end_xy_z[1], z), end_xy_z]
        kids.extend(wire(pts, col, label))

    # ---- what the wires go to (stand-ins) ---------------------------------------------------------------------------------------
    usb = device("USB-C breakout 4090 (stand-in)", -19.0, -1.0, 45.0, 61.0, 0.0, 6.0, "#2f6f5e")
    amp = device("amp 3006 (stand-in)", -62.0, -40.0, 12.0, 34.0, 0.0, 4.0, "#3b5b92")
    xiao = device("XIAO ESP32-S3 (stand-in)", -19.0, -1.0, -62.0, -44.0, 0.0, 4.0, "#7a5230")
    face = device("face board (stand-in)", 30.0, 62.0, -48.0, -16.0, 0.0, 3.0, "#444b55")
    servo = device("SG90_envelope", -16.4, 6.1, -6.2, 6.2, 16.75, 32.0, "#4d8fd6")
    for d in (usb, amp, xiao, face):
        kids.append(d)
    servo.color = "#4d8fd6"
    kids.append(servo)

    # pad rows on the stand-ins: (name, x, y, z)
    usb_p = {"VBUS": (-13.0, 46.0, 6.0), "GND": (-7.0, 46.0, 6.0)}
    amp_p = {"VIN": (-43.0, 16.0, 4.0), "GND": (-43.0, 20.0, 4.0), "BCLK": (-43.0, 24.0, 4.0), "LRC": (-43.0, 27.0, 4.0), "DIN": (-43.0, 30.0, 4.0)}
    xiao_p = {k: (-17.0 + i * 2.54, -45.0, 4.0) for i, k in enumerate(("D0", "D1", "D2", "D4", "D6", "D7", "5V", "GND"))}
    face_p = {"VBUS": (31.0, -20.0, 3.0), "GND": (31.0, -24.0, 3.0), "RXD": (31.0, -28.0, 3.0), "TXD": (31.0, -32.0, 3.0)}
    servo_p = {"red": (8.0, 1.6, 22.0), "brown": (8.0, 0.0, 22.0), "orange": (8.0, -1.6, 22.0)}
    for dct, col in ((usb_p, "#e3b341"), (amp_p, "#e3b341"), (xiao_p, "#e3b341"), (face_p, "#e3b341")):
        for k, (x, y, z) in dct.items():
            kids.append(pad(x, y, z, col, f"pad {k}"))

    # ---- power rows, left to right: OUT-FACE | +5V | +5V | OUT-XIAO | empty | GND | GND --------------------------------------------
    C = w.COL
    r0, r1 = w.ROW_P
    p5 = {"amp": (C[1], r1), "servo": (C[2], r1)}
    gn = {"amp": (C[5], r0), "XIAO": (C[6], r0), "servo": (C[5], r1), "face": (C[6], r1)}
    for k, (x, y) in p5.items():
        kids.append(housing(x, y, "#a61e1e", f"Dupont +5V {k}"))
    for k, (x, y) in gn.items():
        kids.append(housing(x, y, "#2b2f33", f"Dupont GND {k}"))
    # supply: soldered to a tail under the lid, comes up through the lid hole
    for net, col, tgt, label in (("p5v", RED, usb_p["VBUS"], "+5V supply from USB-C VBUS (soldered)"), ("gnd", BLACK, usb_p["GND"], "GND supply from USB-C (soldered)")):
        ix = w.IN_X[net]
        z = zr[0]
        zr[0] += 0.27
        kids.extend(wire([(ix, w.ROW_P[1] - 0.3, w.FLOOR + 1.0), (ix, w.IN_Y, w.FLOOR + 1.0), (ix, w.IN_Y, z), (tgt[0], tgt[1], z), (tgt[0], tgt[1], tgt[2] + 1.0)], col, label))
    route((*p5["amp"], Z_TOP), (*amp_p["VIN"][:2], amp_p["VIN"][2] + 1.0), RED, "+5V to amp VIN")
    route((*p5["servo"], Z_TOP), servo_p["red"], RED, "+5V to servo red")
    route((*gn["amp"], Z_TOP), (*amp_p["GND"][:2], amp_p["GND"][2] + 1.0), BLACK, "GND to amp")
    route((*gn["servo"], Z_TOP), servo_p["brown"], BLACK, "GND to servo brown")
    route((*gn["XIAO"], Z_TOP), (*xiao_p["GND"][:2], xiao_p["GND"][2] + 1.0), BLACK, "GND to XIAO")
    route((*gn["face"], Z_TOP), (*face_p["GND"][:2], face_p["GND"][2] + 1.0), BLACK, "GND to face board")

    # ---- the two diode stages: +5V pin (outer row) -> 1N5819 -> OUT column outer pin; the board wire plugs on the OUT inner pin ------
    HT = w.H_LID + HOUSING_H
    for stage, a_col, out_col, tgt, label in (("FACE", 1, w.OUTS["out_face"], face_p["VBUS"], "5V out FACE column to face VBus"),
                                              ("XIAO", 2, w.OUTS["out_xiao"], xiao_p["5V"], "5V out XIAO column to XIAO 5V")):
        ax, kx = C[a_col], C[out_col]
        kids.append(housing(ax, r0, "#a61e1e", f"Dupont {stage} diode anode (on +5V)"))
        kids.append(housing(kx, r0, "#8f1d1d", f"Dupont {stage} diode cathode (on OUT)"))
        kids.append(housing(kx, r1, "#8f1d1d", f"Dupont {stage} wire to the board (on OUT)"))
        body = bd.Pos(kx, r0, HT + 1.0 + 2.6) * bd.Cylinder(1.35, 5.2)                  # body stands over the cathode pin, band at the bottom
        body.label, body.color = f"1N5819 {stage}", "#1f2328"
        band = bd.Pos(kx, r0, HT + 1.0 + 0.45) * bd.Cylinder(1.37, 0.9)
        band.label, band.color = f"1N5819 {stage} cathode band", "#d9dde2"
        kids += [body, band]
        kids += wire([(kx, r0, HT - 2.0), (kx, r0, HT + 1.0)], "#c0c6cc", f"{stage} diode cathode lead")
        kids += wire([(kx, r0, HT + 6.2), (kx, r0, HT + 7.2), (ax, r0, HT + 7.2), (ax, r0, HT - 2.0)], "#c0c6cc", f"{stage} diode anode lead")
        route((kx, r1, Z_TOP), (tgt[0], tgt[1], tgt[2] + 1.0), DK_RED, label)

    # ---- signals: outer row (XIAO side) -> XIAO pin, inner row -> device -------------------------------------------------------------
    dev = {"D0": amp_p["BCLK"], "D1": amp_p["LRC"], "D2": amp_p["DIN"], "D4": servo_p["orange"], "D6": face_p["RXD"], "D7": face_p["TXD"]}
    for c, name in zip(w.SIG_COLS, w.SIG_NAMES):
        col = SIG_COL[name]
        xo, yo = w.COL[c], w.ROW_S[0]
        xi, yi = w.COL[c], w.ROW_S[1]
        kids.append(housing(xo, yo, col, f"Dupont {name} XIAO side"))
        kids.append(housing(xi, yi, col, f"Dupont {name} device side"))
        tx = xiao_p[name]
        route((xo, yo, Z_TOP), (tx[0], tx[1], tx[2] + 1.0), col, f"{name} board outer row to XIAO {name}")
        t = dev[name]
        route((xi, yi, Z_TOP), (t[0], t[1], t[2] + (0.0 if name == "D4" else 1.0)), col, f"{name} inner row to device")
    return bd.Compound(children=kids)


if __name__ == "__main__":
    wiring_final_v3()
