"""Check for head_v4 (compact). Run under a memory cap, in the background:
    systemd-run --user --scope -p MemoryMax=4500M -p MemorySwapMax=0 ~/.local/bin/cadgen +0.8.2 run cad/check_head_v4.py
"""
import itertools, math, time
import build123d as bd
from cadgen.geometry import closest_points, overlap_volume as _ov
import head_v2 as h2
import head_v4 as v

def overlap_volume(a, b):
    try:
        return _ov(a, b)
    except Exception as ex:
        return float('nan')


T0 = time.time()
def say(*a): print(f"[{time.time()-T0:5.1f}s]", *a, flush=True)

P = {n: getattr(v, f"{n}")().shape for n in ("head4_front","head4_cap","head4_plate","head4_adapter","head4_ear_outer","head4_ear_inner","head4_cheek",
     "body4_shell","body4_floor","body4_deck","body4_cradle","body4_cam_strap","body4_tower","port_usbc","port_cable","body4_button_lens","body4_collar","body4_bow","body4_arm","body4_foot","body4_tail")}
sp = {x.label: x for x in v.sg90_real4()}
E = {e.label: e for e in v.env_parts() if not e.label.startswith("env_antenna")}
board = E.pop("env_xiao_usb_plug", None)

say("--- volumes (single solid?)")
for n, s in P.items():
    say(f"{n:20s} {s.volume/1000:8.2f} cm3  solids {len(s.solids())}")

say("--- overlaps that must be 0")
pairs = [("head4_front","head4_cap"),("head4_front","head4_plate"),("head4_cap","head4_plate"),("head4_adapter","head4_front"),("head4_ear_outer","head4_cap"),
         ("head4_ear_outer","head4_front"),("head4_ear_outer","head4_ear_inner"),("head4_cheek","head4_front"),("head4_cheek","head4_cap"),
         ("body4_shell","body4_floor"),("body4_shell","body4_deck"),("body4_shell","body4_cradle"),("body4_shell","body4_collar"),("body4_shell","body4_arm"),
         ("body4_shell","body4_foot"),("body4_shell","body4_tail"),("body4_arm","body4_collar"),("body4_bow","body4_collar"),("body4_bow","body4_shell"),("body4_bow","head4_front"),("body4_collar","head4_front"),("body4_collar","head4_cap"),
         ("body4_collar","head4_adapter"),("body4_deck","head4_adapter"),("body4_floor","body4_cradle"),
         ("body4_tower","body4_deck"),("body4_tower","head4_adapter"),("body4_tower","body4_shell"),("body4_tower","body4_collar"),
         ("port_usbc","body4_floor"),("port_usbc","body4_shell"),("port_usbc","body4_tail"),("port_cable","body4_floor"),("port_cable","body4_shell"),
         ("body4_tail","body4_floor"),("head4_adapter","body4_shell"),("head4_adapter","body4_collar"),
         ("body4_cradle","body4_cam_strap"),("body4_shell","body4_cam_strap"),("body4_deck","body4_cam_strap"),("body4_floor","body4_cam_strap")]
for a, b in pairs:
    say(f"{a:20s} {b:20s} overlap {overlap_volume(P[a], P[b]):8.3f}")

say("--- servo (real SG90) against its surroundings")
for n, s in sp.items():
    row = [f"{n:20s}"]
    for t in ("body4_deck","head4_adapter","body4_shell","body4_cradle","body4_floor","body4_cam_strap","body4_tower"):
        row.append(f"{t} {overlap_volume(s, P[t]):.2f}")
    say("  ".join(row))

say("--- electronics against printed parts / each other")
for n, e in E.items():
    row = [f"{n:24s}"]
    for t in ("body4_shell","body4_floor","body4_cradle","body4_deck","body4_cam_strap","body4_tower","port_usbc"):
        row.append(f"{t} {overlap_volume(e, P[t]):.2f}")
    say("  ".join(row))
for (na, a), (nb, b) in itertools.combinations(E.items(), 2):
    ov = overlap_volume(a, b)
    if ov > 0: say(f"ELECTRONICS OVERLAP {na} / {nb}: {ov:.3f}")
for n, e in E.items():
    if "xiao" in n or "xl4015" in n or "amp" in n or "heatsink" in n:
        say(f"{n}: distance to servo body {closest_points(e, sp['env_sg90_body']).distance:.1f} mm")


say("--- camera holder v2, XL4015 and the snap floor")
cr, st = P["body4_cradle"], P["body4_cam_strap"]
say("strap to heat sink (mm, 0 = touching):", round(closest_points(st, E["env_heatsink"]).distance, 3), " overlap", round(overlap_volume(st, E["env_heatsink"]), 3))
say("stack to cradle (mm):", round(closest_points(E["env_xiao_stack"], cr).distance, 3))
for n in ("env_xiao_headers",):
    say(f"{n}: to cradle {closest_points(E[n], cr).distance:.2f}  to strap {closest_points(E[n], st).distance:.2f}  to heat sink {closest_points(E[n], E['env_heatsink']).distance:.2f}")
dup = v.cam_loc() * v.headers_local(v.HDR_PLASTIC + v.DUPONT_L)
for t, s_ in [("servo body", sp["env_sg90_body"]), ("xl4015", E["env_xl4015"]), ("deck", P["body4_deck"]), ("shell", P["body4_shell"]), ("amp", E["env_amp_3006"])]:
    say(f"Dupont jumpers on the headers (16.5 mm behind the board) vs {t}: overlap {overlap_volume(dup, s_):.2f}  gap {closest_points(dup, s_).distance:.2f}")
xl = E["env_xl4015"]
for t, s_ in [("speaker", E["env_speaker_thin_generic"]), ("LED ring", E["env_led_ring_1463"]), ("servo body", sp["env_sg90_body"]), ("heat sink", E["env_heatsink"]),
              ("headers", E["env_xiao_headers"]), ("cradle", cr), ("strap", st), ("floor", P["body4_floor"]), ("shell", P["body4_shell"])]:
    say(f"xl4015 to {t:10s} gap {closest_points(xl, s_).distance:6.2f}  overlap {overlap_volume(xl, s_):.3f}")
say("standoffs vs floor overlap (must be 0, they sit on the pads):", round(overlap_volume(E["env_xl4015_standoffs"], P["body4_floor"]), 3),
    " gap", round(closest_points(E["env_xl4015_standoffs"], P["body4_floor"]).distance, 3))
fl = P["body4_floor"]
def rmax(shape, n=720):
    # largest radius from the Z axis: sample the outline with a ring of half-planes
    return max(math.hypot(vv.X, vv.Y) for vv in shape.vertices()) if shape.vertices() else float("nan")
pads = v.fuse([v.xl_stadium(c, v.XL_PAD_HALF, 0.5, v.XL_PAD_TOP) for c in v.xl_holes()])
say("floor solids", len(fl.solids()), "| bottom opening r", v.LIP_R, "| XL4015 board corner r", round(rmax(xl), 2),
    "| pad outer r (approx, vertices)", round(rmax(pads), 2), "| floor plate r", round(v.FLOOR_R, 2))
say("pads vs LED window: closest pad/recess radius", round(min(math.hypot(q.X, q.Y) for q in v.fuse([v.xl_stadium(c, v.XL_RECESS_W / 2, 0, 3) for c in v.xl_holes()]).vertices()), 2), "(window outer r 21.9)")
for (c, u) in v.xl_holes():
    say(f"  hole CAD centre ({c[0]:.1f}, {c[1]:.1f}) r {math.hypot(*c):.1f} angle {math.degrees(math.atan2(c[1], c[0])):.0f}")
lip = v.cz(v.r_out(0) + 3, 1.05, 3.5, 0, 0) - v.cz(v.LIP_R, 0, 4, 0, 0)
say("snap bumps engage the lip if there were no groove (>0):", round(overlap_volume(fl, lip), 2), " floor-shell gap", round(closest_points(fl, P["body4_shell"]).distance, 3))

say("--- bearing tower, power port, wiring board")
tw, ad = P["body4_tower"], P["head4_adapter"]
say("tower rim to adapter (0 = the head rests on it):", round(closest_points(tw, ad).distance, 3), " adapter to horn (play):", round(closest_points(ad, sp["env_sg90_horn"]).distance, 3))
say("tower to servo body:", round(closest_points(tw, sp["env_sg90_body"]).distance, 2), " to horn:", round(closest_points(tw, sp["env_sg90_horn"]).distance, 2),
    " to shell (neck):", round(closest_points(tw, P["body4_shell"]).distance, 2), " adapter to shell:", round(closest_points(ad, P["body4_shell"]).distance, 2))
usb = E["env_usbc_4090"]
for t, s_ in [("floor (sits on its posts)", P["body4_floor"]), ("usbc cartridge", P["port_usbc"]), ("xl4015", E["env_xl4015"]), ("LED ring", E["env_led_ring_1463"]),
              ("xl standoffs", E["env_xl4015_standoffs"]), ("shell", P["body4_shell"])]:
    say(f"USB-C breakout to {t:26s} gap {closest_points(usb, s_).distance:5.2f}  overlap {overlap_volume(usb, s_):.3f}")
plug = v.box_w(-70, v.USBC_XF, -6.2, 6.2, v.USBC_Z + v.USBC_MID - 3.3, v.USBC_Z + v.USBC_MID + 3.3)      # 12.4 x 6.6 overmold, straight in
for t, s_ in [("usbc cartridge", P["port_usbc"]), ("shell", P["body4_shell"]), ("tail", P["body4_tail"]), ("floor", P["body4_floor"])]:
    say(f"USB-C plug (12.4 x 6.6) to {t:15s} gap {closest_points(plug, s_).distance:5.2f}  overlap {overlap_volume(plug, s_):.3f}")
wb = E["env_wiring_board"]
for t, s_ in [("deck", P["body4_deck"]), ("xl4015", E["env_xl4015"]), ("servo", sp["env_sg90_body"]), ("shell", P["body4_shell"]), ("cradle", P["body4_cradle"])]:
    say(f"wiring board to {t:8s} gap {closest_points(wb, s_).distance:5.2f}  overlap {overlap_volume(wb, s_):.3f}")

say("--- real display board against the head")
brd = E["ESP32-S3-TOUCH-LCD-2_1B_ASM"] if "ESP32-S3-TOUCH-LCD-2_1B_ASM" in E else None
if brd is not None:
    for t in ("head4_front","head4_plate","head4_cap"):
        say(f"board vs {t}: overlap {overlap_volume(brd, P[t]):.3f}")
say("ear to plate (mm):", round(closest_points(P["head4_ear_outer"], P["head4_plate"]).distance, 2))
say("cam pitch deg:", round(v.CAM_PITCH, 1), " button z:", [round(z,1) for z in v.BTN_Z], " Z_H:", v.Z_H, " floor R:", round(v.FLOOR_R,1), " deck R:", round(v.BRK_R,1))

say("--- clearances")
say("collar to head front (mm):", round(closest_points(P["body4_collar"], P["head4_front"]).distance, 2))
say("collar to head cap (mm):", round(closest_points(P["body4_collar"], P["head4_cap"]).distance, 2))
say("shell rim to head foot (mm):", round(closest_points(P["body4_shell"], P["head4_front"]).distance, 2))
say("lens button wall behind the window: see render")
say("--- print plates fit the A1 bed, no part overlaps another")
for fn in [getattr(v, n) for n in v.PLATE_NAMES]:
    k = fn().shape
    bx_ = [(q.label, q.bounding_box()) for q in k.children]
    ok = all(0 <= b.min.X and b.max.X <= v.BED and 0 <= b.min.Y and b.max.Y <= v.BED and b.min.Z > -1e-6 and b.max.Z <= v.BED for _, b in bx_)
    bad = [(a[0], b[0]) for a, b in itertools.combinations(bx_, 2) if a[1].min.X < b[1].max.X and b[1].min.X < a[1].max.X and a[1].min.Y < b[1].max.Y and b[1].min.Y < a[1].max.Y]
    say(f"{k.label:24s} in bed {ok}  bbox overlaps {bad}")
    for lab, b in bx_:
        say(f"     {lab:18s} {b.size.X:6.1f} x {b.size.Y:6.1f} x {b.size.Z:6.1f}   x {b.min.X:5.1f}..{b.max.X:5.1f} y {b.min.Y:5.1f}..{b.max.Y:5.1f}")
say("done")
