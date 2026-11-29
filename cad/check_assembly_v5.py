"""Assembly-path check for head_v5: every joint is put together along its real path, in the build order, and the overlap
with everything already in place is reported. A short overlap near the end of a snap path is the click (expected).
Run under a memory cap (sections with SEC, e.g. SEC=12):
    SEC=1 systemd-run --user --scope -E SEC=1 -p MemoryMax=4000M -p MemorySwapMax=0 ~/.local/bin/cadgen +0.8.2 run cad/check_assembly_v5.py
  1 deck module up through the bottom opening (bayonet), turn back (detent click), set down on the fins
  2 camera pod: docking stroke along the lens axis (click), and the path from the bottom opening to the dock
  3 floor with USB-C breakout and cartridge: straight up (snap, key post into the deck)
  4 head down onto the adapter (cone seat, click arms)
  5 XIAO stack into the pod from the -y end (spring bar on the heat sink)
  6 bench stand against the whole interior
"""
import math
import os
import time

import build123d as bd
from cadgen.geometry import closest_points, overlap_volume as _ov

import head_v4 as v4
import head_v5 as v

T0 = time.time()
SEC = os.environ.get("SEC", "123456")


def say(*a):
    print(f"[{time.time() - T0:5.1f}s]", *a, flush=True)


def ov(a, b):
    try:
        return _ov(a, b)
    except Exception:
        return float("nan")


def gap(a, b):
    try:
        return closest_points(a, b).distance
    except Exception:
        return float("nan")


def named(shape, name):
    shape.label = name
    return shape


def worst(movers, fixed):
    w, who = 0.0, ""
    for m in movers:
        for n, f in fixed.items():
            o = ov(m, f)
            if o > w + 1e-6:
                w, who = o, f"{m.label} / {n}"
    return w, who


def moved(shapes, loc):
    out = []
    for s in shapes:
        q = loc * s
        q.label = s.label
        out.append(q)
    return out


shell = v.body5_shell().shape
deck, tower, adapter = v.body5_deck().shape, v.body5_tower().shape, v.head5_adapter().shape
pod, lock, floor, pusb = v.body5_pod().shape, v.body5_lock().shape, v.body5_floor().shape, v.port5_usbc().shape
S = {s.label: s for s in v.sg90_real5()}
E = {e.label: e for e in v.env5_parts() if not e.label.startswith("ESP32")}
n = v4.normal_out(v4.CAM_Z)
N3 = (n[0], 0.0, n[1])                       # outward lens axis (world)

deck_mod = [named(deck, "deck"), named(tower, "tower"), named(adapter, "adapter"), named(S["env_sg90_body"], "sg90"),
            named(S["env_sg90_horn"], "horn"), named(E["env_amp_3006"], "amp"), named(E["env_wiring_board"], "wiring board")]
# pod path (x back, z down) from 4.5 mm back along the lens axis: down 8 mm, then diagonally back and down to the opening
PATH2 = [(0, -4), (0, -8), (-2, -10.5), (-4, -13), (-6, -15.5), (-8, -18), (-10, -21), (-12, -24), (-14, -28), (-14, -34), (-14, -42)]
pod_mod = [named(pod, "pod"), named(lock, "lock"), named(E["env_xiao_stack"], "xiao"), named(E["env_heatsink"], "heatsink"), named(E["env_xiao_headers"], "headers")]

if "1" in SEC:
    say("--- 1. deck module: up through the opening turned -BAYO (notches over the fins), turn back 0.5 above the seat, set down")
    for dz in (-45, -35, -25, -15, -8, -3, -1, 0.5):
        w, who = worst(moved(deck_mod, bd.Pos(0, 0, dz) * bd.Rot(0, 0, -v4.BAYO)), {"shell": shell})
        say(f"  rise dz {dz:6.1f}: worst overlap {w:7.3f} {who}")
    for ang in (-25, -20, -15, -10, -6, -4, -2, 0):
        w, who = worst(moved(deck_mod, bd.Pos(0, 0, 0.5) * bd.Rot(0, 0, ang)), {"shell": shell})
        say(f"  turn to {ang:4d} deg at dz 0.5: worst overlap {w:7.3f} {who}   (a small deck/shell overlap near 0 = the detent bump on a fin tooth)")
    say(f"  set down: deck/shell overlap {ov(deck, shell):.3f}   adapter/shell gap {gap(adapter, shell):.3f}")

if "2" in SEC:
    say("--- 2a. camera pod: docking stroke along the lens axis (catches pass the lip = click)")
    fixed = {"shell": shell}
    for d in (0.0, 0.3, 0.8, 1.3, 1.8, 2.5, 3.0, 3.6, 4.5):
        loc = bd.Pos(-N3[0] * d, 0, -N3[2] * d)
        w, who = worst(moved(pod_mod, loc), fixed)
        say(f"  {d:4.1f} mm back along the axis: worst overlap {w:7.3f} {who}")
    say("--- 2b. path: from 4.5 mm back along the axis, straight down, then out through the bottom opening (deck module in place)")
    fixed2 = {"shell": shell, "deck": deck, "tower": tower, "sg90": S["env_sg90_body"], "amp": E["env_amp_3006"], "wiring": E["env_wiring_board"]}
    p0 = (-N3[0] * 4.5, -N3[2] * 4.5)
    for dx, dz in PATH2:
        loc = bd.Pos(p0[0] + dx, 0, p0[1] + dz)
        w, who = worst(moved(pod_mod, loc), fixed2)
        lo = min((loc * s).bounding_box().min.Z for s in pod_mod)
        say(f"  back {-dx:4.1f}, down {-dz:4.1f}: worst overlap {w:7.3f} {who:20s} lowest z {lo:6.1f}")

if "3" in SEC:
    say("--- 3. floor group straight up (key post into the deck's notch at 100 deg)")
    grp = [named(floor, "floor"),
           named(E["env_usbc_4090"], "usb-c board"), named(pusb, "cartridge")]
    fixed = {"shell": shell, "deck": deck, "pod": pod, "sg90": S["env_sg90_body"], "amp": E["env_amp_3006"], "wiring": E["env_wiring_board"],
             "xiao": E["env_xiao_stack"], "heatsink": E["env_heatsink"], "headers": E["env_xiao_headers"], "tail": v.body5_tail().shape}
    for dz in (-40, -30, -20, -10, -5, -2, -1, 0):
        w, who = worst(moved(grp, bd.Pos(0, 0, dz)), fixed)
        say(f"  floor dz {dz:4d}: worst overlap {w:7.3f} {who}   (dz -1..0: snap bumps passing the lip)")

if "4" in SEC:
    say("--- 4. head down onto the adapter")
    front, cap, plate = v.head5_front().shape, v.head5_cap().shape, v.head5_plate().shape
    for dz in (12, 8, 5, 4, 3, 2, 1.5, 1, 0.5, 0):
        hd = moved([named(front, "front"), named(cap, "cap"), named(plate, "plate")], bd.Pos(0, 0, dz))
        w, who = worst(hd, {"adapter": adapter, "shell": shell})
        say(f"  head {dz:4.1f} mm above its seat: worst overlap {w:7.3f} {who}   (catches passing the foot window = click)")

if "5" in SEC:
    say("--- 5. XIAO stack slides into the pod from the -y end")
    st = [named(E["env_xiao_stack"], "xiao"), named(E["env_heatsink"], "heatsink"), named(E["env_xiao_headers"], "headers")]
    for dy in (40, 30, 25, 20, 15, 10, 5, 2, 0):
        w, who = worst(moved(st, bd.Pos(0, -dy, 0)), {"pod": pod})
        say(f"  {dy:4.1f} mm short of home: worst overlap {w:7.3f} {who}   (the side crush bumps on the board's edges, 0.1 mm each)")

if "6" in SEC:
    say("--- 6. bench stand against the interior (must be 0)")
    stand = v.bench5_stand().shape
    for nme, f in [("floor", floor), ("deck", deck), ("pod", pod), ("tower", tower), ("adapter", adapter), ("cartridge", pusb)] + \
            list(E.items()) + list(S.items()):
        o = ov(stand, f)
        if o > 1e-4 or nme in ("floor", "deck", "pod"):
            say(f"  stand vs {nme:26s} overlap {o:7.3f}  gap {gap(stand, f):6.2f}")
say("done")
