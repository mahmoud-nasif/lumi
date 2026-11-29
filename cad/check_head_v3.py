"""Check for head_v3: the v3 parts and the carrier board (the v2 chassis/clamps are gone). Run from the repo root under a cap:
    systemd-run --user --scope -p MemoryMax=4G -p MemorySwapMax=0 ~/.local/bin/cadgen +0.8.2 run cad/check_head_v3.py
No .located() on the assembly. The vendor display board is only tested where the carrier can touch it (prefiltered).
"""
import itertools
import math
import time

import build123d as bd
from cadgen.geometry import closest_points, overlap_volume

import head_v2 as h
import head_v3 as v

T0 = time.time()


def say(*a):
    print(f"[{time.time() - T0:5.1f}s]", *a, flush=True)


def world_parts(node, parent=None):
    here = (bd.Location() if parent is None else parent) * node.location
    if node.children:
        for c in node.children:
            yield from world_parts(c, here)
    else:
        yield node.located(here)


CT, ST = math.cos(math.radians(h.TILT)), math.sin(math.radians(h.TILT))


def to_face(x, y, z):
    return (x * CT + z * ST, y, -x * ST + z * CT)


def aabb_face(p):
    b = p.bounding_box()
    c = [to_face(x, y, z) for x in (b.min.X, b.max.X) for y in (b.min.Y, b.max.Y) for z in (b.min.Z, b.max.Z)]
    return [(min(q[i] for q in c), max(q[i] for q in c)) for i in range(3)]


def hit(a, b, pad=0.0):
    return all(a[i][0] <= b[i][1] + pad and b[i][0] <= a[i][1] + pad for i in range(3))


front = v.head3_front().shape
rear = v.head3_rear().shape
carrier = v.head3_carrier().shape
spkc = v.head3_spk_clamp().shape
ear = v.head3_ear_outer().shape
inner = v.head3_ear_inner().shape
teeth = v.head3_teeth().shape
cheek = v.head3_cheek().shape
crown = v.head3_crown().shape
adapter = v.head3_adapter_sg90().shape
cup = v.head3_base_cup_sg90().shape
bplate = v.head3_base_plate_sg90().shape
sp = {x.label: x for x in v.servo_parts("sg90")}
servo = sp["env_sg90_body"]
horn = sp["env_sg90_horn"]
ear_r = v.mirrored(ear, "ear_R")
envs = {e.label: e for e in v.env_parts()}

say("--- 1. volumes (sanity: one solid, plausible)")
ana_ear = math.pi * v.EAR_A * v.EAR_B * v.EAR_T
for name, s, lo, hi in (("ear_outer", ear, 0.55 * ana_ear, 1.0 * ana_ear), ("ear_inner", inner, 500, 2000),
                        ("teeth", teeth, 300, 800), ("cheek", cheek, 800, 6000), ("crown", crown, 200, 2500),
                        ("adapter", adapter, 3000, 7500), ("base_cup", cup, 20000, 80000), ("base_plate", bplate, 15000, 25000),
                        ("front", front, 3.0e4, 2.5e5), ("rear", rear, 1.5e4, 1.2e5), ("carrier", carrier, 2.0e4, 6.0e4),
                        ("spk_clamp", spkc, 500, 6000)):
    n = len(s.solids())
    ok = lo <= s.volume <= hi and n == 1
    say(f"{name:11s} volume {s.volume:10.1f} mm3  solids {n}  {'ok' if ok else 'CHECK'}")

say("--- 2. overlaps that must be 0")
pairs = [("ear/front", ear, front), ("ear_R/front", ear_r, front), ("ear/inlay", ear, inner), ("teeth/front", teeth, front),
         ("cheek/front", cheek, front), ("crown/front", crown, front), ("ear/ear_R", ear, ear_r),
         ("adapter/front", adapter, front), ("adapter/horn", adapter, horn), ("cup/servo", cup, servo), ("cup/plate", cup, bplate),
         ("adapter/servo", adapter, servo), ("carrier/front", carrier, front), ("carrier/rear", carrier, rear),
         ("spk_clamp/rear", spkc, rear), ("spk_clamp/carrier", spkc, carrier)]
for n, a, b in pairs:
    say(f"{n:18s} overlap {overlap_volume(a, b):.3f} mm3")

say("--- 3. electronics against the printed parts (overlap mm3 / closest distance mm)")
for name, e in envs.items():
    row = [f"{name:20s}"]
    for pn, p in (("carrier", carrier), ("rear", rear), ("front", front), ("spk_clamp", spkc)):
        row.append(f"{pn} {overlap_volume(e, p):.2f}/{closest_points(e, p).distance:.1f}")
    say("  ".join(row))

say("--- 4. electronics against each other (overlap)")
for (na, a), (nb, b) in itertools.combinations(envs.items(), 2):
    ov = overlap_volume(a, b)
    if ov > 0:
        say(f"OVERLAP {na} / {nb}: {ov:.3f}")
say("(only overlaps are listed; the speaker/LED-ring stack is meant to touch)")

say("--- 5. display board (vendor STEP) against the carrier front side (prefiltered)")
xw, xh = v.XIAO_W / 2 + 0.3, v.XIAO_H / 2 + 0.3
boxes = [[(h.STANDOFF_END_U - 4.5, h.STANDOFF_END_U + 0.2), (y - 3, y + 3), (vv - 3, vv + 3)] for y, vv in h.post_points()]
boxes.append([(v.CAR_FRONT - 0.5, v.XIAO_FRONT), (v.XIAO_YC - xw - 1.7, v.XIAO_YC + xw + 4.7), (v.V_CAM - xh - 1.7, v.V_CAM + xh + 1.7)])
cand = n = 0
worst = 0.0
for leaf in world_parts(h.board_vendor()):
    n += 1
    bb = aabb_face(leaf)
    if any(hit(bb, b) for b in boxes):
        cand += 1
        try:
            worst = max(worst, overlap_volume(leaf, carrier))
        except Exception as ex:
            say("   boolean failed on a leaf:", ex)
say(f"board leaves {n}, tested against carrier {cand}, largest overlap {worst:.3f} mm3 (posts touch the standoffs: end plane exact)")

say("--- 6. ear pegs against the carrier and electronics")
say("ear vs carrier distance", round(closest_points(ear, carrier).distance, 1), "mm; ear vs rear lid", round(closest_points(ear, rear).distance, 1))
for name, e in envs.items():
    d = closest_points(ear, e).distance
    if d < 15:
        say(f"ear vs {name} distance {d:.1f} mm")

say("--- 7. other clearances")
say("ear base to crown tuft distance", round(closest_points(ear, crown).distance, 2))
say("base cup top to the head (gap, mm)", round(closest_points(cup, front).distance, 2))

say("--- 7b. antenna mount on the rear lid")
ant_thread = v.ant_loc() * (bd.Pos(0, 0, -1) * bd.Cylinder(3.0, 8.0))
say("lid solids", len(rear.solids()), "; Ø6.0 SMA thread through the hole, overlap with the lid:", round(overlap_volume(ant_thread, rear), 3))
rod = v.ant_env()
for nm, sh in (("front shell", front), ("ear", ear), ("crown", crown), ("cheek", cheek)):
    say(f"antenna rod to {nm}: {closest_points(rod, sh).distance:.1f} mm")

say("--- 8. print plates fit the A1 bed (256 mm) and parts do not overlap each other")
plates = [v.plate_0_grey_test_face, v.plate_1_grey_front, v.plate_2_grey_lid_carrier, v.plate_3_grey_base_sg90, v.plate_3_grey_base_gh37d,
          v.plate_4_white, v.plate_5_pink]
for fn in plates:
    c = fn().shape
    boxes = [(k.label, k.bounding_box()) for k in c.children]
    ok = all(0 <= b.min.X and b.max.X <= v.BED and 0 <= b.min.Y and b.max.Y <= v.BED and b.min.Z > -1e-6 and b.max.Z <= v.BED for _, b in boxes)
    bad = [(a[0], b[0]) for a, b in itertools.combinations(boxes, 2)
           if a[1].min.X < b[1].max.X and b[1].min.X < a[1].max.X and a[1].min.Y < b[1].max.Y and b[1].min.Y < a[1].max.Y]
    say(f"{c.label:26s} in bed: {ok}  bbox overlaps: {bad}")
    for lab, b in boxes:
        say(f"     {lab:24s} {b.size.X:6.1f} x {b.size.Y:6.1f} x {b.size.Z:6.1f}")
say("done")
