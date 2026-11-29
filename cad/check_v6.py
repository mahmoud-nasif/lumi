"""Fit check of v6: every printed part against every other part and against the electronics (overlap volume must be 0),
and the body shell lowered over the finished core (no contact on the way down).
    ~/.local/bin/cadgen +0.8.2 run cad/check_v6.py        # run inside the capped engine (CLAUDE.md, hazard 2b)
Light on purpose: bounding boxes are compared first, and the vendor display board is not walked.
"""
import itertools

import build123d as bd

import head_v6 as v


def bb_hit(a, b, tol=0.0):
    A, B = a.bounding_box(), b.bounding_box()
    return not (A.max.X < B.min.X - tol or B.max.X < A.min.X - tol or A.max.Y < B.min.Y - tol or B.max.Y < A.min.Y - tol
                or A.max.Z < B.min.Z - tol or B.max.Z < A.min.Z - tol)


def overlap(a, b):
    if not bb_hit(a, b):
        return 0.0
    try:
        c = a & b
        return float(c.volume) if c is not None else 0.0
    except Exception as ex:
        return float("nan")


def solids_of(shape):
    out = []
    for s in shape.solids():
        out.append(s)
    return out


if __name__ == "__main__":
    parts = v.check_parts()
    env = v.check_env()
    bad = 0
    print("--- printed part vs printed part")
    for (na, a), (nb, b) in itertools.combinations(parts.items(), 2):
        vol = overlap(a, b)
        if vol != vol or vol > 0.02:
            bad += 1
            print(f"  OVERLAP {na} / {nb}: {vol:.2f} mm3", flush=True)
    print("--- printed part vs electronics")
    for (na, a), (nb, b) in itertools.product(parts.items(), env.items()):
        if (na, nb) in v.ALLOWED:
            continue
        vol = overlap(a, b)
        if vol != vol or vol > 0.02:
            bad += 1
            print(f"  OVERLAP {na} / {nb}: {vol:.2f} mm3", flush=True)
    print("--- one solid per part")
    for n, a in parts.items():
        k = len(a.solids())
        if k != 1:
            bad += 1
            print(f"  {n}: {k} solids")
    print("--- shell lowered over the core (lift mm: overlap mm3)")
    shell = parts["body_shell"]
    core = [(n, s) for n, s in list(parts.items()) + list(env.items()) if n in v.CORE_NAMES]
    for lift in (40.0, 30.0, 22.0, 16.0, 11.0, 7.0, 4.0, 2.0, 1.0):
        sh = bd.Pos(0, 0, lift) * shell
        hits = [(n, overlap(sh, s)) for n, s in core]
        hits = [(n, x) for n, x in hits if x != x or x > 0.02]
        bad += len(hits)
        print(f"  lift {lift:4.1f}: " + (", ".join(f"{n} {x:.1f}" for n, x in hits) or "clear"), flush=True)
    print("--- clearance of the camera pod to the shell wall (mm)")
    from cadgen.geometry import closest_points
    for n in ("camera_pod", "camera_strap", "xiao_stack", "heatsink", "xiao_headers", "usb_plug"):
        s = parts[n] if n in parts else env[n]
        cp = closest_points(s, shell)
        print(f"  {n} to shell: {cp.distance:.2f} at ({cp.point_a.X:.1f}, {cp.point_a.Y:.1f}, {cp.point_a.Z:.1f})", flush=True)
    for a, b in (("camera_pod", "servo_frame"), ("camera_pod", "bearing_tower"), ("camera_strap", "servo_frame"), ("camera_strap", "sg90"),
                 ("xiao_headers", "servo_frame"), ("xiao_headers", "bearing_tower"), ("camera_pod", "base_tray"), ("usb_plug", "servo_frame")):
        A = parts[a] if a in parts else env[a]
        B = parts[b] if b in parts else env[b]
        print(f"  {a} to {b}: {closest_points(A, B).distance:.2f}", flush=True)
    print("--- camera on the window axis (camera frame, mm)")
    for k, val in v.lens_alignment().items():
        print(f"  {k}: {val}", flush=True)
    print("RESULT:", "clean" if not bad else f"{bad} problem(s)")
