"""Assembly-path check for head_v4: does every interior part get into the one-piece body through the bottom opening,
in order (deck with bayonet turn -> camera holder -> its screw -> floor with the XL4015)? Plus the bench stand
and the head snap. Run under a memory cap (about 3 min):
    systemd-run --user --scope -p MemoryMax=2800M -p MemorySwapMax=0 ~/.local/bin/cadgen +0.8.2 run cad/check_assembly_v4.py
"""
import math
import os
import time

import build123d as bd
from cadgen.geometry import closest_points, overlap_volume as _ov

import head_v4 as v

T0 = time.time()
SEC = os.environ.get("SEC", "0123456")      # run a subset of sections (memory): SEC=12 runs sections 1 and 2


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


def moved(shapes, loc):
    return [loc * s for s in shapes]


def worst(movers, fixed):
    """largest overlap of any mover with any fixed part, and the names"""
    w, who = 0.0, ""
    for m in movers:
        for n, f in fixed.items():
            o = ov(m, f)
            if o > w + 1e-6:
                w, who = o, f"{m.label or '?'} / {n}"
    return w, who


shell, floor, deck, cradle, strap = (v.body4_shell().shape, v.body4_floor().shape, v.body4_deck().shape,
                                     v.body4_cradle().shape, v.body4_cam_strap().shape)
adapter = v.head4_adapter().shape
tower, pusb = v.body4_tower().shape, v.port_usbc().shape
stand = v.bench_stand().shape if "5" in SEC or "0" in SEC else None
E = {e.label: e for e in v.env_parts() if not e.label.startswith("ESP32")}
S = {s.label: s for s in v.sg90_real4()}
n = v.normal_out(v.CAM_Z)

if '0' in SEC:
    say("--- parts")
    for n, s in [("body4_shell", shell), ("body4_floor", floor), ("body4_deck", deck), ("body4_cradle", cradle), ("body4_cam_strap", strap),
                 ("head4_front", v.head4_front().shape), ("head4_cap", v.head4_cap().shape)]:
        say(f"{n:18s} {s.volume / 1000:7.2f} cm3  solids {len(s.solids())}  valid {s.is_valid}")
    say(f"deck radius {v.BRK_R:.2f} (bottom opening {v.LIP_R:.2f}); fin inner edge {v.FIN_IN:.2f}; deck screws at r {v.FIN_R:.2f}")

if '0' in SEC:
    say("--- final positions (must be 0)")
    for a, b, A, B in [("deck", "shell", deck, shell), ("deck", "cradle", deck, cradle), ("deck", "strap", deck, strap),
                       ("cradle", "shell", cradle, shell), ("floor", "shell", floor, shell), ("deck", "sg90 body", deck, S["env_sg90_body"]),
                       ("deck", "amp", deck, E["env_amp_3006"]), ("cradle", "headers", cradle, E["env_xiao_headers"])]:
        say(f"{a:8s} vs {b:10s} overlap {ov(A, B):7.3f}  gap {gap(A, B):6.2f}")

if '1' in SEC:
    say("--- 1. deck + servo + amp + adapter: up through the opening turned -BAYO, notches over the fins, then turn back")
    deck_group = [deck, E["env_amp_3006"], S["env_sg90_body"], S["env_sg90_horn"], adapter, tower, E["env_wiring_board"]]
    for i, g in enumerate(deck_group):
        g.label = ["deck", "amp", "sg90", "horn", "adapter", "tower", "wiring board"][i]
    fixed = {"shell": shell}
    for dz in (-45, -35, -28, -22, -16, -10, -6, -3, -1.5, 0.0, 0.6):
        w, who = worst(moved(deck_group, bd.Pos(0, 0, dz) * bd.Rot(0, 0, -v.BAYO)), fixed)
        say(f"  rise dz {dz:6.1f}, turned {-v.BAYO:.0f} deg: worst overlap {w:7.3f} {who}")
    for ang in (-25, -20, -15, -10, -5, 0):
        w, who = worst(moved(deck_group, bd.Pos(0, 0, 0.6) * bd.Rot(0, 0, ang)), fixed)
        say(f"  turn at dz 0.6 to {ang:4d} deg: worst overlap {w:7.3f} {who}")

if '2' in SEC:
    say("--- 2. camera holder (stack, heat sink, headers, plug, strap) set in along the lens axis after the deck")
    n = v.normal_out(v.CAM_Z)
    holder = [cradle, strap, E["env_xiao_stack"], E["env_heatsink"], E["env_xiao_headers"], E["env_xiao_usb_plug"]]
    for i, g in enumerate(holder):
        g.label = ["cradle", "strap", "xiao", "heatsink", "headers", "usb plug"][i]
    fixed = {"deck": deck, "sg90": S["env_sg90_body"], "amp": E["env_amp_3006"], "adapter": adapter, "tower": tower, "wiring board": E["env_wiring_board"]}
    for d in (0.5, 1, 2, 3, 4, 6, 9, 12, 16):
        loc = bd.Pos(-n[0] * d, 0, -n[1] * d)
        w, who = worst(moved(holder, loc), fixed)
        ws, whos = worst(moved(holder, loc), {"shell": shell}) if d >= 2.5 else (float("nan"), "(lens and peg still in the pad)")
        say(f"  {d:4.1f} mm back: vs interior {w:7.3f} {who:22s} vs shell {ws:7.3f} {whos}")

if '2' in SEC:
    say("    approach: from 9 mm back along the axis, straight down 15 mm, then back 14 and down 27 to the bottom opening")
    say("    (since 2026-11-12: the holder is 6.33 mm off-centre and the stack thinner; the old straight diagonal touched the servo)")
    fixed2 = dict(fixed, shell=shell)
    pts = [(0.0, -15.0 * t) for t in (0.25, 0.5, 0.75, 1.0)] + [(-14.0 * t, -15.0 - 27.0 * t) for t in (0.2, 0.4, 0.6, 0.8, 1.0)]
    for dx, dz in pts:
        loc = bd.Pos(-n[0] * 9 + dx, 0, -n[1] * 9 + dz)
        w, who = worst(moved(holder, loc), fixed2)
        bb = [(loc * h).bounding_box() for h in holder]
        say(f"    back {-dx:4.1f}, down {-dz:4.1f}: worst overlap {w:7.3f} {who}  lowest z {min(b.min.Z for b in bb):6.1f}")
if '3' in SEC:
    say("--- 3. screwdriver path to the holder's one screw (Ø6 shaft, 70 mm along the lens axis inward)")
    loc = v.cam_loc()
    path = loc * (bd.Pos(12.4, 0, v.PAD_IN - 2.0 - 35.0) * bd.Cylinder(3.0, 70.0))
    for nme, f in [("deck", deck), ("sg90", S["env_sg90_body"]), ("amp", E["env_amp_3006"]), ("adapter", adapter), ("strap", strap)]:
        say(f"  path vs {nme:8s} overlap {ov(path, f):7.3f}")
    nr, nz = n
    o = (v.r_out(v.CAM_Z), v.CAM_Z)
    hx, hz = o[0] + 12.4 * nz + (v.PAD_IN - 2.0) * nr, o[1] - 12.4 * nr + (v.PAD_IN - 2.0) * nz      # screw head (x, z)
    t = hz / nz
    say(f"  screw head at x {hx:.1f} z {hz:.1f}; the shaft line reaches z = 0 at r {abs(hx - nr * t):.1f} (bottom opening {v.LIP_R})")

if '4' in SEC:
    say("--- 4. floor with XL4015, standoffs, speaker, LED ring: straight up into the snap ring")
    fl_group = [floor, E["env_xl4015"], E["env_xl4015_standoffs"], E["env_speaker_thin_generic"], E["env_led_ring_1463"], pusb, E["env_usbc_4090"]]
    for i, g in enumerate(fl_group):
        g.label = ["floor", "xl4015", "standoffs", "speaker", "ring", "port cartridge", "usb-c board"][i]
    fixed = {"shell": shell, "deck": deck, "cradle": cradle, "strap": strap, "sg90": S["env_sg90_body"], "amp": E["env_amp_3006"],
             "heatsink": E["env_heatsink"], "headers": E["env_xiao_headers"], "tail": v.body4_tail().shape, "wiring board": E["env_wiring_board"]}
    for dz in (-30, -20, -12, -6, -3, -1, 0):
        w, who = worst(moved(fl_group, bd.Pos(0, 0, dz)), fixed)
        say(f"  floor dz {dz:4d}: worst overlap {w:7.3f} {who}   (dz 0: the snap bumps sit in the groove)")

if '5' in SEC:
    say("--- 5. bench stand against the whole interior (must be 0)")
    for nme, f in [("floor", floor), ("deck", deck), ("cradle", cradle), ("strap", strap), ("adapter", adapter), ("tower", tower), ("port cartridge", pusb)] + list(E.items()) + list(S.items()):
        o = ov(stand, f)
        if o > 1e-4 or nme in ("floor", "deck", "cradle"):
            say(f"  stand vs {nme:26s} overlap {o:7.3f}  gap {gap(stand, f):6.2f}")
    say(f"  stand fin tops at z {v.Z_LEDGE:.2f} (= deck underside), stand pad face at PAD_IN like the chest")

if '6' in SEC:
    say("--- 6. head snap")
    front, cap, plate = v.head4_front().shape, v.head4_cap().shape, v.head4_plate().shape
    say(f"  front vs cap overlap {ov(front, cap):7.3f}   cap vs plate {ov(cap, plate):7.3f}   front vs plate {ov(front, plate):7.3f}")
    bumps = v.PH(v.TH(v.head_bumps()))
    plain = v.PH(v.TH(v.bx(v.S_H, v.BIG, -v.BIG, v.BIG, -v.BIG, v.BIG) & (v.ball(v.R_H) - v.ball(v.RI_H))))
    say(f"  bumps would hit a front without grooves (must be > 0): {ov(bumps, plain):.2f} mm3;  bumps vs real front: {ov(bumps, front):.3f}")
    say(f"  arms cut free (cap solids {len(cap.solids())}); cap to front gap {gap(front, cap):.3f}")
say("done")
