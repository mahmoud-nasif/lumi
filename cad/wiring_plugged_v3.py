"""3D view of wiring board v3 as it is used (2026-11-25): the case, the male headers, the female jumper ends plugged on (short wire stubs,
nothing routed to the other boards), the two diode plugs, the two supply wires leaving through the side walls, and the bare-wire nodes
inside (hide the lid in the viewer to see them).
    ~/.local/bin/cadgen +0.8.2 run cad/wiring_plugged_v3.py
"""
import math

import build123d as bd
from cadgen import model

import wiring_board_v3 as w

HOUSING, HOUSING_H, STUB = 2.54, 14.0, 9.0
RED, BLACK, DK, SILVER = "#d62828", "#22262b", "#8f1d1d", "#c0c6cc"
SIG_COL = {"D0": "#f4d03f", "D1": "#2e86de", "D2": "#27ae60", "D4": "#e67e22", "D6": "#a569bd", "D7": "#ec7063"}


def seg(p, q, col, label, r):
    d = [q[i] - p[i] for i in range(3)]
    n = math.sqrt(sum(c * c for c in d))
    pl = bd.Plane(origin=tuple((p[i] + q[i]) / 2 for i in range(3)), z_dir=tuple(c / n for c in d))
    s = pl.location * bd.Cylinder(r, n + 2 * r)
    s.label, s.color = label, col
    return s


def wire(points, col, label, r=0.45):
    return [seg(points[i], points[i + 1], col, label, r) for i in range(len(points) - 1)]


def jumper(x, y, col, label, lean=(0.0, 0.0)):
    """female Dupont end on a pin, with a short wire stub (leaning a little so neighbours read apart)"""
    h = w.box_w(x - HOUSING / 2, x + HOUSING / 2, y - HOUSING / 2, y + HOUSING / 2, w.H_LID, w.H_LID + HOUSING_H)
    h.label, h.color = f"{label} (female end)", "#2b2f33"
    top = w.H_LID + HOUSING_H
    return [h] + wire([(x, y, top - 0.5), (x, y, top + 3.0), (x + lean[0], y + lean[1], top + STUB)], col, f"{label} wire")


@model
def wiring_plugged_v3():
    kids = [w.wiring_board_v3().shape]
    C, (r0, r1) = w.COL, w.ROW_P
    top = w.H_LID + HOUSING_H

    # +5V block: amp and servo on the inner row; GND block: amp, XIAO, servo, face
    kids += jumper(C[1], r1, RED, "+5V to amp VIN", (0, 3))
    kids += jumper(C[2], r1, RED, "+5V to servo red", (0, 3))
    kids += jumper(C[5], r0, BLACK, "GND to amp", (0, 3))
    kids += jumper(C[6], r0, BLACK, "GND to XIAO", (2, 3))
    kids += jumper(C[5], r1, BLACK, "GND to servo brown", (0, -3))
    kids += jumper(C[6], r1, BLACK, "GND to face board", (2, -3))
    # OUT columns: the board wire on the inner pin
    kids += jumper(C[0], r1, DK, "FACE out to face VBus", (-2, -3))
    kids += jumper(C[3], r1, DK, "XIAO out to XIAO 5V", (2, -3))

    # diode plugs: 1N5819 with a short female lead on each leg; anode on a +5V outer pin, cathode (band) on the OUT outer pin
    for stage, a_col, k_col, zb in (("FACE", 1, 0, 9.0), ("XIAO", 2, 3, 13.0)):
        ax, kx = C[a_col], C[k_col]
        for x, part in ((ax, "anode"), (kx, "cathode")):
            h = w.box_w(x - HOUSING / 2, x + HOUSING / 2, r0 - HOUSING / 2, r0 + HOUSING / 2, w.H_LID, top)
            h.label, h.color = f"{stage} diode {part} lead (female end)", "#2b2f33"
            kids.append(h)
        xm = (ax + kx) / 2
        sgn = 1.0 if kx > ax else -1.0                                   # +1: cathode to +x
        zc = top + zb
        body = bd.Pos(xm, r0 + 1.5, zc) * bd.Rot(0, 90, 0) * bd.Cylinder(1.35, 5.2)
        body.label, body.color = f"1N5819 {stage}", "#1f2328"
        band = bd.Pos(xm + sgn * (2.6 - 0.45), r0 + 1.5, zc) * bd.Rot(0, 90, 0) * bd.Cylinder(1.37, 0.9)
        band.label, band.color = f"1N5819 {stage} cathode band", "#d9dde2"
        kids += [body, band]
        a_end, k_end = (xm - sgn * 2.6, r0 + 1.5, zc), (xm + sgn * 2.6, r0 + 1.5, zc)
        kids += wire([(ax, r0, top - 0.5), (ax, r0, top + 3.0), (a_end[0] - sgn * 1.2, a_end[1], zc), a_end], RED, f"{stage} diode anode lead")
        kids += wire([(kx, r0, top - 0.5), (kx, r0, top + 3.0), (k_end[0] + sgn * 1.2, k_end[1], zc), k_end], DK, f"{stage} diode cathode lead")

    # signals: outer row from the XIAO, inner row to the device
    for c, name in zip(w.SIG_COLS, w.SIG_NAMES):
        kids += jumper(C[c], w.ROW_S[0], SIG_COL[name], f"{name} from XIAO", (0, -3))
        kids += jumper(C[c], w.ROW_S[1], SIG_COL[name], f"{name} to device", (0, 3))

    # bare-wire nodes inside (along the tail tips)
    zt = w.SEAT - w.TAIL + 0.35
    for c, name in zip(w.SIG_COLS, w.SIG_NAMES):
        kids += wire([(C[c], w.ROW_S[0], zt), (C[c], w.ROW_S[1], zt)], SILVER, f"{name} bare link", 0.3)
    for net, c in w.OUTS.items():
        kids += wire([(C[c], r0, zt), (C[c], r1, zt)], SILVER, f"{net} bare link", 0.3)
    for net, (ca, cb) in w.BLOCKS.items():
        kids += wire([(C[ca], r0, zt), (C[cb], r0, zt), (C[cb], r1, zt), (C[ca], r1, zt), (C[ca], r0, zt)], SILVER, f"{net} bare loop", 0.3)

    # supply wires, soldered to the node, out through the side walls, then up
    xp = w.IN_X["p5v"]
    zf = w.FLOOR + 0.8
    kids += wire([(xp, r1, zt), (xp, w.SUP_Y_P5V, zf), (w.X0 - 5.0, w.SUP_Y_P5V, zf), (w.X0 - 5.0, w.SUP_Y_P5V, 18.0)], RED, "USB-C VBUS supply (soldered)", 0.6)
    xg = C[w.BLOCKS["gnd"][-1]]
    kids += wire([(xg, w.SUP_Y_GND, zt), (w.X1 + 5.0, w.SUP_Y_GND, zf), (w.X1 + 5.0, w.SUP_Y_GND, 18.0)], BLACK, "USB-C GND supply (soldered)", 0.6)
    return bd.Compound(children=kids)


if __name__ == "__main__":
    wiring_plugged_v3()
