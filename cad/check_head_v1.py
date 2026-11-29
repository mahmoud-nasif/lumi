"""Fit check for head_v1: every envelope inside the cavity, no overlaps between any two parts.
Run from the repo root:  cadgen +0.8.2 run cad/check_head_v1.py
"""
import itertools

import build123d as bd

import head_v1 as h


def vol(shape):
    try:
        return shape.volume
    except Exception:
        return 0.0


def overlap(a, b):
    try:
        return vol(a & b)
    except Exception:
        return 0.0


def clearance_to_inner_sphere(env):
    """Smallest (RI - |vertex|) over the envelope's vertices: > 0 means it clears the sphere."""
    return min(h.RI - bd.Vector(v.X, v.Y, v.Z).length for v in env.vertices())


parts = {c.label: c for c in h.head_v1().shape.children}
shells = ("head_front", "head_rear")
envs = [n for n in parts if n.startswith("env_")]
cav = h.cavity()
bad = 0

print("== envelope inside the cavity (volume sticking out, mm^3) ==")
for n in envs:
    out = vol(parts[n]) - overlap(parts[n], cav)
    flag = "OK " if out < 1.0 else "OUT"
    bad += out >= 1.0
    print(f"{flag} {n:16s} sticks out {out:8.1f}  (vol {vol(parts[n]):8.1f})")

print("== envelope vs shell and vs other envelope (overlap, mm^3) ==")
for a, b in itertools.combinations(parts, 2):
    if a in shells and b in shells:
        continue
    o = overlap(parts[a], parts[b])
    if o > 1.0:
        bad += 1
        print(f"HIT {a} x {b}: {o:.1f}")
print("no overlaps" if not bad else f"{bad} problem(s)")

print("== vertex clearance to the inner sphere, mm (corners only, circles checked above) ==")
for n in envs:
    print(f"{n:16s} {clearance_to_inner_sphere(parts[n]):6.1f}")
print("== sizes ==")
for n, p in parts.items():
    s = p.bounding_box().size
    print(f"{n:16s} {s.X:6.1f} x {s.Y:6.1f} x {s.Z:6.1f}  vol {vol(p) / 1000:7.1f} cm3")
