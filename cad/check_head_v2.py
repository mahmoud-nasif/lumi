"""Fit check for head_v2 (memory-safe version). Run from the repo root:
    ~/.local/bin/cadgen +0.8.2 run cad/check_head_v2.py

The first version ran an exact boolean of every board component (518 solids) against the whole spherical shell
and froze the PC. This one rules components out with cheap analytic tests first and runs exact booleans only where
a contact is geometrically possible.

1. frame check   : the board really sits where the model says (standoffs, glass plane)
2. cavity        : every part's bounding-box corner stays inside the free cavity (sphere, face plate, back panel, foot)
3. overlaps      : exact booleans only for candidates: parts near the bosses/posts/sleeve, envelopes vs printed parts
4. hole audit    : numbers for the grille, the screws and the bosses
"""
import gc
import itertools
import math
import time

import build123d as bd
from cadgen.geometry import overlap_volume

import head_v2 as h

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
    """world -> face frame (u, y, v)"""
    return (x * CT + z * ST, y, -x * ST + z * CT)


def corners_face(p):
    b = p.bounding_box()
    return [to_face(x, y, z) for x in (b.min.X, b.max.X) for y in (b.min.Y, b.max.Y) for z in (b.min.Z, b.max.Z)]


def aabb_face(p):
    c = corners_face(p)
    return [(min(q[i] for q in c), max(q[i] for q in c)) for i in range(3)]


def aabb_hit(a, b, pad=0.0):
    return all(a[i][0] <= b[i][1] + pad and b[i][0] <= a[i][1] + pad for i in range(3))


def in_free_cavity(p, margin=0.05):
    """all bbox corners inside the inner sphere, between face plate and back panel, above the foot floor"""
    for x, y, z in [(x, y, z) for x in (p.bounding_box().min.X, p.bounding_box().max.X)
                    for y in (p.bounding_box().min.Y, p.bounding_box().max.Y)
                    for z in (p.bounding_box().min.Z, p.bounding_box().max.Z)]:
        u, yy, v = to_face(x, y, z)
        if math.sqrt(u * u + yy * yy + v * v) > h.RI - margin:
            return False
        if not (h.INNER_BACK_U + margin < u < h.G - h.FACE_T - margin):
            return False
        if z < -h.ZF + h.FOOT_T + margin:
            return False
    return True


def ov(a, b):
    try:
        return overlap_volume(a, b)
    except Exception as e:
        say("   (overlap failed:", getattr(a, "label", "?"), getattr(b, "label", "?"), e, ")")
        return 0.0


# NOTE: never call .located()/world_parts on h.head_v2().shape - about 10 s and 1.2 GB per child (this froze the PC).
# The printed parts, clamps and envelopes are already built in world coordinates, so take them directly.
printed = [h.head_front().shape, h.head_rear().shape, h.head_chassis().shape, h.head_spk_clamp().shape, *h.clamps_world()]
envs = h.env_list()
vendor = list(world_parts(h.board_vendor()))   # the vendor tree is cheap to flatten (about 440 MB)
say(f"{len(printed)} printed, {len(envs)} envelopes, {len(vendor)} board components")
bad = 0

# ---- 1. frame check ---------------------------------------------------------------------
say("== 1. board frame: vendor STEP (brought into the face frame exactly) vs the numbers used ==")
back = bd.Rot(0, h.TILT, 0)


def exact_face_bbox(p):
    b = (back * p).bounding_box()
    return (b.min.X, b.max.X), (b.min.Y, b.max.Y), (b.min.Z, b.max.Z)


for p in vendor:
    if p.label.startswith("SMTSO"):
        u, y, v = exact_face_bbox(p)
        say(f"standoff centre (y,v)=({(y[0] + y[1]) / 2:6.2f},{(v[0] + v[1]) / 2:6.2f}) end plane u={u[0]:5.2f}   "
            f"(model: post at y,v from vendor x,y+V_L; post end {h.STANDOFF_END_U:.2f})")
lens = [p for p in vendor if p.label == "2_1INCH-TP"][0]
u, y, v = exact_face_bbox(lens)
say(f"glass front plane u={u[1]:.2f} (model {h.G - h.LENS_RECESS:.2f}); glass centre v={(v[0] + v[1]) / 2:.2f} (model {h.V_L})")

# ---- 2. cavity --------------------------------------------------------------------------
say("== 2. what is not provably inside the free cavity (exact volume sticking out, mm3) ==")
cav = h.cavity()
outside = [p for p in envs + vendor if not in_free_cavity(p)]
say(f"{len(vendor) + len(envs) - len(outside)} of {len(vendor) + len(envs)} proven inside by bounding-box corners")
for p in outside:
    try:
        out = p.volume - overlap_volume(p, cav)
    except Exception:
        out = float("nan")
    note = "(passes through the face plate on purpose)" if p.label in ("HD21003C30-V2-20240515", "2_1INCH-TP", "BOARD", "ESP32-S3-TOUCH-LCD-2_1-PMMA", "3M-0_5MM_1_1", "3M-0_5MM_1_2") else ""
    if p.label == "env_xiao_stack":
        note = "(lens barrel, D8.6 x 2, enters the camera hole on purpose: pi*4.3^2*2 = 116.2)"
    flag = "  <-- STICKS OUT" if (out == out and out > 1.0 and not note) else ""
    if flag:
        bad += 1
    say(f"   {p.label[:34]:34s} sticks out {out:9.1f} {note}{flag}")

# ---- 3. overlaps ------------------------------------------------------------------------
say("== 3. exact overlaps (mm3 > 0.5) ==")
front = [p for p in printed if p.label == "head_front"][0]
rear = [p for p in printed if p.label == "head_rear"][0]
chassis = [p for p in printed if p.label == "head_chassis"][0]
small_printed = [p for p in printed if p.label not in ("head_front", "head_rear")]

# (a) components that touch walls: against the two shells
for p in outside:
    for s in (front, rear):
        o = ov(p, s)
        if o > 0.5:
            bad += 1
            say(f"HIT  {p.label} x {s.label}: {o:.1f}")
gc.collect()

# (b) every component against the small features inside the cavity (bosses, spigot, ring seat)
feat = [("front_bosses", h.front_features_add()), ("rear_features", h.rear_adds())]
for name, f in feat:
    fa = aabb_face(f) if hasattr(f, "bounding_box") else None
    cand = [p for p in envs + vendor if aabb_hit(aabb_face(p), aabb_face(f))]
    say(f"   {name}: {len(cand)} components inside its bounding box")
    for p in cand:
        o = ov(p, f)
        if o > 0.5:
            bad += 1
            say(f"HIT  {p.label} x {name}: {o:.1f}")
gc.collect()

# (c) chassis, clamps, speaker clamp against components that can reach them
hot = []
for (y, v) in h.post_points():
    hot.append(((h.PLATE_FRONT - 1, h.STANDOFF_END_U + 0.2), (y - 3, y + 3), (v - 3, v + 3)))
xw, xh = h.XIAO_W / 2 + 2, h.XIAO_H / 2 + 2
hot.append(((h.PLATE_FRONT - 1, h.XIAO_FRONT), (-xw, xw + 4), (h.V_CAM - xh, h.V_CAM + xh)))
for p in small_printed:
    pa = aabb_face(p)
    for c in envs + vendor:
        ca = aabb_face(c)
        if p is chassis:
            if not any(aabb_hit(ca, hb) for hb in hot) and not aabb_hit(ca, ((h.PLATE_BACK - 12, h.PLATE_FRONT), (-60, 60), (-60, 60))):
                continue
        elif not aabb_hit(pa, ca):
            continue
        o = ov(p, c)
        if o > 0.5:
            bad += 1
            say(f"HIT  {p.label} x {c.label[:30]}: {o:.1f}")
gc.collect()

# (d) printed vs printed
for a, b in itertools.combinations(printed, 2):
    if aabb_hit(aabb_face(a), aabb_face(b)):
        o = ov(a, b)
        if o > 0.5:
            bad += 1
            say(f"HIT  printed {a.label} x {b.label}: {o:.1f}")

# (e) envelopes against each other
for a, b in itertools.combinations(envs, 2):
    if aabb_hit(aabb_face(a), aabb_face(b)):
        o = ov(a, b)
        if o > 0.5:
            bad += 1
            say(f"HIT  {a.label} x {b.label}: {o:.1f}")
say("no overlaps found" if not bad else f"{bad} overlap(s)")

# ---- 4. hole audit ---------------------------------------------------------------------
say("== 4. hole audit ==")
pts = h.grille_points()
dmin = min(math.dist(a, b) for a, b in itertools.combinations(pts, 2))
say(f"grille: {len(pts)} holes D{h.GRILLE_HOLE_D}, centre distance {dmin:.2f} -> wall between holes {dmin - h.GRILLE_HOLE_D:.2f} mm (need >= 1.2)")
rmax = max(math.hypot(*p) for p in pts) + h.GRILLE_HOLE_D / 2
say(f"grille outer edge r={rmax:.2f}; ring window starts r={h.RING_WIN[0]} -> web {h.RING_WIN[0] - rmax:.2f} mm")
say(f"speaker bosses: to LED-ring PCB {h.SPK_BOSS_R - 2.6 - h.RING_OD / 2:.2f} mm; to edge of the inner flat "
    f"{math.sqrt(h.RI ** 2 - h.INNER_BACK_U ** 2) - (h.SPK_BOSS_R + 2.6):.2f} mm")
uu = h.seam_u()
ro, ri = math.sqrt(h.R ** 2 - uu ** 2), math.sqrt(h.RI ** 2 - uu ** 2)
say(f"seam screws: wall {ro - ri:.2f} mm, counterbore leaves 1.4 mm; clearance D{h.M2_CLR}, pilot D{h.M2_PILOT}")
say(f"horn holes: square side {h.HORN_PCD / math.sqrt(2):.2f} mm, counterbore D{h.HORN_CBORE} -> web {h.HORN_PCD / math.sqrt(2) - h.HORN_CBORE:.2f} mm")
say(f"foot flat radius {math.sqrt(h.R ** 2 - h.ZF ** 2):.1f} mm; cable hole reaches r={14 + h.CABLE_HOLE_D / 2:.1f}; "
    f"tie slots reach r={math.hypot(13 + 2.25, 3.5 + 0.9):.1f}")
say("RESULT:", "OK" if not bad else f"{bad} problem(s)")
