"""Fit check for cad/wiring_board_v3.py (no steel strip, 2026-11-25).
    ~/.local/bin/cadgen +0.8.2 run cad/check_wiring_board_v3.py
Checks: header bodies, pins and tails clear of base and lid; every pin passes its lid hole; the lid clamps the header bodies and every
body rests on a ledge; each node (signal column, OUT column, +5V block, GND block) is its own closed slot with a bare-wire envelope free and
1.2 mm walls to its neighbours; the two supply wires have a free path from their node out through the side wall; Dupont housings and the
standing room stay clear of the servo. The tray side of the supply exits is checked by cad/check_wiring_tray_v3.py (trimesh, run with uv).
"""
import build123d as bd

import wiring_board_v3 as w


def vol(a, b):
    c = a & b
    return 0.0 if c is None else sum(s.volume for s in c.solids())


if __name__ == "__main__":
    base, lid = w.base_body(), w.lid_body()
    ok = True

    def report(name, passed, text):
        global ok
        ok = ok and passed
        print(("PASS  " if passed else "FAIL  ") + name + "  - " + text, flush=True)

    def solid(x0, x1, y0, y1, z0, z1):
        b = w.box_w(x0, x1, y0, y1, z0, z1)
        return vol(base, b) / b.volume

    def free(x0, x1, y0, y1, z0, z1):
        return vol(base, w.box_w(x0, x1, y0, y1, z0, z1)) < 0.01

    # 1. headers: body, pin, tail (+0.3 for solder) clear of base and lid; every pin through its lid hole
    worst = 0.0
    for x, y, net in w.pins():
        body = w.box_w(x - w.P / 2, x + w.P / 2, y - w.P / 2, y + w.P / 2, w.SEAT, w.SEAT + w.BODY_H)
        pin = w.box_w(x - 0.32, x + 0.32, y - 0.32, y + 0.32, w.SEAT - w.TAIL - 0.3, w.SEAT + w.BODY_H + w.PIN_UP)
        worst = max(worst, vol(base, body) + vol(lid, body) + vol(base, pin) + vol(lid, pin))
    report("headers, pins, tails and solder against base + lid", worst < 0.01, f"worst overlap {worst:.3f} mm3 over {len(w.pins())} pins")

    # 2. every header body rests on a ledge (base material in the 0.05 mm under it) and the lid sits on every body top
    min_rest, min_clamp = 1e9, 1e9
    for x, y, net in w.pins():
        rest = w.box_w(x - w.P / 2, x + w.P / 2, y - w.P / 2, y + w.P / 2, w.SEAT - 0.05, w.SEAT)
        clamp = w.box_w(x - w.P / 2, x + w.P / 2, y - w.P / 2, y + w.P / 2, w.H_BASE, w.H_BASE + 0.05)
        min_rest, min_clamp = min(min_rest, vol(base, rest)), min(min_clamp, vol(lid, clamp))
    report("every header body rests on a ledge", min_rest > 0.02, f"smallest support band {min_rest:.3f} mm3 (0.05 mm thick)")
    report("the lid sits on every header body", min_clamp > 0.02, f"smallest clamp band {min_clamp:.3f} mm3")

    # 3. nodes: bare-wire envelope free in each slot; 1.2 mm solid walls between neighbouring nodes (below the bodies)
    nodes = {name: (c, c) for c, name in zip(w.SIG_COLS, w.SIG_NAMES)}
    sig_ok = True
    for c, name in zip(w.SIG_COLS, w.SIG_NAMES):
        x = w.COL[c]
        sig_ok = sig_ok and free(x - 0.6, x + 0.6, w.ROW_S[0] - 0.6, w.ROW_S[1] + 0.6, w.FLOOR + 0.3, w.SEAT - 0.3)
    for i in range(1, len(w.SIG_COLS)):
        xr = (w.COL[w.SIG_COLS[i - 1]] + w.COL[w.SIG_COLS[i]]) / 2
        sig_ok = sig_ok and solid(xr - 0.59, xr + 0.59, w.ROW_S[0] - 0.6, w.ROW_S[1] + 0.6, w.FLOOR, w.SEAT) > 0.999
    report("signal columns: wire envelope free, 1.2 mm ribs between", sig_ok, f"{len(w.SIG_COLS)} columns")
    power = [(net, cols[0], cols[-1]) for net, cols in w.BLOCKS.items()] + [(net, c, c) for net, c in w.OUTS.items()]
    power.sort(key=lambda t: t[1])
    pw_ok, txt = True, []
    for net, c0, c1 in power:
        env = free(w.COL[c0] - 0.6, w.COL[c1] + 0.6, w.ROW_P[1] - 0.6, w.ROW_P[0] + 0.6, w.FLOOR + 0.3, w.SEAT - 0.3)
        pw_ok = pw_ok and env
        txt.append(f"{net} {'free' if env else 'BLOCKED'}")
    for (n0, a0, a1), (n1, b0, b1) in zip(power, power[1:]):
        xa, xb = w.COL[a1] + w.SLOT_W / 2, w.COL[b0] - w.SLOT_W / 2
        f = solid(xa + 0.01, xb - 0.01, w.ROW_P[1] - 0.67, w.ROW_P[0] + 0.67, w.FLOOR, w.SEAT)
        pw_ok = pw_ok and f > 0.999 and xb - xa >= 1.19
        txt.append(f"wall {n0}|{n1} {xb - xa:.2f} mm {f:.2f} solid")
    report("power nodes: one closed slot each, walls between", pw_ok, "; ".join(txt))

    # 4. supply wires: Ø1.2 envelope from the node out through the side wall
    xp = w.IN_X["p5v"]
    p5_path = [(xp - 0.6, xp + 0.6, w.SUP_Y_P5V, w.ROW_P[1] - 0.2), (w.X0 - 0.5, xp + 0.6, w.SUP_Y_P5V - 0.6, w.SUP_Y_P5V + 0.6)]
    gx = w.COL[w.BLOCKS["gnd"][-1]]
    gnd_path = [(gx, w.X1 + 0.5, w.SUP_Y_GND - 0.6, w.SUP_Y_GND + 0.6)]
    sp_ok = all(free(x0, x1, y0, y1, w.FLOOR + 0.1, w.FLOOR + 1.3) for x0, x1, y0, y1 in p5_path + gnd_path)
    # the +5V channel must not open into the OUT-FACE slot (another node)
    c0 = w.COL[w.OUTS["out_face"]]
    sep = solid(c0 - 0.67, c0 + 0.67, w.SUP_Y_P5V + w.CH_W / 2 + 0.01, w.ROW_P[1] - 0.68, w.FLOOR, w.SEAT)
    report("supply wires: free path out of the side walls (+5V back, GND front)", sp_ok and sep > 0.999,
           f"+5V channel along y {w.SUP_Y_P5V}, GND at y {w.SUP_Y_GND:.2f}; wall to OUT-FACE {sep:.2f} solid")

    # 5. servo and deck
    serv = w.box_w(-16.4, 6.1, -6.2, 6.2, 19.75 - 3.0, 40.0)
    hits = [(x, y) for x, y, _ in w.pins() if vol(w.box_w(x - 1.27, x + 1.27, y - 1.27, y + 1.27, w.H_LID, w.H_LID + 14.0), serv) > 0.0]
    report("plugged Dupont housings clear of the servo", not hits, f"{len(hits)} collide")
    top = max(b.bounding_box().max.Z for b in (base, lid)) + 3.0
    report("case + screw heads under the servo", top + 3.0 < 19.75, f"top {top:.2f} + head 3.0 vs servo bottom 19.75 (world z)")
    print("ALL PASS" if ok else "SOME FAILED", flush=True)
