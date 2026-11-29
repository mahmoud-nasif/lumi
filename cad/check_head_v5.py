"""Fit check for head_v5 (screwless interior + pegged outer parts). Run under a memory cap, in the background:
    systemd-run --user --scope -p MemoryMax=4000M -p MemorySwapMax=0 ~/.local/bin/cadgen +0.8.2 run cad/check_head_v5.py
Sections can be picked with SEC (as an environment variable of the scope: systemd-run ... -E SEC=12 ...):
  1 printed parts: volumes, solids   2 printed pairs that must not overlap   3 press fits (crush-rib bite, expected > 0, small)
  4 servo and electronics           5 joint clearances                       6 print plates
"""
import itertools
import os
import time

from cadgen.geometry import closest_points, overlap_volume as _ov

import head_v4 as v4
import head_v5 as v

SEC = os.environ.get("SEC", "123456")
T0 = time.time()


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


NAMES = ("head5_front", "head5_cap", "head5_plate", "head5_speaker_cup", "head5_adapter", "head5_ear_outer", "head5_cheek",
         "body5_shell", "body5_floor", "body5_deck", "body5_pod", "body5_lock", "body5_tower", "port5_usbc", "port5_cable",
         "body5_collar", "body5_bow", "body5_arm", "body5_foot", "body5_tail", "body5_button_lens", "body5_button_dark")
P = {n: getattr(v, n)().shape for n in NAMES}
P["head4_ear_inner"] = v4.head4_ear_inner().shape
S = {s.label: s for s in v.sg90_real5()}
E = {e.label: e for e in v.env5_parts()}
BOARD = E.pop("ESP32-S3-TOUCH-LCD-2_1B_ASM", None) or next((E.pop(k) for k in list(E) if k.startswith("ESP32")), None)

if "1" in SEC:
    say("--- 1. printed parts")
    for n, s in P.items():
        say(f"{n:20s} {s.volume / 1000:8.3f} cm3  solids {len(s.solids())}  valid {s.is_valid}")

if "2" in SEC:
    say("--- 2. printed pairs that must not overlap (0.000)")
    pairs = [("head5_front", "head5_cap"), ("head5_front", "head5_plate"), ("head5_cap", "head5_plate"), ("head5_adapter", "head5_front"),
             ("head5_adapter", "head5_cap"), ("head5_adapter", "head5_plate"), ("head5_cheek", "head5_cap"), ("head5_speaker_cup", "head5_plate"), ("head5_speaker_cup", "head5_cap"), ("head5_speaker_cup", "head5_front"), ("head5_speaker_cup", "head5_adapter"), ("head5_speaker_cup", "head5_ear_outer"),
             ("body5_shell", "body5_floor"), ("body5_shell", "body5_deck"), ("body5_shell", "body5_pod"), ("body5_shell", "body5_lock"), ("body5_shell", "body5_tower"),
             ("body5_shell", "head5_adapter"), ("body5_shell", "port5_usbc"), ("body5_shell", "port5_cable"),
             ("body5_shell", "head5_front"), ("body5_collar", "head5_front"), ("body5_collar", "head5_cap"), ("body5_collar", "head5_adapter"),
             ("body5_bow", "head5_front"), ("body5_bow", "body5_shell"), ("body5_arm", "body5_collar"), ("body5_tail", "body5_floor"),
             ("body5_tail", "port5_usbc"), ("body5_deck", "head5_adapter"), ("body5_deck", "body5_pod"), ("body5_deck", "body5_lock"), ("body5_tower", "body5_lock"), ("body5_deck", "body5_floor"),
             ("body5_tower", "head5_adapter"), ("body5_tower", "body5_pod"), ("body5_tower", "body5_deck"),
             ("body5_pod", "body5_floor"), ("body5_pod", "head5_adapter"), 
             ("body5_floor", "port5_usbc"), ("body5_floor", "port5_cable")]
    for a, b in pairs:
        o = ov(P[a], P[b])
        flag = "" if o < 1e-3 else "   <-- CHECK"
        say(f"{a:18s} {b:18s} overlap {o:8.3f}  gap {gap(P[a], P[b]):6.2f}{flag}")

if "3" in SEC:
    say("--- 3. press fits: crush-rib bite (expected a small overlap, about 0.05 mm per rib)")
    for a, b in [("body5_arm", "body5_shell"), ("body5_tail", "body5_shell"), ("body5_foot", "body5_shell"), ("body5_collar", "body5_shell"),
                 ("body5_bow", "body5_collar"), ("head5_cheek", "head5_front"), ("body5_button_lens", "body5_shell"),
                 ("body5_button_dark", "body5_shell"), ("head5_ear_outer", "head5_cap"), ("head4_ear_inner", "head5_ear_outer"), ("body5_lock", "body5_pod")]:
        say(f"{a:18s} {b:18s} overlap {ov(P[a], P[b]):8.3f} mm3")

if "4" in SEC:
    say("--- 4. servo and electronics against the printed parts")
    tgt = ("body5_deck", "body5_tower", "head5_adapter", "body5_shell", "body5_pod", "body5_lock", "body5_floor", "port5_usbc")
    for n, s in list(S.items()) + list(E.items()):
        row = []
        for t in tgt:
            o = ov(s, P[t])
            if o > 1e-3:
                row.append(f"{t} {o:.3f}")
        say(f"{n:26s} " + ("  ".join(row) if row else "clear"))
    for (na, a), (nb, b) in itertools.combinations(list(E.items()) + list(S.items()), 2):
        o = ov(a, b)
        if o > 1e-3:
            say(f"ELECTRONICS OVERLAP {na} / {nb}: {o:.3f}")
    if BOARD is not None:
        for t in ("head5_front", "head5_plate", "head5_cap", "head5_adapter"):
            say(f"display board vs {t}: overlap {ov(BOARD, P[t]):.3f}  (plate: the posts press 0.3 into the standoffs and pins enter them)")

if "5" in SEC:
    say("--- 5. joint clearances")
    ad, sh, tw, dk, pod, fl = P["head5_adapter"], P["body5_shell"], P["body5_tower"], P["body5_deck"], P["body5_pod"], P["body5_floor"]
    say(f"adapter flange to shell neck (lift stop, want about 0.5): {gap(ad, sh):.3f}")
    say(f"adapter on the tower rim (0 = resting): {gap(ad, tw):.3f}   horn in its pocket (want > 0): {gap(ad, S['env_sg90_horn']):.3f}")
    say(f"head front on the adapter cone (want about 0.1): {gap(ad, P['head5_front']):.3f}")
    say(f"tower to servo body (0 = clamping the tabs): {gap(tw, S['env_sg90_body']):.3f}   deck to servo body: {gap(dk, S['env_sg90_body']):.3f}")
    say(f"deck to shell (fins/teeth): {gap(dk, sh):.3f}   key post to deck: {gap(fl, dk):.3f}")
    say(f"pod to shell (dock): {gap(pod, sh):.3f}   pod to deck: {gap(pod, dk):.3f}   pod to tower: {gap(pod, tw):.3f}")
    if "env_heatsink" in E:
        say(f"lock pad to the heat sink (bite {v.LOCK_BITE} mm over 3 x 8 mm = about 3.6 mm3 expected): {gap(P['body5_lock'], E['env_heatsink']):.3f}   overlap {ov(P['body5_lock'], E['env_heatsink']):.3f}")
    for n in ("env_xiao_stack", "env_xiao_headers", "env_xiao_usb_plug"):
        if n in E:
            say(f"{n} to pod gap {gap(E[n], pod):.3f} overlap {ov(E[n], pod):.3f}   to shell gap {gap(E[n], sh):.3f} overlap {ov(E[n], sh):.3f}")
    cap = P["head5_cap"]
    sp = E["env_speaker_3968"]
    say(f"speaker vs cup: overlap {ov(sp, P['head5_speaker_cup']):.3f} mm3 (the three crush ribs bite the flange: want small)   vs cap: overlap {ov(sp, cap):.3f} gap {gap(sp, cap):.3f} (want about 1: foam ring)")
    for t in ("head5_plate", "head5_front", "head5_adapter", "head5_ear_outer"):
        say(f"speaker to {t}: overlap {ov(sp, P[t]):.3f} gap {gap(sp, P[t]):.3f}")
    say(f"speaker to display board: overlap {ov(sp, BOARD):.3f} gap {gap(sp, BOARD):.3f}" if BOARD is not None else "no board")
    say(f"cup in the plate's groove: gap {gap(P['head5_speaker_cup'], P['head5_plate']):.3f}  cup to display board gap {gap(P['head5_speaker_cup'], BOARD):.3f}")
    say(f"usb-c hood to breakout {gap(P['port5_usbc'], E['env_usbc_4090']):.3f}   floor pins vs breakout overlap {ov(fl, E['env_usbc_4090']):.3f}")

if "6" in SEC:
    say("--- 6. print plates fit the A1 bed, no two parts overlap")
    for fn in v.PLATES5:
        k = fn().shape
        bx_ = [(q.label, q.bounding_box()) for q in k.children]
        ok = all(0 <= b.min.X and b.max.X <= v.BED and 0 <= b.min.Y and b.max.Y <= v.BED and b.min.Z > -1e-6 for _, b in bx_)
        bad = [(a[0], b[0]) for a, b in itertools.combinations(bx_, 2) if a[1].min.X < b[1].max.X and b[1].min.X < a[1].max.X
               and a[1].min.Y < b[1].max.Y and b[1].min.Y < a[1].max.Y]
        say(f"{k.label:30s} in bed {ok}  bbox overlaps {bad}")
        for lab, b in bx_:
            say(f"     {lab:18s} {b.size.X:6.1f} x {b.size.Y:6.1f} x {b.size.Z:6.1f}   x {b.min.X:5.1f}..{b.max.X:5.1f} y {b.min.Y:5.1f}..{b.max.Y:5.1f}")
say("done")
