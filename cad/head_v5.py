"""Lumi v5: the v4 seated bunny with a screwless interior and peg-fitted outer parts.

Goal (owner, 2026-11-12): a kit a customer can assemble by hand. No screws except where the hardware needs one; the only
screw left is the SG90's own horn screw (it holds the horn on the spline). The XL4015 buck is gone from the interior
(v5 is USB-C 5 V only); glued outer parts now fit on pegs.

Design rules used everywhere:
  * a spring arm bends in its print plane (the layers are never peeled apart);
  * primary loads go through solid walls and seats, never through a snap;
  * each joint is locked a second time by the next part fitted (secondary lock).

Joint map (v4 -> v5), assembly order:
  1. deck module (deck, servo, tower, adapter, amp, wiring board) is built on the bench, then goes up through the bottom
     opening, turned BAYO, and turned back: a spring arm clicks past a tooth on each fin (v4: 3 x M2 into the fins).
     The servo is clamped by the tower, the tower clicks into the deck with 4 snap pegs (v4: 2 tab screws, loose tower).
     The adapter now has a flange under the shell's neck shoulder: lifting Lumi by the head lifts the shell, not the
     servo (v4: the head was held by gravity only).
  2. camera pod (one part: holder + spring bar, v4: holder + strap + 4 x M2 + glued pin): the XIAO stack slides in from
     the side, the spring bar presses the heat sink; the pod clicks into a dock (a bore with a groove) on the chest pad.
  3. floor (snap, as v4): its key post drops into a bayonet notch of the deck and locks the deck's turn for good.
     Speaker (Adafruit 3968, 40 mm): in the head's rear cap, press-fit pocket (v4: glued, Ø28 on the floor; the LED ring is dropped). USB-C breakout: located on two pins of the floor
     and held down by the port cartridge's hood (v4: 2 x M2.5).
  4. head: the display is clamped by the cap through spring posts on the carrier plate (v4: 4 x M2); the head sits on
     a 45 deg cone of the adapter (centres it, carries its weight) and two click arms hold it down (v4: 4 x M2).
  5. outer parts: arms, tail, collar sit on keeled pegs on the shell; feet and cheeks bring their own pegs; the bow sits
     on a peg of the collar; ear inlays, ears and buttons are press fits with crush ribs (v4: all glued).

Frames as v4: Z up, +X forward, pan axis Z, body rim z = 0; the head is built in the v4 head frame (TH, PH).
"""
import math

import build123d as bd
from cadgen import model

import head_v2 as h2
import head_v4 as v4

# Camera height measured by the owner (2026-11-15): 6.0 mm including the lens, standing on the top of the XIAO stack (the SD slot,
# SD_TOP above the back of the XIAO board). v4 had 5.5 mm from the module drawing (T_CAN 12.6, "derived, not measured").
# v4 itself stays untouched: v5 sets the two numbers that derive from it before anything is built.
CAM_H, LENS_BARREL = 6.0, 0.9
v4.T_CAN = v4.SD_TOP + CAM_H - LENS_BARREL          # top of the metal can; the 0.9 mm lens ring on it is modelled by v4.stack_local
# Camera pocket (owner, 2026-11-15): 6 mm deep, the whole camera (can and lens) inside the square pocket; the top of the module (the SD
# slot, where the camera stands) lies flush on the pad's inner face, which is the stop. The pocket's floor stays where v4 had it
# (2.4 mm under the outline: window, button seat and the outside unchanged), so the pad gets 3.6 mm thicker inwards around the camera.
PAD_IN_V4 = v4.PAD_IN                               # -4.8: the rest of the chest pad keeps this face
POCKET_FLOOR = v4.PAD_IN + v4.LENS_POCKET_D         # -2.4
v4.LENS_POCKET_D = CAM_H                            # 6.0
v4.PAD_IN = POCKET_FLOOR - v4.LENS_POCKET_D         # -8.4: the camera's face of the pad (dock, pod flange, stand plate follow it)
v4.XIAO_D = v4.SD_TOP                               # pad face to the back of the XIAO board: the module top is flush with the face

GREY, WHITE, PINK, BTN_DARK = v4.GREY, v4.WHITE, v4.PINK, v4.BTN_DARK
BIG = v4.BIG
bx, cu, cz, box_w, fuse, pol, TH, PH, wbox, finish = v4.bx, v4.cu, v4.cz, v4.box_w, v4.fuse, v4.pol, v4.TH, v4.PH, v4.wbox, v4.finish
unit, ring_sector, annulus_sector = v4.unit, v4.ring_sector, v4.annulus_sector


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def rev_profile(pts):
    """revolve a closed (r, z) polygon about Z"""
    w = bd.Wire.make_polygon([bd.Vector(r, 0.0, z) for r, z in pts], close=True)
    return bd.revolve(bd.Face(w), axis=bd.Axis.Z)


def prism_z(pts, z0, z1):
    """extrude an (x, y) polygon from z0 to z1"""
    w = bd.Wire.make_polygon([bd.Vector(x, y, z0) for x, y in pts], close=True)
    return bd.extrude(bd.Face(w), amount=z1 - z0)


def slot_z(p0, p1, r, z0, z1):
    """rounded slot (stadium) between two points, extruded along Z"""
    (x0, y0), (x1, y1) = p0, p1
    L = math.hypot(x1 - x0, y1 - y0)
    a = math.degrees(math.atan2(y1 - y0, x1 - x0))
    body = bd.Box(L, 2 * r, z1 - z0) + bd.Pos(-L / 2, 0, 0) * bd.Cylinder(r, z1 - z0) + bd.Pos(L / 2, 0, 0) * bd.Cylinder(r, z1 - z0)
    return bd.Pos((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2) * bd.Rot(0, 0, a) * body


# =================================================================================================
# PRESS FITS: one peg standard for every decorative part
# A peg is round with a 45 deg keel underneath when it does not stand upright on its print bed (a horizontal round peg
# droops); the hole matches it with 0.17 mm clearance and three crush ribs that grip the peg (0.05 mm per rib).
# =================================================================================================
PEG_D, PEG_L, PEG_EMBED = 3.0, 4.0, 1.6
PEG_CLR, RIB_W, RIB_BITE = 0.17, 0.6, 0.05


def axis_loc(p, d, down=(0.0, 0.0, -1.0)):
    """frame at p with local z = d and the keel (local -y) pointing as far towards `down` (default world -z) as d allows"""
    d = unit(d)
    dd = sum(a * b for a, b in zip(down, d))
    k = tuple(down[i] - dd * d[i] for i in range(3))            # 'down' minus its component along d
    if math.sqrt(sum(c * c for c in k)) < 1e-3:
        k = (0.0, -1.0, 0.0)
    y = unit(tuple(-c for c in k))
    x = unit(cross(y, d))
    return bd.Location(bd.Plane(origin=tuple(p), x_dir=x, z_dir=d))


def teardrop(r, z0, z1, keel=True):
    c = bd.Pos(0, 0, (z0 + z1) / 2) * bd.Cylinder(r, z1 - z0)
    if not keel:
        return c
    q = r / math.sqrt(2.0)
    return c + prism_z([(-q, -q), (0.0, -r * math.sqrt(2.0)), (q, -q)], z0, z1)


def peg_local(d=PEG_D, L=PEG_L, embed=PEG_EMBED, keel=True):
    """peg along +z from -embed (inside the part that carries it) to L; the last 0.5 mm is 0.4 narrower (lead-in)"""
    body = teardrop(d / 2, -embed, L - 0.5, keel) + teardrop(d / 2 - 0.2, L - 0.5, L, keel)
    return body


def peg_hole_local(d=PEG_D, depth=PEG_L + 0.4, keel=True, ribs=True, roof=False):
    """matching hole along +z from -1 (outside the receiving part) to depth; roof=True adds a 45 deg point at +y
    (a hole that is horizontal on its print bed needs it)"""
    r = d / 2 + PEG_CLR
    h = teardrop(r, -1.0, depth, keel)
    if roof:
        h = h + bd.Rot(0, 0, 180) * teardrop(r, -1.0, depth, True)
    if ribs:
        angs = (0.0, 180.0) if (keel and roof) else ((30.0, 150.0, 270.0) if roof else (90.0, 210.0, 330.0))
        for a in angs:
            rib = bd.Pos(0, 0, depth / 2 + 0.3) * bd.Box(r - (d / 2 - RIB_BITE) + 0.1, RIB_W, depth - 0.6)
            h = h - bd.Rot(0, 0, a) * bd.Pos((r + 0.1 + d / 2 - RIB_BITE) / 2, 0, 0) * rib
    return h


# =================================================================================================
# HEIGHTS (z) of the head joint
# =================================================================================================
Z_AD0 = 52.0                       # underside of the adapter = top of the bearing tower (v4: 54; the horn now sits in a pocket)
HORN_PLAY = v4.HORN_PLAY            # 0.4 above the horn
Z_TWR_TOP = Z_AD0
NECK_GAP_R = 0.8                    # radial gap flange cone / shell shoulder (about 0.5 normal, 0.7 mm of lift)
SEAT_Z0, SEAT_Z1, SEAT_R0 = 60.0, 64.0, 17.0      # 45 deg seat cone of the head: r 17 at z 60 (foot underside) -> 13 at z 64
SEAT_CLR = 0.15
CONE_TOP = 63.2                     # top face of the cone, 0.8 under the foot's top (room under the click arms)
ARM_Z0, ARM_Z1 = 64.0, 68.0         # click arms: the catch's underside rests on the foot's top face
ARM_R0, ARM_R1, CATCH_R = 11.5, 13.1, 14.0
POST_R = 9.3                        # post core inside the click arms (10.3 came within 0.12 mm of the display plate)
ARM_ANG = 50.0                      # each arm spans 50 deg, centred on +y / -y; root at the back, catch at the front end
KEY_ANG, KEY_W = 0.0, 3.0           # key rib on the cone (front): the head only fits facing forward
CABLE_X = (-13.3, -10.3)            # display cable slot behind the post (SH1.0 12-pin plug: 14.6 x 3.6 slot)
CABLE_HW = 7.3


def shell_r_in(z):
    """inner radius of the body shell near the neck (the v4 profile, then its straight run to the opening edge)"""
    zt = v4.INS_S[-1][1]
    if z <= zt:
        return v4.r_in(z)
    r0, z0 = v4.INS_S[-1]
    return r0 + (v4.OPEN_R - r0) * (z - z0) / (v4.RIM_TOP + 1.0 - z0)


def seat_r(z):
    return SEAT_R0 - (z - SEAT_Z0)


def flange_profile():
    """(r, z) of the adapter's outer contour from the bottom up to the cone top"""
    pts = [(0.0, Z_AD0)]
    z = Z_AD0
    while True:
        r = shell_r_in(z) - NECK_GAP_R
        if r <= 21.0:
            break
        pts.append((r, z))
        z += 0.25
    z_hub = z
    pts.append((21.0, z_hub))
    pts.append((seat_r(z_hub), z_hub))
    pts.append((seat_r(CONE_TOP), CONE_TOP))
    pts.append((0.0, CONE_TOP))
    return pts


def horn_pocket():
    """the horn's own outline (vendor model) + 0.15 mm, from below the adapter to HORN_PLAY above the horn"""
    horn = [s for s in sg90_real5() if s.label.endswith("horn")][0]
    slab = horn & box_w(-30, 30, -30, 30, 52.9, 53.1)
    face = slab.faces().sort_by(bd.Axis.Z)[0]
    try:
        f2 = bd.offset(face, amount=0.15)
        f2 = f2 if isinstance(f2, bd.Face) else f2.faces()[0]
        pocket = bd.Pos(0, 0, Z_AD0 - 0.1 - f2.center().Z) * bd.extrude(f2, amount=v4.Z_SEAT4 + HORN_PLAY - Z_AD0 + 0.1, dir=(0, 0, 1))
        if pocket.volume > 50:
            return pocket
    except Exception as ex:
        print("horn pocket offset failed, using a slot:", ex)
    return slot_z((0, -16.2), (0, 16.2), 3.65, Z_AD0 - 0.1, v4.Z_SEAT4 + HORN_PLAY)


def sg90_real5():
    """the SG90 as in v4, with the horn turned 90 deg (arms along y): the display cable passes the adapter at the back"""
    out = []
    for s in v4.sg90_real4():
        if s.label.endswith(("horn", "horn_screw")):
            lab = s.label
            s = bd.Rot(0, 0, 90) * s
            s.label = lab
        if "tab_screw" in s.label:
            continue                                   # v5 clamps the tabs, the two tab screws are not used
        out.append(s)
    return out


def click_arms():
    """two in-plane arms on the post (print upright: they bend in the layer plane). Each catch reaches over the foot's
    top face; a lift is carried by the arm in bending (in-plane fibres)."""
    out, cuts = [], []
    for s in (1, -1):
        c = 90.0 * s
        a0, a1 = c - ARM_ANG / 2, c + ARM_ANG / 2          # root at the back end, catch at the front end
        root, free = (a1, a0) if s > 0 else (a0, a1)
        lo, hi = min(root, free), max(root, free)
        arm = annulus_sector(ARM_R0, ARM_R1, ARM_Z0, ARM_Z1, lo, hi)
        bridge = annulus_sector(POST_R - 0.5, ARM_R0 + 0.1, ARM_Z0 - 0.8, ARM_Z1, root - 6.0 * s, root) if s > 0 else \
            annulus_sector(POST_R - 0.5, ARM_R0 + 0.1, ARM_Z0 - 0.8, ARM_Z1, root, root + 6.0)
        cz0 = free if s > 0 else free - 9.0
        cz1 = free + 9.0 if s > 0 else free
        catch = ring_sector([(ARM_R1 - 0.1, ARM_Z0), (CATCH_R, ARM_Z0), (CATCH_R, ARM_Z0 + 0.9), (ARM_R1 - 0.1, ARM_Z0 + 0.9 + CATCH_R - ARM_R1)],
                            cz0, cz1)
        out += [arm, bridge, catch]
    return fuse(out)


@model
def head5_adapter():
    """the head's foot sits on the 45 deg cone (centres it, carries its weight); two click arms hold it down; the flange
    sits 0.7 mm under the shell's neck shoulder and takes the load when Lumi is lifted by the head. The SG90 horn turns
    it through a pocket of the horn's own shape (0.15 mm). Print upright, no supports."""
    body = rev_profile(flange_profile())
    body = body + cz(POST_R, CONE_TOP - 0.1, ARM_Z1, 0, 0) + click_arms()
    key = bd.Rot(0, 0, KEY_ANG) * prism_x_rz([(seat_r(57.6), 57.6), (seat_r(57.6) + 1.2, 57.6), (seat_r(CONE_TOP) + 1.2, CONE_TOP),
                                              (seat_r(CONE_TOP), CONE_TOP)], KEY_W)
    body = body + key
    cuts = [horn_pocket(), cz(2.0, Z_AD0 - 1, ARM_Z1 + 1, 0, 0),                                # horn screw access
            box_w(CABLE_X[0], CABLE_X[1], -CABLE_HW, CABLE_HW, Z_AD0 - 1, ARM_Z1 + 1)]
    return finish(body - fuse(cuts), "head5_adapter", GREY)


def prism_x_rz(pts, w):
    """an (r, z) polygon in the XZ half plane (x = r), extruded +-w/2 along y"""
    wire = bd.Wire.make_polygon([bd.Vector(r, 0.0, z) for r, z in pts], close=True)
    return bd.extrude(bd.Face(wire), amount=w / 2, both=True)


# =================================================================================================
# HEAD: front (foot with the seat cone), cap (crush ribs in the ear holes), display plate (spring posts), cheeks
# =================================================================================================
def foot_cuts5():
    """head frame (hc world, untilted): the foot spans hc z FOOT_Z .. FOOT_Z + FOOT_T = world z 60 .. 64"""
    zc = v4.Z_H
    z0, z1 = SEAT_Z0 - zc, SEAT_Z1 - zc
    cone = rev_profile([(0.0, z0 - 1), (seat_r(SEAT_Z0 - 1) + SEAT_CLR, z0 - 1), (seat_r(SEAT_Z1 + 1) + SEAT_CLR, z1 + 1), (0.0, z1 + 1)])
    key = bd.Rot(0, 0, KEY_ANG) * prism_x_rz([(seat_r(SEAT_Z0 - 1), z0 - 1), (seat_r(SEAT_Z0 - 1) + 1.35 + SEAT_CLR, z0 - 1),
                                              (seat_r(SEAT_Z1 + 1) + 1.35 + SEAT_CLR, z1 + 1), (seat_r(SEAT_Z1 + 1), z1 + 1)], KEY_W + 0.3)
    cable = box_w(CABLE_X[0] - 0.15, CABLE_X[1] + 0.15, -CABLE_HW - 0.15, CABLE_HW + 0.15, z0 - 1, z1 + 1)
    return cone + key + cable


CHEEK_PEG_DU = 1.4                  # cheek peg 1.4 mm forward of the disc centre (clear of the seam)
CHEEK_PEG_D, CHEEK_PEG_L = 2.5, 2.0


def cheek_peg_axis(s):
    """(point on the head sphere, inward direction) of the cheek peg, head frame (before PH)"""
    u = v4.U_SCREW + CHEEK_PEG_DU
    p = v4.f2h(u, s * math.sqrt(v4.R_H ** 2 - u ** 2), 0)
    n = unit(p)
    return tuple(v4.R_H * c for c in n), tuple(-c for c in n)


@model
def head5_front():
    f = (v4.head_shell() & TH(bx(v4.S_H, BIG, -BIG, BIG, -BIG, BIG))) + (v4.head_shell() & v4.chin_box())
    f = f - v4.front_cuts() - foot_cuts5()
    rim = [e for e in f.edges().filter_by(bd.GeomType.CIRCLE) if abs(e.radius - 35.5) < 0.05]
    rim = sorted(rim, key=lambda e: -(e.center().X * math.cos(math.radians(v4.TILT_H)) + e.center().Z * math.sin(math.radians(v4.TILT_H))))[:1]
    f = v4.soft(f, rim, (0.5, 0.35), "glass opening edge")
    holes = []
    for s in (1, -1):
        p, d = cheek_peg_axis(s)
        # the front shell prints face down: the hole axis is horizontal, so it gets a teardrop roof (keel up = -u side)
        holes.append(axis_loc(p, d, down=(1.0, 0.0, 0.0)) * peg_hole_local(CHEEK_PEG_D, 2.6, keel=False, ribs=True, roof=True))
    f = f - fuse(holes)
    return finish(PH(f), "head5_front", GREY)


EAR_RIB_BITE = 0.05


# SPEAKER IN THE HEAD (owner, 2026-11-15: Adafruit 3968, 40 mm, 4 ohm, 3 W). It does not fit in the body: the servo hangs down to z 22.2 and the
# speaker (25 mm deep, flange 3 mm) would reach z 27.5 at the floor centre (no position within 13 mm of the axis is clear; 30 tried). Behind the
# display the head is empty down to the rear wall (about 50 mm). The speaker sits in a printed CUP that stands on the back of the display
# plate (centred by a groove in the plate) and holds the flange in a counterbore with three crush ribs; the cone faces the cap's rear wall
# with about 1 mm of air, a 1.5 mm foam ring on the flange closes it. The cup is a closed back box (about 36 cm3). Every face of the cup
# prints without support (vertical walls, a 45 deg flare, the counterbore opens upwards); a pocket hanging inside the cap could not.
# Face frame: u along the face normal (towards the viewer), the rear wall is at u = -R_H.
SPK_FL_R, SPK_FL_T, SPK_BODY_R, SPK_DEPTH = 20.0, 3.0, 16.9, 25.0
SPK_U_F = -38.0                                     # front of the speaker (flange face); the cap's inner wall is at u -38.97 at r 20
CUP_RI, CUP_RO, CUP_RF = SPK_BODY_R + 0.5, SPK_BODY_R + 2.5, SPK_FL_R + 1.9   # tube inside / outside, outside of the flared top
CUP_FOOT_R = SPK_BODY_R + 2.9                      # foot at the plate end (2.4 wide: its groove in the plate stays a 2.8 mm bridge)
CUP_CB = 2.0                                        # counterbore depth: the flange sticks out 1 mm towards the cap
CUP_GROOVE_D = 0.8                                  # groove in the plate's back face that centres the cup
SPK_POCKET_CLR, SPK_RIB_BITE = 0.3, 0.1
SPK_GRILLE = (4.4, 14.0, 1.5)                       # hex pitch, radius of the pattern, hole radius (in the cap's rear wall)


def cup_face():
    """the speaker cup in the face frame"""
    u_f = v4.PL_BACK + CUP_GROOVE_D - 0.1            # front end, in the plate's groove
    u_cb = SPK_U_F + SPK_FL_T                         # counterbore floor = the flange's back face
    u_r = u_cb - CUP_CB                               # rear end
    u_fl = u_cb + (CUP_RF - CUP_RO)                   # start of the 45 deg flare
    # a 4 mm wide foot at the plate end (it prints on the bed: a 2 mm tube wall alone was too narrow for a 43 mm tall part)
    prof = [(CUP_RI, u_f), (CUP_FOOT_R, u_f), (CUP_FOOT_R, u_f - 1.0), (CUP_RO, u_f - 1.0 - (CUP_FOOT_R - CUP_RO)), (CUP_RO, u_fl),
            (CUP_RF, u_cb), (CUP_RF, u_r), (SPK_FL_R + SPK_POCKET_CLR, u_r), (SPK_FL_R + SPK_POCKET_CLR, u_cb), (CUP_RI, u_cb)]
    w = bd.Wire.make_polygon([bd.Vector(u, r, 0) for r, u in prof], close=True)
    cup = bd.revolve(bd.Face(w), axis=bd.Axis.X)
    ribs = [cu(0.6, u_r, u_cb + 0.01, *pol(a, SPK_FL_R - SPK_RIB_BITE + 0.6)) for a in (90.0, 210.0, 330.0)]
    notch = bd.Pos(u_f - 1.25, 0, -(CUP_RI + CUP_RO) / 2) * bd.Box(2.6, 3.0, 3.0)     # wire notch at the plate end, at the bottom
    return cup + fuse(ribs) - notch


def cup_groove_face():
    return cu(CUP_FOOT_R + 0.2, v4.PL_BACK - 1.0, v4.PL_BACK + CUP_GROOVE_D, 0, 0) - cu(CUP_RI - 0.2, v4.PL_BACK - 2, v4.PL_BACK + 2, 0, 0)


def cup_print():
    """the cup standing on its plate end (u up becomes z down: the front end on the bed)"""
    return bd.Rot(0, 90, 0) * cup_face()


@model
def head5_speaker_cup():
    return finish(PH(TH(cup_face())), "head5_speaker_cup", GREY)


def speaker_head():
    """the speaker as electronics (world frame): front towards the rear wall"""
    sp = v4.vendor("adafruit_3968", bd.Plane(origin=(SPK_U_F, 0, 0), x_dir=(0, 1, 0), z_dir=(1, 0, 0)), "env_speaker_3968")
    return finish(PH(TH(sp)), "env_speaker_3968", "#8250df")


@model
def head5_cap():
    """the v4 cap with the speaker grille in its rear wall. The ears' pegs carry the crush ribs."""
    pitch, rmax, rh = SPK_GRILLE
    grille = fuse([cu(rh, -50.0, SPK_U_F + 0.5, y, vv) for y, vv in h2.grille_points(pitch, rmax)])
    return finish(v4.head4_cap().shape - PH(TH(grille)), "head5_cap", GREY)


POST_PRELOAD = 0.3                  # posts reach 0.3 mm past the standoff ends: the spring tongues give, the display is clamped
POST_PIN_D, POST_PIN_L = 1.4, 2.0   # pin into the M2 standoff's threaded bore (locates, does not thread)
TONGUE_T, TONGUE_L, TONGUE_W, TONGUE_SLOT = 1.5, 9.0, 7.0, 1.0


@model
def head5_plate():
    """v4 carrier plate without screws: each post stands on a spring tongue (cut free in the plate, thinned to 1.5 mm,
    bends out of the plate: in-plane fibres) and ends in a pin that enters the display's standoff. The cap's spigot
    presses the plate forward: the display is clamped between the glass lip and the posts."""
    PL_BACK, PL_FRONT, END = v4.PL_BACK, v4.PL_FRONT, v4.STANDOFF_END_U
    plate = bx(PL_BACK, PL_FRONT, -BIG, BIG, -BIG, BIG) & v4.ball(v4.RI_H - 0.3)
    posts = fuse([cu(v4.POST_D / 2, PL_FRONT - 0.2, END + POST_PRELOAD, y, v) + cu(POST_PIN_D / 2, END, END + POST_PRELOAD + POST_PIN_L, y, v)
                  for y, v in v4.POSTS])
    cuts = []
    for y, v in v4.POSTS:
        a = math.atan2(v, y)                                   # tongue root towards the plate centre
        ry, rv = math.cos(a), math.sin(a)
        L, W = TONGUE_L, TONGUE_W
        cy, cv = y - ry * (L / 2 - 3.0), v - rv * (L / 2 - 3.0)
        ang = math.degrees(a)
        u_slot = (bd.Pos(0, cy, cv) * bd.Rot(ang, 0, 0) * (bx(PL_BACK - 1, PL_FRONT + 1, -L / 2, L / 2 + TONGUE_SLOT, -(W / 2 + TONGUE_SLOT), W / 2 + TONGUE_SLOT)
                                                         - bx(PL_BACK - 2, PL_FRONT + 2, -BIG, L / 2, -W / 2, W / 2)))
        cuts.append(u_slot)
        thin = bd.Pos(0, cy, cv) * bd.Rot(ang, 0, 0) * bx(PL_BACK + TONGUE_T, PL_FRONT + 0.01, -L / 2, L / 2, -W / 2, W / 2)
        cuts.append(thin - cu(v4.POST_D / 2 + 0.01, PL_BACK, PL_FRONT + 1, y, v))
    ang = math.degrees(math.atan2(h2.HDR12_VENDOR[1], h2.HDR12_VENDOR[0]))
    sy, sv = pol(ang, 34.5)
    cuts.append(bd.Pos(0, sy, sv) * bd.Rot(ang, 0, 0) * bx(PL_BACK - 1, PL_FRONT + 1, -2.75, 2.75, -7.0, 7.0))
    cuts.append(cup_groove_face())                                # centres the speaker cup
    body = (TH(plate - fuse(cuts) + posts)) & wbox(v4.FOOT_Z + v4.FOOT_T + 0.6)
    return finish(PH(body), "head5_plate", GREY)


@model
def head5_cheek():
    p, d = cheek_peg_axis(1)
    c = v4.cheek_loc(1) * v4.cheek_local()
    peg = axis_loc(p, d) * bd.Pos(0, 0, -0.6) * peg_local(CHEEK_PEG_D, CHEEK_PEG_L + 0.6, embed=1.2, keel=False)
    return finish(PH(c + peg), "head5_cheek", PINK)


EAR_POCKET_RIBS = ((0.0, 1.0), (180.0, 1.0), (60.0, 1.0), (120.0, 1.0), (240.0, 1.0), (300.0, 1.0))


@model
def head5_ear_outer():
    """v4 ear with six crush ribs on the wall of the inlay pocket: the pink inlay presses in, no glue"""
    return finish(PH(v4.ear_loc() * _ear5_local()), "head5_ear_outer", WHITE)


def board_vendor5():
    return v4.board_vendor4()




# =================================================================================================
# BEARING TOWER: clamps the SG90 by its two tabs (no tab screws) and clicks into the deck with four snap pegs
# =================================================================================================
Z_DECK_TOP, Z_LEDGE, Z_TAB = v4.Z_BRK_TOP, v4.Z_LEDGE, v4.Z_TAB4
TAB_CLR = 0.1
TPEG_NECK_R, TPEG_BULB_R = 1.1, 1.6
TPEG_Z = (Z_LEDGE + 0.15, Z_LEDGE + 0.65, Z_DECK_TOP - 1.55, Z_DECK_TOP - 1.45)    # tip, bulb start, bulb top, neck start
TONGUE5_EDGE, TONGUE5_W, TONGUE5_L, TONGUE5_FREE = 1.15, 1.2, 8.0, 2.0


def tower_peg():
    z_tip, z_b0, z_b1, z_n = TPEG_Z
    return rev_profile([(0.0, z_tip), (TPEG_BULB_R - 0.5, z_tip), (TPEG_BULB_R, z_b0), (TPEG_BULB_R, z_b1), (TPEG_NECK_R, z_n),
                        (TPEG_NECK_R, Z_DECK_TOP + 0.4), (0.0, Z_DECK_TOP + 0.4)])


def front_clamp():
    """45 deg gusset from the tower wall down onto the front servo tab (prints without support with the tower flipped,
    and stays out of the horn's sweep, r < 16.4 above z 50.2)"""
    z_tab = Z_TAB + TAB_CLR
    z_top = Z_TWR_TOP - 0.4                                     # stays under the adapter
    r_top = 9.0 + (z_top - z_tab - 2.0)                         # where the 45 deg top edge reaches z_top
    pts = [(9.0, z_tab), (v4.TOWER_RI + 0.3, z_tab), (v4.TOWER_RI + 0.3, z_top), (r_top, z_top), (9.0, z_tab + 2.0)]
    return prism_x_rz(pts, 3.0)


@model
def body5_tower():
    t = cz(v4.TOWER_RO, Z_DECK_TOP, Z_TWR_TOP, 0, 0) - cz(v4.TOWER_RI, Z_DECK_TOP - 1, Z_TWR_TOP + 1, 0, 0)
    t = t - box_w(-BIG, -15.8, -6.6, 6.6, Z_DECK_TOP - 1, Z_TAB + TAB_CLR)        # back tab: the wall above it clamps it
    t = t + front_clamp()
    t = t - fuse([cz(SCREW_HEAD_R, Z_DECK_TOP - 1, Z_TAB + SCREW_HEAD_H, x, 0) for x in servo_screw_x()])   # room for the servo screw heads
    pegs = [bd.Pos(*pol(a, v4.TOWER_PEG_R), 0) * tower_peg() for a in v4.TOWER_PEGS]
    return finish(t + fuse(pegs), "body5_tower", GREY)


def tower_snap_cuts():
    """in the deck: per peg a D-shaped hole in the top half (a tongue on the outer side bites 0.45 into the bulb), a
    cavity in the bottom half for the bulb, and the U-slot that frees the tongue (it bends in the deck plane)"""
    z_mid = TPEG_Z[3] + 0.05                                    # tongue underside just above the bulb's top
    out = []
    for a in v4.TOWER_PEGS:
        e, w, L, fr = TONGUE5_EDGE, TONGUE5_W, TONGUE5_L, TONGUE5_FREE
        top = cz(TPEG_BULB_R + 0.05, z_mid, Z_DECK_TOP + 1, 0, 0) - box_w(e, BIG, -BIG, BIG, z_mid - 1, Z_DECK_TOP + 2)
        cav = cz(TPEG_BULB_R + 0.2, Z_LEDGE - 1, z_mid + 0.01, 0, 0)
        u = box_w(e, e + w + 0.8, -L, fr + 0.8, z_mid, Z_DECK_TOP + 1) - box_w(e - 1, e + w, -BIG, fr, z_mid - 1, Z_DECK_TOP + 2)
        loc = bd.Pos(*pol(a, v4.TOWER_PEG_R), 0) * bd.Rot(0, 0, a)
        out.append(loc * (top + cav + u))
    return fuse(out)


# =================================================================================================
# DECK: v4 bayonet past the fins, then a spring arm clicks past a tooth on each fin; the floor's key post later locks it
# =================================================================================================
BRK_R5 = 37.0                       # v4 37.3: 0.4 mm inside the fin teeth (r 37.4)
TOOTH_R, TOOTH_H = 37.4, 2.6
DET_R0, DET_R1, DET_SLOT = 35.8, 37.0, 1.1
DET_BUMP_R, DET_BUMP_AT = 1.0, 5.0   # round bump (r 1) centred 5 deg past the fin (0.25 mm clear of the tooth); reaches r 37.85 (< 37.9 bottom opening)
DET_SIDE = {155: -1, 70: 1, -70: -1}    # which side of the bump the arm's root is (inside the deck outline)
# cable opening (2026-11-15): one rounded opening that joins the servo cutout at its front corner, square to its edges (no slivers).
# A soldered cable (servo, display, speaker) is laid in from the cutout side. x from the end of the wiring board's rails (4.7) to
# 11.0; it stays inside the tower (r < 18.3) and 6 mm from the servo screw. It replaces the closed slot and the angled channel.
CABLE_OPEN = (5.2, 11.0, -12.5, -6.0, 1.5)     # x0, x1, y0, y1 (y1 reaches 0.7 into the cutout), radius of the two far corners
# servo screws (owner, 2026-11-15): the SG90's own self-tapping screws through the tab holes into the deck, each in a 3 mm boss
# under the deck (thread length about 6 mm). Pilot Ø1.6 for the screws of about Ø2.0 (not measured).
SERVO_PILOT_R, SERVO_BOSS_R, SERVO_BOSS_H = 0.8, 2.4, 3.0
SCREW_HEAD_R, SCREW_HEAD_H = 2.3, 1.9          # pocket in the tower above each screw head (head assumed <= Ø4.0 x 1.6)


def servo_screw_x():
    xc = v4.XS * (v4.SV["L"] / 2 - v4.SV["shaft_off"])
    return [xc + sx * v4.SV["hole_pitch"] / 2 for sx in (-1, 1)]


def servo_cutout(z0, z1):
    xc = v4.XS * (v4.SV["L"] / 2 - v4.SV["shaft_off"])
    return box_w(xc - (v4.SV["L"] + 1.0) / 2, xc + (v4.SV["L"] + 1.0) / 2, -(v4.SV["Wd"] + 1.0) / 2, (v4.SV["Wd"] + 1.0) / 2, z0, z1)


def servo_bosses():
    b = fuse([cz(SERVO_BOSS_R, Z_LEDGE - SERVO_BOSS_H, Z_LEDGE + 0.1, x, 0) for x in servo_screw_x()])
    return b - servo_cutout(Z_LEDGE - SERVO_BOSS_H - 1, Z_LEDGE + 1)


# slit from the opening to the nearest deck edge (owner, 2026-11-15): the front notch at x 15 is 4 mm away. The cable slides in
# sideways through the 2.5 mm slit and is held in the opening (a flat 3-wire servo cable goes in edge-on, loose wires one by one).
# A V lead-in at the edge. It stays inside the tower (r < 18.3), clear of the -70 deg tower peg.
CABLE_SLIT_Y, CABLE_SLIT_W, CABLE_SLIT_LEAD = -9.5, 2.5, 1.3


def cable_opening(z0, z1):
    x0, x1, y0, y1, r = CABLE_OPEN
    ye = -(v4.SV["Wd"] + 1.0) / 2                     # the cutout's edge: the opening's top runs flush with it (no step)
    xe_cut = v4.XS * (v4.SV["L"] / 2 - v4.SV["shaft_off"]) + (v4.SV["L"] + 1.0) / 2
    hole = (box_w(x0, x1, y0 + r, ye, z0, z1) + box_w(x0 + r, x1 - r, y0, ye, z0, z1)
            + cz(r, z0, z1, x0 + r, y0 + r) + cz(r, z0, z1, x1 - r, y0 + r)
            + box_w(x0, xe_cut, ye - 0.1, y1, z0, z1))     # overlap into the cutout only (no coincident faces)
    yc, h, xe = CABLE_SLIT_Y, CABLE_SLIT_W / 2, v4.BRK_NOTCH[0]
    pts = [(x1 - 0.5, yc - h), (xe - CABLE_SLIT_LEAD, yc - h), (xe + 0.6, yc - h - CABLE_SLIT_LEAD - 0.6),
           (xe + 0.6, yc + h + CABLE_SLIT_LEAD + 0.6), (xe - CABLE_SLIT_LEAD, yc + h), (x1 - 0.5, yc + h)]
    return hole + prism_z(pts, z0, z1)
KEY_POST_ANG = 70.0 + v4.BAYO      # the floor's key post rises into the deck's bayonet notch at 100 deg


def detent_arms():
    """returns (cuts, adds) for the three arms"""
    cuts, adds = [], []
    for f in v4.FIN_ANG:
        b = f + DET_BUMP_AT
        if DET_SIDE[f] < 0:
            free, root = b + 2.0, b - 16.5
            cuts.append(annulus_sector(DET_R0 - DET_SLOT, DET_R0, Z_LEDGE - 1, Z_DECK_TOP + 1, root + 2.0, free + 0.9))
            # the -70 arm ends 0.5 deg short of the deck's flat front edge: a 0.9 deg gap left a wedge under one line wide between them,
            # so the gap runs on to the edge
            end = free + (6.0 if f == -70 else 0.9)
            cuts.append(annulus_sector(DET_R0 - DET_SLOT, BIG, Z_LEDGE - 1, Z_DECK_TOP + 1, free, end))
        else:
            free, root = b - 2.0, b + 16.5
            cuts.append(annulus_sector(DET_R0 - DET_SLOT, DET_R0, Z_LEDGE - 1, Z_DECK_TOP + 1, free - 0.9, root - 2.0))
            cuts.append(annulus_sector(DET_R0 - DET_SLOT, BIG, Z_LEDGE - 1, Z_DECK_TOP + 1, free - 0.9, free))
        adds.append(cz(DET_BUMP_R, Z_LEDGE, Z_DECK_TOP, *pol(b, BRK_R5 - 0.15)))
    return cuts, adds


BOARD_CLICK = {"amp": (26.0, 28.5), "dist": (-27.0, -24.5)}      # y band of the click tongue for each board


def board_clicks():
    """a tongue in the top half of the deck (bends up, out of the deck plane: in-plane fibres) with a barb that drops
    behind the board's open (+x) end once it is slid home. Returns (cuts, adds)."""
    cuts, adds = [], []
    for name, (y0, y1) in BOARD_CLICK.items():
        p = v4.DECK_PARTS[name]
        xe = p["c"][0] + p["size"][0] / 2                      # board's +x edge
        zb_bot = Z_LEDGE - v4.PAD - p["t"]                     # board underside
        t0, L = xe + 0.2, 11.0
        cuts.append(box_w(t0 - 0.8, t0 + L + 0.0, y0 - 0.8, y1 + 0.8, Z_LEDGE - 1, Z_DECK_TOP - 1.2) )   # free the tongue below
        cuts.append(box_w(t0 - 0.8, t0 + L, y0 - 0.8, y0, Z_LEDGE - 1, Z_DECK_TOP + 1))                    # side slots
        cuts.append(box_w(t0 - 0.8, t0 + L, y1, y1 + 0.8, Z_LEDGE - 1, Z_DECK_TOP + 1))
        cuts.append(box_w(t0 - 0.8, t0, y0 - 0.8, y1 + 0.8, Z_LEDGE - 1, Z_DECK_TOP + 1))                  # free end
        barb = prism_y_xz([(t0, Z_DECK_TOP - 1.2), (t0 + 2.6, Z_DECK_TOP - 1.2), (t0 + 0.35, zb_bot + 0.4), (t0, zb_bot + 0.4)], y0, y1)
        adds.append(barb)
    return cuts, adds


def prism_y_xz(pts, y0, y1):
    w = bd.Wire.make_polygon([bd.Vector(x, y0, z) for x, z in pts], close=True)
    return bd.extrude(bd.Face(w), amount=y1 - y0, dir=(0, 1, 0))


@model
def body5_deck():
    p = cz(BRK_R5, Z_LEDGE, Z_DECK_TOP, 0, 0) & box_w(-BIG, v4.BRK_FRONT_X, -BIG, BIG, Z_LEDGE - 1, Z_DECK_TOP + 1)
    p = p - box_w(v4.BRK_NOTCH[0], BIG, -v4.BRK_NOTCH[1], v4.BRK_NOTCH[1], Z_LEDGE - 1, Z_DECK_TOP + 1)
    adds = []
    for part in v4.DECK_PARTS.values():
        adds += v4.rails(part, Z_LEDGE, -1)
    det_cuts, det_adds = detent_arms()
    clk_cuts, clk_adds = board_clicks()
    p = p + fuse(adds) + servo_bosses()
    SV = v4.SV
    xc = v4.XS * (SV["L"] / 2 - SV["shaft_off"])
    cuts = [bd.Pos(xc, 0, (Z_LEDGE + Z_DECK_TOP) / 2) * bd.Box(SV["L"] + 1.0, SV["Wd"] + 1.0, v4.BRK_T + 2)]
    cuts.append(cable_opening(Z_LEDGE - 1, Z_DECK_TOP + 1))
    for x in servo_screw_x():
        cuts.append(cz(SERVO_PILOT_R, Z_LEDGE - SERVO_BOSS_H - 1, Z_DECK_TOP + 1, x, 0))
    for a in v4.FIN_ANG:
        cuts.append(bd.Rot(0, 0, a + v4.BAYO) * box_w(v4.FIN_IN - 0.5, BIG, -v4.BAYO_NOTCH_W / 2, v4.BAYO_NOTCH_W / 2, Z_LEDGE - 1, Z_DECK_TOP + 1))
    p = p - fuse(cuts) - tower_snap_cuts() - fuse(det_cuts) - fuse(clk_cuts)
    p = p + fuse(det_adds) + fuse(clk_adds)
    return finish(p, "body5_deck", GREY)


# =================================================================================================
# BODY SHELL: v4 outline; fins with a tooth; camera dock on the chest pad; pegs for the outer parts; deeper button seats
# =================================================================================================
def fin5(a):
    f = v4.fin(a)
    zt = Z_LEDGE
    tooth = bd.Rot(0, 0, a) * box_w(TOOTH_R, v4.r_in(zt + TOOTH_H) + 1.5, -2.0, 2.0, zt - 0.5, zt + TOOTH_H)
    return f + tooth


# ---- camera dock (camera frame: z = outward lens axis, x = down the slope, lens on the origin) ----------------------
DOCK_FACE = v4.PAD_IN - 3.5         # face of the boss inside the chest
DOCK_R = 13.75                      # bore for the pod's flange (r 13.6)
DOCK_BOSS_R = 17.0
GROOVE_R, GROOVE_HALF = DOCK_R + 0.95, 32.0
FL_R, FL_T = 13.6, 2.0              # pod flange
STACK_HX = v4.XIAO_H / 2 + 0.3 + 0.15     # stack opening (camera frame), x half width
STACK_Y1 = v4.STACK_OFF[1] + v4.XIAO_W / 2 + 0.3 + 0.15


USB_CH_HW, USB_PLUG_TOP = 4.9, 5.0             # half width of the plug channel; top of the plug above the back of the XIAO board (v4.usb_plug_local)
DOCK_WALL_LEAN = 0.47                # tan 25 deg: the up-slope wall of the stack's gap leans back, so it faces less than 45 deg downwards
                                    # when the shell (or the stand) prints upright; a square wall faced 68 deg down and started in mid-air


def pad5_solid():
    """v4's chest pad with v4's inner face (-4.8); the thicker camera zone is the dock boss below, which runs on to this face"""
    h = 1.0 - PAD_IN_V4
    zc = (PAD_IN_V4 + 1.0) / 2
    a = bd.Pos(0, 0, zc) * bd.Cylinder(14.0, h)
    b = bd.Pos(v4.BTN_X[2] / 2, 0, zc) * bd.Box(v4.BTN_X[2], 14.0, h)
    c = bd.Pos(v4.BTN_X[2], 0, zc) * bd.Cylinder(7.0, h)
    return (v4.cam_loc() * (a + b + c)) & v4.outer_rev()


def dock_boss_local():
    top = PAD_IN_V4 + 0.3                            # the 45 deg cone runs from the dock face on to the v4 pad face
    boss = rev_profile([(0.0, DOCK_FACE), (DOCK_BOSS_R, DOCK_FACE), (DOCK_BOSS_R + (top - DOCK_FACE), top), (0.0, top)])
    boss = boss - cz(DOCK_R, DOCK_FACE - 1, v4.PAD_IN, 0, 0)
    z0, z1 = DOCK_FACE - 1, v4.PAD_IN + 0.01
    xb = lambda z: -STACK_HX - DOCK_WALL_LEAN * (z - DOCK_FACE)
    gap = prism_y_xz([(xb(z0), z0), (STACK_HX, z0), (STACK_HX, z1), (xb(z1), z1)], -BIG, STACK_Y1)
    # channel for the USB-C plug at the stack's +y end: with the 6 mm camera pocket the boss face lies 0.5 mm into the plug's path
    zb = v4.cam_dims()[2]
    plug = box_w(-USB_CH_HW, USB_CH_HW, STACK_Y1 - 1.0, BIG, DOCK_FACE - 1.0, zb + USB_PLUG_TOP + 0.4)
    return boss - gap - plug


def dock_cuts_local():
    zf0 = v4.PAD_IN - FL_T
    g = [annulus_sector(DOCK_R - 0.05, GROOVE_R, zf0 - 0.05, v4.PAD_IN - 0.15, c - GROOVE_HALF, c + GROOVE_HALF) for c in (0.0, 180.0)]
    lens = [bd.Pos(0, 0, v4.PAD_IN + (v4.LENS_POCKET_D - 0.3) / 2) * bd.Box(9.4, 9.4, v4.LENS_POCKET_D + 0.3),
            bd.Pos(0, 0, -1.5) * bd.Cylinder(3.6, 2.0),
            bd.Pos(v4.MIC_LOCAL[0], v4.MIC_LOCAL[1], 0) * bd.Cylinder(v4.MIC_HOLE_D / 2, 30.0)]
    return fuse(g + lens)


BTN_SEAT_D = 2.0                    # v4 0.9: the buttons press in with crush ribs, no glue


def button_seat_local():
    r = v4.BTN_D / 2 + 0.1
    s = bd.Pos(0, 0, (3.1 - BTN_SEAT_D) / 2) * bd.Cylinder(r, 3.1 + BTN_SEAT_D)
    ribs = [bd.Rot(0, 0, a) * bd.Pos(r - 0.075, 0, -BTN_SEAT_D / 2 + 0.2) * bd.Box(0.35, RIB_W, BTN_SEAT_D - 0.4) for a in (90, 210, 330)]
    return s - fuse(ribs)


# ---- pegs for the outer parts (on the shell; each part's pegs are parallel to its push-on direction) ------------------
def surface_hit(p, d, lo=-30.0, hi=30.0):
    """point where the line p + s d crosses the body's outer surface (r = r_out(z)), by bisection on s"""
    f = lambda s: math.hypot(p[0] + s * d[0], p[1] + s * d[1]) - v4.r_out(p[2] + s * d[2])
    a, b = lo, hi
    fa = f(a)
    for _ in range(80):
        m = (a + b) / 2
        fm = f(m)
        if (fm > 0) == (fa > 0):
            a, fa = m, fm
        else:
            b = m
    s = (a + b) / 2
    return tuple(p[i] + s * d[i] for i in range(3))


ARM_PEG_T = (0.22, 0.78)
TAIL_PEG_Y = 4.5
COLLAR_PEG_ANG, COLLAR_PEG_R, COLLAR_PEG_L = (60.0, 180.0, 300.0), 26.0, 3.0
FOOT_PEG_DT = 3.6                    # feet: two pegs, +-3.6 mm sideways of the contact centre
BOW_PEG_D, BOW_PEG_L = 2.5, 3.0


def arm_pegs():
    """(point on the shell, outward direction) for the left arm; mirror y for the right one"""
    d = v4.arm_dir()
    out = []
    for t in ARM_PEG_T:
        c = v4.arm_point(t)
        out.append((surface_hit(c, d, 0.0, 20.0), tuple(-x for x in d)))
    return out


def tail_pegs():
    d = v4.tail_dir()
    cx = -(v4.r_out(v4.TAIL_Z) + 4.5)
    return [(surface_hit((cx, y, v4.TAIL_Z), d, 0.0, 20.0), tuple(-x for x in d)) for y in (-TAIL_PEG_Y, TAIL_PEG_Y)]


def collar_pegs():
    out = []
    for a in COLLAR_PEG_ANG:
        x, y = pol(a, COLLAR_PEG_R)
        out.append(((x, y, v4.z_body(COLLAR_PEG_R)), (0.0, 0.0, 1.0)))
    return out


def foot_pegs():
    """(point on the shell, inward direction): the pegs are on the foot and go into holes in the shell"""
    az = math.radians(30.0)
    r = v4.r_out(v4.PAW_Z) + 3.0
    cx, cy = r * math.cos(az), r * math.sin(az)
    n = v4.out_normal(cx, cy, v4.PAW_Z + 1.5)
    d = tuple(-c for c in n)
    tx, ty = -math.sin(az), math.cos(az)
    out = []
    for s in (-1, 1):
        p = (cx + s * FOOT_PEG_DT * tx, cy + s * FOOT_PEG_DT * ty, v4.PAW_Z + 1.5)
        out.append((surface_hit(p, d, 0.0, 20.0), d))
    return out


def bow_peg():
    """(point on the collar's front, outward direction along -BOW_DIR): at the collar band's mid height (the bow's own
    centre is 2.5 mm lower, over the shoulder), inside the bow's knot"""
    d = tuple(-c for c in v4.BOW_DIR)
    zc, rad = (v4.COLLAR_Z[1] + 55.4) / 2, (v4.COLLAR_Z[1] - 55.4) / 2
    z = zc - 0.5
    r = (v4.COLLAR_R - rad) + math.sqrt(rad ** 2 - (z - zc) ** 2) - 0.15
    return (r, 0.0, z), d


def mirror_peg(pd):
    (p, d) = pd
    return ((p[0], -p[1], p[2]), (d[0], -d[1], d[2]))


def shell_pegs():
    pegs = []
    for pd in arm_pegs():
        for q in (pd, mirror_peg(pd)):
            pegs.append(axis_loc(*q) * peg_local())
    for q in tail_pegs():
        pegs.append(axis_loc(*q) * peg_local())
    for q in collar_pegs():
        pegs.append(axis_loc(*q) * peg_local(L=COLLAR_PEG_L, keel=False))
    return fuse(pegs)


def foot_holes():
    hs = []
    for pd in foot_pegs():
        for (p, d) in (pd, mirror_peg(pd)):
            back = tuple(p[i] - d[i] * 1.0 for i in range(3))
            hs.append(axis_loc(back, d) * peg_hole_local(depth=PEG_L + 1.5, keel=True, roof=True))
    return fuse(hs)


@model
def body5_shell():
    outer, inner = v4.outer_rev(), v4.inner_rev()
    body = outer - inner
    body = body + (fuse([fin5(a) for a in v4.FIN_ANG]) & outer) + pad5_solid()
    body = body + ((v4.cam_loc() * dock_boss_local()) & outer)
    cuts = list(v4.snap_cuts_shell())
    cuts.append(v4.cam_loc() * dock_cuts_local())
    cuts += [v4.surf_loc(z) * button_seat_local() for z in v4.BTN_Z]
    cuts.append(v4.prism_x(v4.gable(v4.PORT_HW, -1.0, v4.PORT_ZS), -70.0, v4.PORT_DOOR_X))
    cuts.append(foot_holes())
    body = body - fuse(cuts)
    return finish(body + shell_pegs(), "body5_shell", GREY)


# =================================================================================================
# FLOOR: v4 snap floor without the XL4015, speaker seat, grille and LED window; key post; USB-C locating pins
# =================================================================================================
SNAP_ANG5 = (0.0, 125.0, 235.0)     # v4 (0, 90, 270): the key post needs 100 deg
RET_LUG_ANG = (10.0, 100.0, 250.0)
RET_TURN = 14.0                     # the retainer goes in turned back by this much, then turns until its lugs stop
RET_R0, RET_R1 = 16.4, 22.6
RET_Z0, RET_Z1 = 5.15, 6.6
LUG_R1, LUG_HALF = 25.4, 4.0
HOOK_LIP_Z = (RET_Z1 + 0.1, RET_Z1 + 1.7)


def key_post():
    h = math.degrees(2.3 / 36.0)
    z0, z1 = v4.Z_FT - 0.2, Z_LEDGE + 2.0
    post = annulus_sector(35.1, 37.1, z0, z1, KEY_POST_ANG - h, KEY_POST_ANG + h)
    tip = annulus_sector(35.1, 37.1, z1 - 0.8, z1 + 0.01, KEY_POST_ANG - h, KEY_POST_ANG + h) - \
        annulus_sector(35.4, 36.8, z1 - 0.8, z1 + 1, KEY_POST_ANG - h + 0.8, KEY_POST_ANG + h - 0.8)
    gusset = ring_sector([(30.0, z0), (35.15, z0), (35.15, z0 + 5.15)], KEY_POST_ANG - 1.5, KEY_POST_ANG + 1.5)   # 45 deg foot
    return (post - tip) + gusset


def retainer_hooks():
    """per lug: a post (the stop) and a lip that reaches back over the lug's path (3.4 mm overhang, flat underside)"""
    out = []
    for a in RET_LUG_ANG:
        stop = annulus_sector(RET_R1 + 0.3, LUG_R1 + 0.9, v4.Z_FT - 0.2, HOOK_LIP_Z[1], a + LUG_HALF + 0.2, a + LUG_HALF + 4.2)
        lip = annulus_sector(RET_R1 + 0.3, LUG_R1 + 0.9, HOOK_LIP_Z[0], HOOK_LIP_Z[1], a - LUG_HALF + 1.0, a + LUG_HALF + 0.3)
        out += [stop, lip]
    return fuse(out)


def port_bay_adds5():
    """v4 cheeks, posts and zip-tie bar; the two posts now end in pins for the breakout's holes (no screws)"""
    out = [v4.port_bay_adds()]
    for sg in (-1, 1):
        x, y = v4.USBC_XF + v4.USBC_HOLE_BACK, sg * v4.USBC_HOLE_Y
        pin = cz(USB_PIN_R, v4.USBC_Z - 0.1, v4.USBC_Z + 1.6 + 0.6, x, y)
        ribs = [bd.Pos(x, y, 0) * bd.Rot(0, 0, a) * box_w(USB_PIN_R - 0.1, USB_HOLE_R + RIB_BITE, -RIB_W / 2, RIB_W / 2, v4.USBC_Z, v4.USBC_Z + 1.6)
                for a in (90.0, 210.0, 330.0)]
        out += [pin] + ribs
    return fuse(out)


USB_HOLE_R, USB_PIN_R = 1.25, 1.12      # breakout's Ø2.5 holes; pins Ø2.24 with 3 crush ribs that bite 0.05 (press fit, no screws)


@model
def body5_floor():
    z0 = v4.Z_FT - v4.FLOOR_T
    p = cz(v4.FLOOR_R, z0, v4.Z_FT, 0, 0) + cz(v4.FLANGE_R, z0, z0 + v4.FLANGE_T, 0, 0)
    gap = math.degrees(v4.SNAP_SLOT / 36.5)
    r_slot = v4.FLOOR_R - v4.SNAP_T
    cuts = []
    for a in SNAP_ANG5:
        a0, a1 = a - v4.SNAP_ARC / 2, a + v4.SNAP_ARC / 2
        cuts.append(annulus_sector(r_slot - v4.SNAP_SLOT, r_slot, z0 - 1, v4.Z_FT + 1, a0, a1 + gap))
        cuts.append(annulus_sector(r_slot - v4.SNAP_SLOT, v4.FLANGE_R + 1, z0 - 1, v4.Z_FT + 1, a1, a1 + gap))
    p = p + port_bay_adds5() - fuse(cuts)
    bumps = [ring_sector(v4.SNAP_BUMP, a + v4.SNAP_ARC / 2 - v4.SNAP_BUMP_ARC, a + v4.SNAP_ARC / 2 - 0.3) for a in SNAP_ANG5]
    p = p + fuse(bumps) + key_post()
    return finish(p, "body5_floor", WHITE)


# =================================================================================================
# CAMERA POD: one part. The XIAO stack slides in from the -y end (pin headers point backwards through the open back)
# without touching anything (v5.0 had a 1.4 mm spring bar with ramps that the heat sink had to be forced over: it bent across
# the print layers and broke after a few insertions). It is held by a separate rigid LOCK KEY (body5_lock) that slides in
# afterwards behind the heat sink along two rails: a plate behind the heat sink and a gate that closes the -y end of the stack
# path. The flange clicks into the chest dock with two in-plane arms; the lens can in its pocket then locks the stack.
# =================================================================================================
FL_ARM_R0, FL_ARM_R1, FL_CATCH_R = 12.3, FL_R, 14.2     # v5.0: 12.1 / 14.5 (arm 1.5 thick, catch overlap 0.75 over the dock bore): about 1.4 % strain
FL_ARM_A0, FL_ARM_A1 = -40.0, 28.0                      # root and free-end angle from the arm's centre line (v5.0: -28 .. 28; the catch stays at +19 .. +28, the dock is unchanged)
FL_SLOT = 1.2
LEVER_LEN = 4.0
WALL_BUMP = 0.4

# lock key (stack frame, z up towards the lens): plate behind the heat sink, in a channel between the rails
KEY_W, KEY_T, KEY_GAP = 10.0, 1.2, 0.25         # plate width (= heat sink width: the wires leave beside it), thickness, air to the heat sink's back
KEY_CLR, KEY_FLOOR, KEY_UNDER = 0.2, 0.8, 0.15  # channel clearance per side, floor of the end beams, air under the plate
RAIL_T, GATE_T, END_STOP = 1.0, 1.2, 1.0
BUMP_Y = (-10.35, -1.0, 7.5)                    # side crush bumps along the stack (0.1 mm bite each): grip in x, no rocking about z
GATE_RIB_BITE = 0.5                             # two ribs on the gate push the board 0.45 mm towards +y, against the wall of the lens pocket
LOCK_BITE = 0.15                                # the pad on the key presses the heat sink 0.15 mm: the can sits on the floor of its pocket, no play along the lens axis
KEY_RIB_W, KEY_RIB_OUT = 0.9, 0.25              # crush ribs on the plate's edges: 0.05 mm bite into the channel wall


def key_levels():
    """z of the key's top, bottom, the floor under it and the back face of the pod (stack frame)"""
    _, _, _, zs = v4.cam_dims()
    z_kt = zs - KEY_GAP
    z_kb = z_kt - KEY_T
    z_fl = z_kb - KEY_UNDER
    return z_kt, z_kb, z_fl, z_fl - KEY_FLOOR


def pod_frame_stack():
    """everything that holds the stack, in the stack frame (camera frame minus STACK_OFF)"""
    xw, xh, zb, zs = v4.cam_dims()
    z_kt, z_kb, z_fl, zk = key_levels()
    z_f0 = v4.PAD_IN - FL_T
    ow = xh + v4.CR_WALL
    hw = KEY_W / 2 + KEY_CLR
    y0, y_end = -(xw + v4.CR_WALL), xw + v4.TOWER_L
    walls = box_w(-ow, ow, y0, xw + v4.CR_WALL, zk, z_f0 + 0.1) - box_w(-xh, xh, -BIG, BIG, zk - 1, z_f0 + 2)
    stops = [box_w(sg * v4.USB_GAP, sg * ow, xw, xw + v4.CR_WALL, zb, z_f0 + 0.1) for sg in (-1, 1)]
    towers = [box_w(sg * v4.USB_GAP, sg * ow, xw, y_end, zk, zb + 4.0) for sg in (-1, 1)]
    # end beams carry the key's channel: through at the -y end (the key comes in there), blind (1 mm stop) at the +y end
    beam_p = box_w(-ow, ow, xw, y_end, zk, z_kt) - box_w(-hw, hw, xw - 1.0, y_end - END_STOP, z_fl, z_kt + 1.0)
    beam_m = box_w(-ow, ow, y0, y0 + 2.6, zk, z_kt) - box_w(-hw, hw, y0 - 1.0, y0 + 3.6, z_fl, z_kt + 1.0)
    rails = [box_w(sg * hw, sg * (hw + RAIL_T), y0, y_end, zk, z_kt) for sg in (-1, 1)]     # guide the key all along, stiffen the frame
    bumps = [cz(WALL_BUMP + 0.3, zb + 0.05, zb + 5.6, sg * (xh + 0.3), yb) for sg in (-1, 1) for yb in BUMP_Y]    # v5.0 had one pair at the -y end: the board could rock
    push = bd.Pos(0, y_end - END_STOP / 2, (z_kb + z_kt) / 2) * bd.Rot(90, 0, 0) * bd.Cylinder(0.9, END_STOP + 1.0)   # Ø1.8 hole in the stop: a pin pushes the key out again
    return walls + fuse(stops) + fuse(towers) + beam_p + beam_m + fuse(rails) + fuse(bumps) - push


def lock_stack():
    """the lock key in the stack frame, home position. Rigid, no springs: the plate lies behind the heat sink with KEY_GAP of air,
    the gate stands 0.3 mm behind the -y end of the board. Slides in along +y until the plate's tip meets the stop in the +y beam."""
    xw, xh, zb, zs = v4.cam_dims()
    z_kt, z_kb, _, _ = key_levels()
    y0, y_end = -(xw + v4.CR_WALL), xw + v4.TOWER_L
    y1 = y_end - END_STOP - 0.1
    plate = box_w(-KEY_W / 2, KEY_W / 2, y0, y1, z_kb, z_kt)
    ribs = [box_w(sg * (KEY_W / 2 - 0.1), sg * (KEY_W / 2 + KEY_RIB_OUT), yc - KEY_RIB_W / 2, yc + KEY_RIB_W / 2, z_kb, z_kt)
            for sg in (-1, 1) for yc in (y0 + 1.7, y_end - END_STOP - 2.0)]
    neck = box_w(-KEY_W / 2, KEY_W / 2, y0, y0 + GATE_T, z_kb, z_kt + 0.6)
    gate = box_w(-(xh - 0.15), xh - 0.15, y0, y0 + GATE_T, z_kt + 0.3, zb + 6.0)              # above the -y beam, between the side walls
    # wiggle fixes (2026-11-15): pad with a ramp under the heat sink (rises towards the trailing end, so it bites only when the key is home)
    top = KEY_GAP + LOCK_BITE
    pw = bd.Wire.make_polygon([bd.Vector(0, y, z) for y, z in [(4.0, z_kt - 0.01), (-2.0, z_kt + top), (-6.0, z_kt + top), (-6.0, z_kt - 0.01)]], close=True)
    pad = bd.extrude(bd.Face(pw), amount=4.0, both=True)                                  # 8 wide, centred (the heat sink is 10 wide)
    # ribs on the gate's inner face, on the edge of the expansion board (y = -11.39 in the stack frame); below the camera connector
    # (z 5.42 up) and above the shield (z 4.18): they push the board towards +y by GATE_RIB_BITE
    yg, y_tip = y0 + GATE_T, -11.39 + GATE_RIB_BITE
    gribs = [box_w(sx - 0.4, sx + 0.4, yg - 0.1, y_tip, zb + 4.25, zb + 5.35) for sx in (-5.0, 5.0)]
    return plate + fuse(ribs) + neck + gate + pad + fuse(gribs)


def flange_arms_local():
    """(adds, cuts) in the camera frame: two arcs in the flange (along +x and -x), cut free behind and at the free end;
    the catch at the free end has a 45 deg lead-in on its front; a short lever behind it for release.
    v5.1: longer arm (root moved back 12 deg), thinner (1.3), a smaller catch overlap and a round slot end instead of a sharp
    corner: about half the strain per click. The slot behind the arm only cuts the flange (the pod's side walls hang under it)."""
    z_f0, z_f1 = v4.PAD_IN - FL_T, v4.PAD_IN
    adds, cuts = [], []
    r_mid = FL_ARM_R0 - FL_SLOT / 2
    for c in (0.0, 180.0):
        a0, a1 = c + FL_ARM_A0, c + FL_ARM_A1            # root at a0, free end at a1
        # behind the arm the flange is cut away down to the stack opening (r 9): a 1.2 mm slot left slivers of 0.45 mm between it and the
        # side walls. Only the flange layer is cut; the walls below keep their full thickness.
        cuts.append(annulus_sector(9.0, FL_ARM_R0, z_f0, z_f1 + 1, a0 + 3.0, a1 + 3.0))
        cuts.append(cz(FL_SLOT / 2, z_f0, z_f1 + 1, *pol(a0 + 3.0, r_mid)))               # round end at the arm's root (stress relief)
        cuts.append(annulus_sector(FL_ARM_R0 - 0.2, FL_R + 2, DOCK_FACE - LEVER_LEN - 1, z_f1 + 1, a1, a1 + 3.0))   # free end, clear of the walls
        catch = ring_sector([(FL_R - 0.1, z_f0 + 0.1), (FL_CATCH_R, z_f0 + 0.1), (FL_CATCH_R, z_f1 - 1.0), (FL_R - 0.1, z_f1 - 0.1)], a1 - 9.0, a1)
        lever = annulus_sector(FL_ARM_R0 + 0.1, FL_R - 0.2, DOCK_FACE - LEVER_LEN, z_f0 + 0.1, a1 - 7.0, a1)
        adds += [catch, lever]
    return fuse(adds), fuse(cuts)


def pod_local():
    xw, xh, zb, zs = v4.cam_dims()
    z_f0, z_f1 = v4.PAD_IN - FL_T, v4.PAD_IN
    flange = bd.Pos(0, 0, (z_f0 + z_f1) / 2) * bd.Cylinder(FL_R, FL_T)
    path = v4.stack_shift(box_w(-xh, xh, -BIG, xw, zb - 30, z_f1 + 1))
    arm_adds, arm_cuts = flange_arms_local()
    frame = v4.stack_shift(pod_frame_stack())
    # the boss of the dock is in front of the flange's back outside r 13.6: trim the frame there
    frame = frame - (cz(BIG, DOCK_FACE - 0.3, z_f0, 0, 0) - cz(FL_R, DOCK_FACE - 1, z_f0 + 1, 0, 0))
    mic = v4.mic_tube_local() - v4.stack_shift(box_w(-6.17, BIG, -BIG, BIG, zb - 1, zb + v4.SD_TOP + 0.3))
    body = (flange - path) + frame + mic
    body = body - arm_cuts + arm_adds
    # finally take out whatever the finished shell occupies (dock boss, chest wall): the walls and the mic duct graze it
    return body - v4.wall_keepout_local() - _shell_local()


_SHELL_LOCAL = []


def _shell_local():
    if not _SHELL_LOCAL:
        _SHELL_LOCAL.append(v4.cam_loc().inverse() * body5_shell().shape)
    return _SHELL_LOCAL[0]


@model
def body5_pod():
    return finish(v4.cam_loc() * pod_local(), "body5_pod", GREY)


def lock_local():
    return v4.stack_shift(lock_stack())


@model
def body5_lock():
    """lock key of the camera pod: slides in behind the heat sink after the stack is in. Print flat, gate up."""
    return finish(v4.cam_loc() * lock_local(), "body5_lock", GREY)


# =================================================================================================
# POWER PORT: the USB-C cartridge holds the breakout down with a hood (the floor's pins locate it)
# =================================================================================================
USBC_TOP = 10.77                    # top of the receptacle (vendor STEP)


def port_cartridge5(kind):
    return v4.port_cartridge(kind)          # v4 cartridge: the breakout is held by the floor's press-fit pins (a hood flipped the print)


@model
def port5_usbc():
    return finish(port_cartridge5("usbc"), "port5_usbc", GREY)


@model
def port5_cable():
    return finish(port_cartridge5("cable"), "port5_cable", GREY)


# =================================================================================================
# OUTER PARTS on pegs
# =================================================================================================
def holes_for(pegs, depth=PEG_L + 0.4, d=PEG_D, keel=True):
    return fuse([axis_loc(p, dd) * peg_hole_local(d=d, depth=depth, keel=keel) for p, dd in pegs])


@model
def body5_arm():
    return finish(v4.body4_arm().shape - holes_for(arm_pegs()), "body5_arm", WHITE)


@model
def body5_tail():
    return finish(v4.body4_tail().shape - holes_for(tail_pegs()), "body5_tail", WHITE)


def collar5_solid(land=v4.GLUE_LAND, n=26, deg=3.0):
    """v4's collar profile with collinear runs removed: revolved, the near-collinear points became sliver cone faces
    and every boolean on the v4 collar failed (cutting the peg holes kept 1.7 of 3.0 cm3)"""
    r_i, r_o = v4.OPEN_R + 0.5, v4.COLLAR_R
    zc, rad = (v4.COLLAR_Z[1] + 55.4) / 2, (v4.COLLAR_Z[1] - 55.4) / 2
    rc = r_o - rad
    rs = [r_i + (r_o - r_i) * i / n for i in range(n + 1)]
    low, high = [], []
    for r in rs:
        k = math.sqrt(max(rad ** 2 - (r - rc) ** 2, 0.0)) if r > rc else rad
        low.append((r, max(v4.z_body(r) + 0.15, zc - k)))
        high.append((r, min(v4.Z_H - math.sqrt((v4.R_H + 2.2) ** 2 - r ** 2), zc + k)))
    z_cut = min(z for _, z in low) + land
    low = [(r, max(z, z_cut)) for r, z in low]
    keep = [i for i in range(n + 1) if high[i][1] - low[i][1] > 0.02]
    pts = [low[i] for i in keep] + [high[i] for i in reversed(keep)]
    changed = True
    while changed:
        changed = False
        for i in range(len(pts)):
            a, b, c = pts[i - 1], pts[i], pts[(i + 1) % len(pts)]
            t1, t2 = math.atan2(b[1] - a[1], b[0] - a[0]), math.atan2(c[1] - b[1], c[0] - b[0])
            if abs((math.degrees(t2 - t1) + 180) % 360 - 180) < deg and len(pts) > 6 and abs(b[1] - z_cut) > 1e-6:
                pts.pop(i)
                changed = True
                break
    return rev_profile(pts)


@model
def body5_collar():
    return finish(collar5_solid() - holes_for(collar_pegs(), depth=COLLAR_PEG_L + 0.4, keel=False) + collar_bow_peg(),
                  "body5_collar", PINK)


def collar_bow_peg():
    """peg for the bow, trimmed 0.3 mm above the collar's flat land (its keel reached below it: the collar printed on a point)"""
    p, d = bow_peg()
    land = min(q.Z for q in collar5_solid().vertices())
    return (axis_loc(p, d) * peg_local(d=BOW_PEG_D, L=BOW_PEG_L, embed=1.6)) & wbox(land + 0.3)


@model
def body5_bow():
    p, d = bow_peg()
    return finish(v4.body4_bow().shape - axis_loc(p, d) * peg_hole_local(d=BOW_PEG_D, depth=BOW_PEG_L + 0.4), "body5_bow", PINK)


@model
def body5_foot():
    pegs = [axis_loc(p, d) * peg_local() for p, d in foot_pegs()]
    return finish(v4.body4_foot().shape + fuse(pegs), "body5_foot", WHITE)


def button5_local():
    b = v4.button_local() + bd.Pos(0, 0, -0.8 - (BTN_SEAT_D - 0.9 - 0.1) / 2) * bd.Cylinder(v4.BTN_D / 2, BTN_SEAT_D - 0.9 - 0.1)
    return b


def lens_ring5_local():
    b = v4.lens_ring_local() + (bd.Pos(0, 0, -0.8 - (BTN_SEAT_D - 0.9 - 0.1) / 2) * bd.Cylinder(v4.BTN_D / 2, BTN_SEAT_D - 0.9 - 0.1)
                                - bd.Cylinder(v4.LENS_HOLE_D / 2, 10.0))
    return b


@model
def body5_button_lens():
    return finish(v4.surf_loc(v4.BTN_Z[0]) * lens_ring5_local(), "body5_button_lens", BTN_DARK)


@model
def body5_button_dark():
    return finish(v4.surf_loc(v4.BTN_Z[1]) * button5_local(), "body5_button_dark", BTN_DARK)


def _ear5_local():
    e = v4.ear_outer_local()
    a, b = v4.INLAY_A + v4.INLAY_CLR, v4.INLAY_B + v4.INLAY_CLR
    y0, y1 = -v4.EAR_T / 2, -v4.EAR_T / 2 + v4.POCKET_D
    ribs = []
    for ang, _ in EAR_POCKET_RIBS:
        t = math.radians(ang)
        x, z = a * math.cos(t), v4.INLAY_CZ + b * math.sin(t)
        nx, nz = math.cos(t) / a, math.sin(t) / b
        n = math.hypot(nx, nz)
        nx, nz = nx / n, nz / n
        depth = v4.INLAY_CLR + RIB_BITE + 0.1
        cx, cz_ = x - nx * (depth / 2 - 0.1), z - nz * (depth / 2 - 0.1)
        ribs.append(bd.Pos(cx, (y0 + y1) / 2 + 0.2, cz_) * bd.Rot(0, -math.degrees(math.atan2(nz, nx)), 0) * bd.Box(depth, y1 - y0 - 0.4, RIB_W))
    pegribs = []
    for sx in (-1, 1):
        for side in (-1, 1):
            r0, r1 = v4.PEG_D / 2 - 0.1, (v4.PEG_D + v4.HOLE_CLR) / 2 + EAR_RIB_BITE
            pegribs.append(box_w(sx * v4.PEG_X + side * r0, sx * v4.PEG_X + side * r1, -RIB_W / 2, RIB_W / 2, -8.0, -1.5))
    return e + fuse(ribs) + fuse(pegribs)


def cheek5_local():
    """the cheek with its peg, in the v4 cheek frame (flat face up = +z)"""
    p, d = cheek_peg_axis(1)
    peg = axis_loc(p, d) * bd.Pos(0, 0, -0.6) * peg_local(CHEEK_PEG_D, CHEEK_PEG_L + 0.6, embed=1.2, keel=False)
    return v4.cheek_local() + v4.cheek_loc(1).inverse() * peg


# =================================================================================================
# BENCH STAND: the interior is wired and tested on it (fin columns with teeth, the chest dock, the snap ring)
# =================================================================================================
STAND_PAD_X = 25.0                  # half length of the dock plate down the slope: covers the boss (r 24 at the plate); v5.0 had 15.5 and the
                                    # boss hung over both ends (floating islands, feather edges)
STAND_BUTTRESS_X, STAND_BUTTRESS_T = 15.0, 6.0     # buttress under the plate: from 15 mm down the slope (the pod's catches reach 14.2), 6 mm deep


STAND_PAD_Y = 25.0                  # half width: the boss reaches y +-24 (v5.0 plate: -24 .. 18)


def stand_dock_local():
    plate = box_w(-STAND_PAD_X, STAND_PAD_X, -STAND_PAD_Y, STAND_PAD_Y, v4.PAD_IN, PAD_IN_V4 + 4.0)   # 7.6 thick: holds the 6 mm pocket
    return plate + dock_boss_local() - dock_cuts_local()


def stand_buttress():
    """world frame: a slab behind the dock plate, on its lower half, down to the bed. Clear of the pod (it docks along the lens axis
    inside r 14.2) and of the floor (it stands outside the ring)."""
    slab = v4.cam_loc() * box_w(STAND_BUTTRESS_X, 60.0, -STAND_PAD_Y, STAND_PAD_Y, v4.PAD_IN - STAND_BUTTRESS_T, v4.PAD_IN + 0.5)
    return slab & box_w(0.0, 80.0, -40.0, 40.0, 0.0, 60.0)


def stand_gusset():
    """a tangential foot on each stand column (2026-11-15): 14 mm wide at the ring, tapering to the column's 4.4 mm at z 22. The column prints
    upright, so a sideways knock bent it across the layers; the foot gives it a base about 3 times as wide on the ring's top (R 40 to 43)."""
    w = bd.Wire.make_polygon([bd.Vector(0, y, z) for y, z in [(-7.0, 5.5), (7.0, 5.5), (2.2, 22.0), (-2.2, 22.0)]], close=True)
    return bd.Pos(41.5, 0, 0) * bd.extrude(bd.Face(w), amount=1.5, both=True)


@model
def bench5_stand():
    ring = body5_shell().shape & wbox(-1.0, 6.0)
    wedge = [bd.Vector(v4.FIN_IN - 1.0, 0, 5.4), bd.Vector(v4.LIP_R, 0, 5.4), bd.Vector(v4.FIN_IN - 1.0, 0, 5.5 + v4.LIP_R - v4.FIN_IN + 1.0)]
    wedge = bd.extrude(bd.Face(bd.Wire.make_polygon(wedge, close=True)), amount=2.5, both=True)
    cols = []
    for a in v4.FIN_ANG:
        col = box_w(v4.FIN_IN, v4.FIN_IN + 8.0, -2.0, 2.0, 5.5, Z_LEDGE) - wedge
        col = col + box_w(TOOTH_R, v4.FIN_IN + 8.0, -2.0, 2.0, Z_LEDGE - 0.5, Z_LEDGE + TOOTH_H)
        cols.append(bd.Rot(0, 0, a) * (col + stand_gusset()))
    pad = v4.cam_loc() * stand_dock_local()
    legs = [box_w(41.0, 48.5, y0, y1, 0.0, 26.5) for y0, y1 in v4.STAND_LEG_Y]
    body = ring + fuse(cols) + pad + fuse(legs) + stand_buttress()
    body = body - v4.cam_loc() * dock_cuts_local()                       # the buttress must not fill the dock's grooves
    # flat top: the tilted plate's upper edge ended in a 1.5 mm feather; cut level with its lower top corner
    nr, nz = v4.normal_out(v4.CAM_Z)
    z_top = v4.CAM_Z + STAND_PAD_X * nr + v4.PAD_IN * nz
    body = body & box_w(-80.0, 80.0, -80.0, 80.0, -1.0, z_top)
    return finish(body, "bench5_stand", "#8c959f")


# =================================================================================================
# ASSEMBLY
# =================================================================================================
def env5_parts():
    keep = []
    for e in v4.env_parts():
        if e.label in ("env_xl4015", "env_xl4015_standoffs", "env_cradle_pin", "env_speaker_thin_generic", "env_led_ring_1463"):
            continue
        keep.append(e)
    keep.append(speaker_head())
    return keep


def printed5_children():
    arm, foot = body5_arm().shape, body5_foot().shape
    ear, inner, cheek = head5_ear_outer().shape, v4.head4_ear_inner().shape, head5_cheek().shape
    btn = body5_button_dark().shape
    b2 = v4.surf_loc(v4.BTN_Z[2]) * button5_local()
    b2.label, b2.color = "body5_button_dark_2", BTN_DARK
    return [head5_front().shape, head5_cap().shape, head5_plate().shape, head5_speaker_cup().shape, head5_adapter().shape,
            ear, v4.mirrored(ear, "head5_ear_outer_R"), inner, v4.mirrored(inner, "head4_ear_inner_R"),
            cheek, v4.mirrored(cheek, "head5_cheek_R"),
            body5_shell().shape, body5_floor().shape, body5_deck().shape, body5_pod().shape, body5_lock().shape, body5_tower().shape,
            port5_usbc().shape,
            body5_button_lens().shape, btn, b2, body5_collar().shape, body5_bow().shape,
            arm, v4.mirrored(arm, "body5_arm_R"), foot, v4.mirrored(foot, "body5_foot_R"), body5_tail().shape]


INNER5 = ("head5_plate", "head5_speaker_cup", "head5_adapter", "body5_deck", "body5_pod", "body5_lock", "body5_floor", "body5_tower", "port5_usbc")


@model
def lumi_v5_grouped():
    kids = {k.label: k for k in printed5_children()}
    inner = [kids.pop(n) for n in INNER5]
    env = env5_parts() + sg90_real5()
    return bd.Compound(children=[v4.grouped("outer_shell", list(kids.values())), v4.grouped("inner_frame", inner),
                                 v4.grouped("electronics", env)], label="lumi_v5_grouped")


@model
def lumi_v5_printed():
    return bd.Compound(children=printed5_children() + sg90_real5(), label="lumi_v5_printed")


@model
def lumi_v5_preview():
    return bd.Compound(children=printed5_children() + v4.face_preview(), label="lumi_v5_preview")


@model
def lumi_v5_full():
    return bd.Compound(children=printed5_children() + sg90_real5() + env5_parts(), label="lumi_v5_full")


@model
def lumi_v5_interior():
    """the interior only (no shells), with the electronics: the view to judge the mounts"""
    kids = [head5_adapter().shape, body5_deck().shape, body5_pod().shape, body5_lock().shape, body5_floor().shape, body5_tower().shape,
            port5_usbc().shape]
    env = [e for e in env5_parts() if not e.label.startswith("ESP32") and e.label != "env_speaker_3968"] + sg90_real5()
    return bd.Compound(children=[v4.grouped("printed_interior", kids), v4.grouped("electronics", env)], label="lumi_v5_interior")


@model
def lumi_v5_bench():
    kids = [bench5_stand().shape, body5_floor().shape, body5_deck().shape, body5_pod().shape, body5_lock().shape, head5_adapter().shape,
            body5_tower().shape, port5_usbc().shape]
    env = [e for e in env5_parts() if not e.label.startswith("ESP32") and e.label != "env_speaker_3968"] + sg90_real5()
    return bd.Compound(children=[v4.grouped("printed_interior", kids), v4.grouped("electronics", env)], label="lumi_v5_bench")


# =================================================================================================
# PRINT PLATES (Bambu A1, 256 x 256, one filament per plate)
# =================================================================================================
BED = v4.BED
ROT_NONE, ROT_FLIP, ROT_PORT, ROT_EAR = v4.ROT_NONE, v4.ROT_FLIP, v4.ROT_PORT, v4.ROT_EAR
ROT_OPEN_DOWN, ROT_BACK_DOWN = v4.ROT_OPEN_DOWN, v4.ROT_BACK_DOWN
pr = v4.pr


def jobs5():
    arm, foot = body5_arm().shape, body5_foot().shape
    return {
        "interior_1_grey": [
            ("bench_stand", bench5_stand().shape, ROT_NONE, 62, 62, GREY),
            ("servo_deck", body5_deck().shape, ROT_FLIP, 185, 62, GREY),
            ("display_plate", head5_plate().shape, ROT_BACK_DOWN, 58, 190, GREY),
            ("camera_pod", pod_local(), ROT_FLIP, 150, 160, GREY),
            ("camera_lock", lock_local(), ROT_NONE, 190, 120, GREY),
            ("head_adapter", head5_adapter().shape, ROT_NONE, 214, 176, GREY),
            ("bearing_tower", body5_tower().shape, ROT_FLIP, 214, 228, GREY),
            ("port_usbc", port5_usbc().shape, ROT_PORT, 112, 212, GREY),
            ("port_cable", port5_cable().shape, ROT_PORT, 112, 240, GREY)],
        "interior_2_white_floor": [
            ("floor", body5_floor().shape, ROT_NONE, 128, 128, WHITE)],
        "outer_1_grey_body": [
            ("body_shell", body5_shell().shape, ROT_NONE, 128, 128, GREY)],
        "outer_2_grey_head": [
            ("head_front", head5_front().shape, ROT_OPEN_DOWN, 65, 128, GREY),
            ("head_cap", head5_cap().shape, ROT_OPEN_DOWN, 185, 128, GREY),
            ("speaker_cup", cup_print(), ROT_NONE, 128, 218, GREY)],
        "outer_3_white": [
            ("ear_1", _ear5_local(), ROT_EAR, 30, 60, WHITE),
            ("ear_2", _ear5_local(), ROT_EAR, 75, 60, WHITE),
            ("arm_L", arm, v4.down_rot(v4.arm_dir()), 40, 170, WHITE),
            ("arm_R", v4.mirrored(arm, "a"), v4.down_rot(v4.mirror_y(v4.arm_dir())), 105, 170, WHITE),
            ("foot_L", foot, ROT_NONE, 165, 60, WHITE),
            ("foot_R", v4.mirrored(foot, "f"), ROT_NONE, 205, 60, WHITE),
            ("tail", body5_tail().shape, v4.down_rot(v4.tail_dir()), 180, 170, WHITE)],
        "outer_4_pink": [
            ("ear_inlay_1", v4.ear_inner_local(), ROT_EAR, 30, 60, PINK),
            ("ear_inlay_2", v4.ear_inner_local(), ROT_EAR, 60, 60, PINK),
            ("cheek_1", cheek5_local(), ROT_FLIP, 100, 40, PINK),
            ("cheek_2", cheek5_local(), ROT_FLIP, 100, 75, PINK),
            ("collar", body5_collar().shape, ROT_NONE, 170, 60, PINK),
            ("bow", body5_bow().shape, v4.down_rot(v4.BOW_DIR), 60, 150, PINK)],
        "outer_5_black_buttons": [
            ("button_lens_ring", lens_ring5_local(), ROT_NONE, 113, 128, BTN_DARK),
            ("button_1", button5_local(), ROT_NONE, 128, 128, BTN_DARK),
            ("button_2", button5_local(), ROT_NONE, 143, 128, BTN_DARK)],
    }


PLATE_NAMES = v4.PLATE_NAMES


def make_plate5(name):
    return v4.plate(name + "_v5", [pr(sh, rot, x, y, lab, col) for lab, sh, rot, x, y, col in jobs5()[name]])


@model
def v5_interior_1_grey():
    return make_plate5("interior_1_grey")


@model
def v5_interior_2_white_floor():
    return make_plate5("interior_2_white_floor")


@model
def v5_outer_1_grey_body():
    return make_plate5("outer_1_grey_body")


@model
def v5_outer_2_grey_head():
    return make_plate5("outer_2_grey_head")


@model
def v5_outer_3_white():
    return make_plate5("outer_3_white")


@model
def v5_outer_4_pink():
    return make_plate5("outer_4_pink")


@model
def v5_outer_5_black_buttons():
    return make_plate5("outer_5_black_buttons")


PLATES5 = (v5_interior_1_grey, v5_interior_2_white_floor, v5_outer_1_grey_body, v5_outer_2_grey_head, v5_outer_3_white,
           v5_outer_4_pink, v5_outer_5_black_buttons)


@model
def pod_v5_closeup():
    """the camera pod with its lock key, the XIAO stack, heat sink, headers and USB plug: the view for the pod and the lock"""
    keep = ("env_xiao_stack", "env_heatsink", "env_xiao_headers", "env_xiao_usb_plug")
    kids = [body5_pod().shape, body5_lock().shape] + [e for e in env5_parts() if e.label in keep]
    return bd.Compound(children=kids, label="pod_v5_closeup")


@model
def head_v5_speaker_view():
    """the rear cap with the grille, the speaker in its cup, the display plate and the display board (the front shell hidden)"""
    kids = [head5_cap().shape, head5_plate().shape, head5_speaker_cup().shape, speaker_head()] + [e for e in env5_parts() if e.label.startswith("ESP32")]
    return bd.Compound(children=kids, label="head_v5_speaker_view")


if __name__ == "__main__":
    lumi_v5_interior()
