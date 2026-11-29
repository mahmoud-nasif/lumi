"""Quick check of the v5 camera pod, its lock key and the flange arms (2026-11-15). Run under a memory cap, in the background:
    systemd-run --user --scope -p MemoryMax=4000M -p MemorySwapMax=0 ~/.local/bin/cadgen +0.8.2 run cad/check_pod_v5.py
Prints: stack height, volumes and solid counts, overlaps (want 0 except the crush ribs and the wall bumps), gaps (want the numbers
in brackets), the flange-arm strain estimate.
"""
import math
import time

from cadgen.geometry import closest_points, overlap_volume as _ov

import head_v4 as v4
import head_v5 as v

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


say(f"T_CAN {v4.T_CAN:.2f}  XIAO_D {v4.XIAO_D:.2f}  camera top {v4.SD_TOP + v.CAM_H:.2f} above the XIAO back, lens pocket {v4.LENS_POCKET_D}")
xw, xh, zb, zs = v4.cam_dims()
z_kt, z_kb, z_fl, zk = v.key_levels()
say(f"stack frame z: back of board {zb:.2f}, heat sink back {zs:.2f}, key top {z_kt:.2f} bottom {z_kb:.2f}, pod back {zk:.2f}  (pod depth behind the pad {v4.PAD_IN - zk:.2f})")

pod, lock = v.body5_pod().shape, v.body5_lock().shape
E = {e.label: e for e in v.env5_parts()}
shell, deck, tower = v.body5_shell().shape, v.body5_deck().shape, v.body5_tower().shape
S = {s.label: s for s in v.sg90_real5()}
for n, s in (("pod", pod), ("lock", lock)):
    bb = s.bounding_box()
    say(f"{n:5s} volume {s.volume / 1000:7.3f} cm3  solids {len(s.solids())}  valid {s.is_valid}  size {bb.size.X:.1f} x {bb.size.Y:.1f} x {bb.size.Z:.1f}")

say("--- overlaps (mm3): pod/lock = crush ribs only (small), the rest 0")
say(f"pod / lock {ov(pod, lock):.3f}   gap {gap(pod, lock):.3f}")
for n in ("env_xiao_stack", "env_heatsink", "env_xiao_headers", "env_xiao_usb_plug"):
    say(f"{n:20s} pod {ov(E[n], pod):7.3f}  (gap {gap(E[n], pod):.3f})    lock {ov(E[n], lock):7.3f}  (gap {gap(E[n], lock):.3f})")
say(f"lock pad into the heat sink: overlap {ov(lock, E['env_heatsink']):.3f} mm3 (want about 3.6: {v.LOCK_BITE} mm bite over 3 x 8 mm)")
say(f"lock gate ribs into the stack's -y edge: overlap {ov(lock, E['env_xiao_stack']):.3f} mm3 (want a little: {v.GATE_RIB_BITE} mm over 2 ribs of 0.8 x 1.1)")
for n, s in (("shell", shell), ("deck", deck), ("tower", tower), ("servo body", S["env_sg90_body"])):
    say(f"{n:10s} pod overlap {ov(s, pod):.3f} gap {gap(s, pod):.3f}    lock overlap {ov(s, lock):.3f} gap {gap(s, lock):.3f}")

# flange arm strain (cantilever, end deflection d, thickness h, length L to the middle of the catch): eps = 1.5 h d / L^2
r_arm = (v.FL_ARM_R0 + v.FL_R) / 2
L = (v.FL_ARM_A1 - 4.5 - (v.FL_ARM_A0 + 3.0 + 3.0)) * math.pi / 180 * r_arm
h = v.FL_R - v.FL_ARM_R0
d = v.FL_CATCH_R - v.DOCK_R
say(f"flange arm: length {L:.1f} mm, thickness {h:.2f}, deflection to pass the bore {d:.2f}  ->  strain {150 * h * d / L ** 2:.2f} %  (v5.0: 10.9 mm, 1.5, 0.75 -> {150 * 1.5 * 0.75 / 10.9 ** 2:.2f} %)")
say("done")
sh = shell
st = E["env_xiao_stack"]
say(f"camera pocket depth {v4.LENS_POCKET_D} mm from the pad face (z {v4.PAD_IN}) to its floor (z {v4.PAD_IN + v4.LENS_POCKET_D}); "
    f"stack vs shell: overlap {ov(st, sh):.3f} gap {gap(st, sh):.3f} (want 0 / about 0: the module top rests flush on the pad face)")
