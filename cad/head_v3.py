"""Lumi head v3: the v2 sliced-sphere head turned into a grey bunny, with a servo test base for SG90 / GH-S37D.

What changed against v2 (everything not listed here is the v2 geometry, reused unchanged from head_v2.py):
  * head3_front   v2 front shell with a NEW foot (4 screw bosses for a servo adapter plate, cable hole, 2 tie slots,
                  no STS3215 horn holes) and 4 peg holes in the top for the ears.
  * ears          head3_ear_outer (white) + head3_ear_inner (pink inlay, glued into a pocket). Pegs go through the shell.
  * head3_teeth   one white part with two buck teeth, glued below the screen over the black glass border.
  * fluff         head3_cheek (white, x2, mirrored) and head3_crown (white): cloud-like lumps glued to the sphere.
  * servo         head3_adapter_<servo>: plate between foot and servo horn (horn glued into a cross pocket);
                  head3_base_cup_<servo> + head3_base_plate: pedestal that holds the servo by its tabs.
  * every printed part is ONE colour (no AMS): grey = shell/base, white = ears/teeth/fluff, pink = ear inlays.
  * p_* / plate_* models: the same parts in PRINT orientation, plates grouped by filament colour for the Bambu A1 (256 mm).

Frames: face frame (u forward, y right, v up in the face plane) as in v2; "world" = face frame tilted up TILT, pan axis = Z.
All parts below are returned in WORLD coordinates (like v2) unless the name starts with p_ / plate_.
Every number marked VERIFY is a guess: measure it (see the measurement list in the hand-off message).
"""
import copy
import math

import build123d as bd
from cadgen import model, read_xbf

import head_v2 as h
from head_v2 import (BIG, FOOT_T, G, R, RI, TILT, ZF, ball, bx, cu, fuse, pol, W)

# ---- colours (sRGB) ---------------------------------------------------------------------------
GREY = "#8d9399"      # main colour
DARK = "#5f656c"      # (unused in v3, kept for reference)
WHITE = "#f5f4ef"
PINK = "#f2a2bd"
SERVO_BLUE = "#3b82c4"
HORN_GREY = "#d9d9d9"

CT, ST = math.cos(math.radians(TILT)), math.sin(math.radians(TILT))


def f2w(u, y, v):
    """face frame vector -> world vector (same as W() for points)"""
    return (u * CT - v * ST, y, u * ST + v * CT)


def unit(v):
    n = math.sqrt(sum(c * c for c in v))
    return tuple(c / n for c in v)


def surface_frame(n, r=R):
    """Location at the point r*n on the sphere, local z = outward normal n, local x = along world +Y (projected)."""
    n = unit(n)
    d = n[1]
    x = unit((0.0 - d * n[0], 1.0 - d * n[1], 0.0 - d * n[2]))
    origin = tuple(r * c for c in n)
    return bd.Location(bd.Plane(origin=origin, x_dir=x, z_dir=n))


def local_ball():
    """the head sphere seen from a surface frame (centre R below the frame origin)"""
    return bd.Pos(0, 0, -R) * ball(R)


def finish(shape, label, color):
    shape.label = label
    shape.color = color
    return shape


def recolor(shape, label, color):
    s = copy.copy(shape)
    s.label = label
    s.color = color
    return s


# =================================================================================================
# EARS
# =================================================================================================
EAR_OUT_DEG, EAR_BACK_DEG = 16.0, 10.0           # lean of the ear axis: outward, backward (from world Z)
EAR_N = (-math.sin(math.radians(EAR_BACK_DEG)),
         math.sin(math.radians(EAR_OUT_DEG)) * math.cos(math.radians(EAR_BACK_DEG)),
         math.cos(math.radians(EAR_OUT_DEG)) * math.cos(math.radians(EAR_BACK_DEG)))
EAR_A, EAR_B, EAR_CZ, EAR_T = 14.0, 48.0, 40.0, 9.0   # ellipse semi axes (width, length), centre height, thickness
EAR_FILLET = 3.0
INLAY_A, INLAY_B, INLAY_CZ = 8.0, 36.0, 44.0
POCKET_D, INLAY_T, INLAY_CLR = 1.4, 1.9, 0.2           # inlay stands 0.5 proud of the ear face
PEG_D, PEG_X, PEG_L, HOLE_CLR = 4.4, 4.6, 9.0, 0.3


def ell_slab(a, b, y0, y1, zc):
    """ellipse (half width a along x, half length b along z) extruded between y0 and y1 (local ear frame)"""
    s = bd.extrude(bd.Ellipse(a, b), amount=(y1 - y0) / 2, both=True)
    return bd.Pos(0, (y0 + y1) / 2, zc) * bd.Rot(90, 0, 0) * s


def ear_outer_local():
    body = ell_slab(EAR_A, EAR_B, -EAR_T / 2, EAR_T / 2, EAR_CZ)
    try:
        body = bd.fillet(list(body.edges()), EAR_FILLET)
    except Exception:
        pass
    body = body - ell_slab(INLAY_A + INLAY_CLR, INLAY_B + INLAY_CLR, -EAR_T / 2 - 1, -EAR_T / 2 + POCKET_D, INLAY_CZ)
    body = body - local_ball()                                  # underside = the sphere surface
    for sx in (-1, 1):
        body = body + bd.Pos(sx * PEG_X, 0, 2.0 - PEG_L / 2 - 0.5) * bd.Cylinder(PEG_D / 2, PEG_L + 2.5)
    return body


def ear_inner_local():
    body = ell_slab(INLAY_A, INLAY_B, -EAR_T / 2 - (INLAY_T - POCKET_D), -EAR_T / 2 + POCKET_D, INLAY_CZ)
    try:
        body = bd.fillet(list(body.faces().sort_by(bd.Axis.Y)[0].edges()), 0.7)
    except Exception:
        pass
    return body


def ear_loc():
    return surface_frame(EAR_N)


def ear_hole_cutters_world():
    hole = fuse([bd.Pos(sx * PEG_X, 0, -6.5) * bd.Cylinder((PEG_D + HOLE_CLR) / 2, 14.0) for sx in (-1, 1)])
    left = ear_loc() * hole
    return left + bd.mirror(left, bd.Plane.XZ)


@model
def head3_ear_outer():
    """left ear, world coordinates (the right ear is its mirror image, same printed part)"""
    return finish(ear_loc() * ear_outer_local(), "head3_ear_outer", WHITE)


@model
def head3_ear_inner():
    return finish(ear_loc() * ear_inner_local(), "head3_ear_inner", PINK)


# =================================================================================================
# TEETH
# =================================================================================================
TOOTH_W, TOOTH_GAP, TOOTH_T = 8.4, 0.8, 2.2
TOOTH_V0, TOOTH_V1 = -48.5, -36.0        # face-frame v: top edge covers only the black glass border (visible area ends at v=-33)


def teeth_face():
    parts = []
    for sgn in (-1, 1):
        y0 = TOOTH_GAP / 2 if sgn > 0 else -TOOTH_GAP / 2 - TOOTH_W
        t = bx(G, G + TOOTH_T, y0, y0 + TOOTH_W, TOOTH_V0, TOOTH_V1)
        try:
            t = t.fillet(2.6, list(t.edges().filter_by(bd.Axis.X)))
            t = t.fillet(0.8, list(t.faces().sort_by(bd.Axis.X)[-1].edges()))
        except Exception:
            pass
        parts.append(t)
    web = bx(G, G + 1.0, -TOOTH_GAP / 2 - 1.5, TOOTH_GAP / 2 + 1.5, TOOTH_V0 + 3.0, TOOTH_V1 - 3.0)   # one printed part
    return fuse(parts) + web


@model
def head3_teeth():
    return finish(W(teeth_face()), "head3_teeth", WHITE)


# =================================================================================================
# FLUFF (white "texture" lumps glued to the sphere)
# =================================================================================================
CHEEK_N_FACE = (0.25, 0.92, -0.30)       # direction of the cheek patch in the face frame (left side = +y)
CROWN_N = (0.12, 0.0, 1.0)               # world direction of the tuft between the ears


def lumps(spec):
    return fuse([bd.Pos(x, y, z) * ball(r) for (x, y, z, r) in spec])


def ring(n, rad, z, radii, phase=0.0):
    out = []
    for k in range(n):
        a = math.radians(phase + 360.0 * k / n)
        out.append((rad * math.cos(a), rad * math.sin(a), z, radii[k % len(radii)]))
    return out


CHEEK_SPEC = ([(0, 0, 3.0, 7.5)] + ring(6, 9.8, 1.8, (5.6, 5.0, 5.8, 4.9, 5.4, 5.2), 15.0)
              + ring(3, 4.6, 6.2, (4.0, 3.6, 3.8), 40.0))
CROWN_SPEC = [(0, 0, 2.5, 5.8)] + ring(5, 7.0, 1.5, (4.2, 3.8, 4.4, 3.9, 4.1), 20.0)


def cheek_n():
    return unit(f2w(*CHEEK_N_FACE))


@model
def head3_cheek():
    """left cheek fluff (world); the right one is its mirror image"""
    return finish(surface_frame(cheek_n()) * (lumps(CHEEK_SPEC) - local_ball()), "head3_cheek", WHITE)


@model
def head3_crown():
    return finish(surface_frame(CROWN_N) * (lumps(CROWN_SPEC) - local_ball()), "head3_crown", WHITE)


# =================================================================================================
# SERVO INTERFACE: adapter plate (on the foot) + test base. Axis = world Z, shaft at x=y=0, body extends toward +x.
# Everything here is parametric; the numbers are typical values, NOT measured (VERIFY with calipers).
# =================================================================================================
SERVOS = {
    # sg90: measured from the Tower Pro STEP (ref/sg90_cad, GrabCAD). Heights are measured from the TOP face of the tab.
    "sg90": dict(
        L=22.5, Wd=12.4, shaft_off=6.1,          # body length along the tabs, width, shaft centre to the nearer end
        below_tab=18.23,                          # tab top -> bottom of the body
        horn_top_above_tab=13.52,                 # tab top -> top face of the horn arms (the plate lies on this)
        housing_above_tab=8.6, body_top_above_tab=4.35,
        tab_t=2.5, tab_span=32.1, hole_pitch=27.8, hole_d=2.0,
        horn=dict(recess_d=4.6, recess_t=0.8, pins=(-12.4, -6.4, 6.5, 12.5), pin_d=1.0, pin_l=1.4, half=16.05, arm_w=4.4),   # double-arm horn
    ),
    # gh37d: seller figures only (20 x 8.75 x 22, span ~30.4); everything else is a GUESS, measure it
    "gh37d": dict(
        L=20.0, Wd=8.75, shaft_off=5.0,
        below_tab=15.5, horn_top_above_tab=9.0, housing_above_tab=5.0, body_top_above_tab=3.0,
        tab_t=1.3, tab_span=30.4, hole_pitch=26.5, hole_d=1.7,
        horn=dict(recess_d=4.6, recess_t=0.8, pins=(), pin_d=1.0, pin_l=1.4, half=13.0, arm_w=3.4),
    ),
}
SERVO_DEFAULT = "sg90"

FOOT_PCD_R = 14.0                  # adapter screws: 4 x M2 at 45, 135, 225, 315 deg
CABLE_Y = -16.5                    # supply/servo cable hole (foot), on the side away from the servo body
CABLE_D = 7.0
TIE_X, TIE_Y = -15.0, 5.0          # zip-tie slots (x=-15, y=+-5)
PLATE_R, PLATE_T = 20.0, 6.0
Z_FOOT = -ZF                       # underside of the foot (world z)
Z_SEAT = Z_FOOT - PLATE_T          # underside of the adapter plate = top face of the horn arms
BASE_R_BOT, BASE_R_TOP, BASE_TOP_T, BASE_WALL = 46.0, 36.0, 3.0, 2.5
BASE_PLATE_T = 3.5
BOSS_R_POS = 40.0                  # base-plate screw bosses (3 x M3)
COLLAR_R = (22.5, 25.3)            # collar around the servo: hides the servo + adapter, stops 1 mm under the foot


def z_tab(servo):
    """top face of the servo tabs (world z)"""
    return Z_SEAT - SERVOS[servo]["horn_top_above_tab"]


def below_tab(servo):
    return SERVOS[servo]["below_tab"]


def cup_h(servo):
    return z_plate(servo) - z_bot(servo)


def z_plate(servo):
    """top face of the base plate = underside of the servo tabs"""
    return z_tab(servo) - SERVOS[servo]["tab_t"]


def z_bot(servo):
    return z_tab(servo) - below_tab(servo) - 1.5      # 1.5 mm between the servo bottom and the (open) cup bottom


def foot_hub_world():
    return fuse([bd.Pos(*pol(45 + 90 * k, FOOT_PCD_R), -49.05) * bd.Cylinder(3.25, 7.1) for k in range(4)])


def foot_cuts_world():
    zc = -ZF + FOOT_T / 2
    c = [bd.Pos(*pol(45 + 90 * k, FOOT_PCD_R), -52.75) * bd.Cylinder(0.9, 7.5) for k in range(4)]      # M2 pilots, 7.5 deep
    c.append(bd.Pos(0, CABLE_Y, zc) * bd.Cylinder(CABLE_D / 2, FOOT_T + 4))
    for sy in (-TIE_Y, TIE_Y):
        c.append(bd.Pos(TIE_X, sy, zc) * bd.Box(4.5, 1.8, FOOT_T + 4))
    return fuse(c)


# =================================================================================================
# REAL / SPEC DIMENSIONS (v3 update). Source in the comment. VERIFY = still a guess.
# =================================================================================================
XIAO_W, XIAO_H = 23.3, 17.7          # y (long, USB-C end at +y), v. User calipers (stack footprint)
XIAO_D = 15.0                        # stack thickness lens front -> back of XIAO (listing figure; VERIFY with calipers)
LENS_SQ = 8.62                       # square lens housing, user calipers
CAM_MOD = (15.3, 17.75)              # camera module y, v (user calipers); lies inside the XIAO footprint
LENS_DY = 0.0                        # lens centre offset from the stack centre toward +y (VERIFY)
CAM_WIN, CAM_RECESS_D, CAM_RECESS_T = 9.6, 14.0, 1.0   # square window 0.5 mm clearance per side, round recess for a clear disc
BARREL_L = 2.0
XIAO_YC = -LENS_DY                   # stack centre y so that the lens sits on the face axis (y = 0)
V_CAM = h.V_CAM
XIAO_FRONT = G - h.FACE_T
XIAO_BACK = XIAO_FRONT - XIAO_D
XIAO_PLUG_L = 20.0                   # USB-C plug with strain relief (VERIFY)

AMP_SZ, AMP_T, AMP_H = (19.05, 17.78), 1.57, 2.57     # Adafruit 3006 STEP: y, v, PCB thickness, height with SMD parts
BUCK_SZ, BUCK_T, BUCK_H = (63.0, 27.0), 1.6, 14.0     # generic 9-36 V -> 5 V 5 A USB buck module (listing figure, VERIFY the module you buy)
PERF_SZ, PERF_T, PERF_H = (32.0, 20.0), 1.6, 16.0     # power perfboard (caps, diodes, fuse): cut to this size
SPK_FLANGE_T = 3.0                   # Adafruit 3968 STEP: flange 3 mm, body 25 mm deep in total
RING_PCB3, RING_LED3 = 1.6, 1.7      # Adafruit 1463 STEP: PCB 1.6, LEDs 1.7 (they sit in the light-window recess)
RING_SKIN3 = 0.8                     # printed skin in front of the LEDs (0.1 mm clearance to the LED tops)
SPK_TOP3 = h.INNER_BACK_U + RING_PCB3 + SPK_FLANGE_T   # rear face of the speaker flange: the clamp presses here

# ---- front shell -------------------------------------------------------------------------------
def front_cuts3():
    c = [h.cu(h.LENS_POCKET_D / 2, G - h.FACE_T - 1, G + 1, 0, h.V_L)]                         # glass pocket
    c.append(bx(G - h.FACE_T - 1, G + 1, -CAM_WIN / 2, CAM_WIN / 2, V_CAM - CAM_WIN / 2, V_CAM + CAM_WIN / 2))   # square lens window
    c.append(cu(CAM_RECESS_D / 2, G - CAM_RECESS_T, G + 1, 0, V_CAM))                          # recess for a clear disc
    for y, v in h.plate_boss_points():                                                          # pilots for the carrier screws
        c.append(cu(h.M2_PILOT / 2, h.PLATE_FRONT - 0.1, h.PLATE_FRONT + 7.0, y, v))
    uu = h.seam_u()
    ro = math.sqrt(R * R - uu * uu)
    ri = math.sqrt(RI * RI - uu * uu)
    for a in h.SEAM_ANGLES:                                                                     # seam screws
        c.append(h.cr(h.M2_CLR / 2, 40.0, 62.0, a, uu))
        c.append(h.cr(4.0 / 2, ri + 1.4, ro + 3.0, a, uu))
    return W(fuse(c))


@model
def head3_front():
    f = h.shell_full() & W(bx(h.S, BIG, -BIG, BIG, -BIG, BIG))
    f = f + h.front_features_add() + foot_hub_world()
    f = f - front_cuts3() - foot_cuts_world() - ear_hole_cutters_world()
    return finish(f, "head3_front", GREY)


# ---- rear lid (v2 geometry, speaker boss height from the real Adafruit 3968 / LED ring from the real 1463) ----
def rear_adds3():
    adds = [h.spigot()]
    uu = h.seam_u()
    for a in h.SEAM_ANGLES:
        adds.append(h.cr(2.8, 41.0, 47.5, a, uu))
    for a in h.SPK_BOSS_ANGLES:
        y, v = pol(a, h.SPK_BOSS_R)
        adds.append(cu(2.6, h.INNER_BACK_U - 0.3, SPK_TOP3, y, v))
    return W(fuse(adds) & ball(RI - 0.0)) & h.wbox(-ZF + FOOT_T + 0.2)


def rear_cuts3():
    c = [cu(h.GRILLE_HOLE_D / 2, h.BACK_U - 1, h.INNER_BACK_U + 0.1, y, v) for y, v in h.grille_points()]
    ann = cu(h.RING_WIN[1], h.BACK_U + RING_SKIN3, h.INNER_BACK_U + 0.1, 0, 0) \
        - cu(h.RING_WIN[0], h.BACK_U + RING_SKIN3 - 1, h.INNER_BACK_U + 1, 0, 0)
    c.append(ann)
    uu = h.seam_u()
    for a in h.SEAM_ANGLES:
        ro = math.sqrt((RI - 0.2) ** 2 - uu * uu)
        c.append(h.cr(h.M2_PILOT / 2, 41.5, ro + 0.2, a, uu))
    for a in h.SPK_BOSS_ANGLES:
        y, v = pol(a, h.SPK_BOSS_R)
        c.append(cu(h.M2_PILOT / 2, SPK_TOP3 - 4.0, SPK_TOP3 + 1, y, v))
    return W(fuse(c))


# ---- antenna mount (XIAO 2.4 GHz rod antenna, SMA bulkhead on the I-PEX cable) --------------------------------
# The flat back panel has only a 5 mm free band (grille, LED window, speaker clamp, 2.5 mm edge fillet), too narrow for a
# connector, so the mount is a flat pad on the upper rear shoulder of the lid. The axis is the sphere normal there.
ANT_N_FACE = (-0.70, 0.0, 0.714)     # direction of the pad in the face frame: u = -42 (lid), above the back panel
ANT_HOLE_D = 6.3                     # cable thread measured by the user: 6 mm outer diameter (+0.3 clearance); is there a nut? VERIFY
ANT_PAD_D, ANT_PAD_TOP = 16.0, 0.8   # flat pad Ø16, top 0.8 mm above the tangent plane
ANT_SEAT = -4.0                      # inner nut seat plane: 4.8 mm total thickness at the hole (pad + wall + inner boss)
ANT_ROD = (13.0, 134.0)              # Seeed datasheet: Ø13 +-0.5 x 134 +-5 mm, 12 g, SMA female on the antenna; cable length TBD


def ant_loc():
    return surface_frame(unit(f2w(*ANT_N_FACE)))


def ant_pad_world():
    pad = bd.Pos(0, 0, (ANT_PAD_TOP - 4.0) / 2) * bd.Cylinder(ANT_PAD_D / 2, ANT_PAD_TOP + 4.0)
    pad = pad - (bd.Pos(0, 0, -R) * ball(RI))                         # keep only what is outside the cavity
    boss = bd.Pos(0, 0, (ANT_SEAT - 1.0) / 2) * bd.Cylinder(7.0, -1.0 - ANT_SEAT)    # inner boss with a flat nut seat
    return ant_loc() * (pad + boss)


def ant_hole_world():
    return ant_loc() * (bd.Pos(0, 0, -3.0) * bd.Cylinder(ANT_HOLE_D / 2, 12.0))


def ant_env():
    """placeholder for the antenna (SMA body + rod); dimensions are one retailer's figure"""
    body = bd.Pos(0, 0, ANT_PAD_TOP + 3.0) * bd.Cylinder(4.5, 6.0)
    rod = bd.Pos(0, 0, ANT_PAD_TOP + 6.0 + ANT_ROD[1] / 2) * bd.Cylinder(ANT_ROD[0] / 2, ANT_ROD[1])
    return finish(ant_loc() * (body + rod), "env_antenna_rod", "#2b2b2b")


@model
def head3_test_face():
    """fit coupon: only the 6 mm slab behind the face plane of the front shell (glass pocket, camera window + recess)"""
    f = h.shell_full() & W(bx(G - 6.0, BIG, -BIG, BIG, -BIG, BIG))
    f = f - front_cuts3()
    return finish(f, "head3_test_face", GREY)


@model
def head3_rear():
    l = h.shell_full() & W(bx(-BIG, h.S, -BIG, BIG, -BIG, BIG))
    l = l + rear_adds3() + ant_pad_world()
    l = l - rear_cuts3() - ant_hole_world()
    return finish(l, "head3_rear", GREY)


@model
def head3_spk_clamp():
    """ring that presses the speaker flange (and through it the LED ring) onto the back panel; 3 ears with M2"""
    ue = SPK_TOP3 + 1.6
    ring = cu(22.0, SPK_TOP3, ue, 0, 0) - cu(17.7, SPK_TOP3 - 1, ue + 1, 0, 0)      # ID clears the 33.7 mm speaker body
    bars, holes = [], []
    for a in h.SPK_BOSS_ANGLES:
        bars.append(bd.Rot(a - 90, 0, 0) * bx(SPK_TOP3, ue, -3.0, 3.0, 19.0, h.SPK_BOSS_R + 3.0))
        y, v = pol(a, h.SPK_BOSS_R)
        holes.append(cu(h.M2_CLR / 2, SPK_TOP3 - 1, ue + 1, y, v))
    return finish(W(ring + fuse(bars) - fuse(holes)), "head3_spk_clamp", GREY)


# =================================================================================================
# ELECTRONICS CARRIER ("the board"): ONE printed plate that everything inside the ball is mounted on.
#   front side : 4 posts to the display's M2 standoffs, XIAO + camera sleeve (open toward +y for the USB-C plug)
#   rear side  : slide-in rails (L hooks) + end walls + pads for the amp, the buck module, the power perfboard and the
#                XIAO stack; cable-tie slots. Parts slide in sideways under the lips, then a dab of hot glue.
#   screws     : 4 x M2 x 8 display (rear), 4 x M2 x 8 plate -> front shell. Heads sit flush in 1.8 mm counterbores.
# Speaker and LED ring stay on the rear lid: the speaker needs the whole ball as its back volume and the grille in front.
# =================================================================================================
CAR_T = 3.0
CAR_FRONT = h.PLATE_FRONT
CAR_BACK = CAR_FRONT - CAR_T
PAD = 1.2                    # standoff of a PCB from the plate (SMD parts up to 1.0 mm on the plate side)
LIP_T, LIP_OVER, POST_W, HOOK_CLR, GAP = 1.4, 1.6, 2.4, 0.4, 0.25
CBORE_D, CBORE_DEPTH = 4.2, 1.8

# placement of the rear parts (face frame y, v), slide-in axis = y
REAR_PARTS = {
    "amp":  dict(c=(-40.0, 10.0), size=AMP_SZ, t=AMP_T, h=AMP_H, hook_y=(-4.5, 4.5), hook_w=5.0, wall=-1),
    "perf": dict(c=(31.0, -2.0), size=PERF_SZ, t=PERF_T, h=PERF_H, hook_y=(-8.0, 8.0), hook_w=6.0, wall=+1),
    "buck": dict(c=(0.0, -31.0), size=BUCK_SZ, t=BUCK_T, h=BUCK_H, hook_y=(-15.0, 15.0), hook_w=6.0, wall=-1),
}
TIE_SLOTS = [(-46.0, -6.0), (-46.0, -12.0), (46.0, -17.0), (46.0, -23.0)]       # cable-tie slots (3.2 x 1.6)


def rail_hooks(cy, cv, ly, hv, u_rear_face, hook_y, hook_w, wall=0, pad_t=None):
    """L hooks on both long edges (lip behind the part's rear face), optional end wall on the +-y end, optional pads"""
    lf = u_rear_face - GAP
    lr = lf - LIP_T
    out = []
    for sv in (-1, 1):
        ev = cv + sv * hv / 2
        for yo in hook_y:
            y = cy + yo
            out.append(bx(lr, CAR_BACK + 0.4, y - hook_w / 2, y + hook_w / 2, ev + sv * HOOK_CLR, ev + sv * (HOOK_CLR + POST_W)))
            out.append(bx(lr, lf, y - hook_w / 2, y + hook_w / 2, ev - sv * LIP_OVER, ev + sv * (HOOK_CLR + POST_W)))
    if wall:
        ey = cy + wall * ly / 2
        out.append(bx(u_rear_face - 0.6, CAR_BACK + 0.4, ey + wall * HOOK_CLR, ey + wall * (HOOK_CLR + 1.4), cv - hv / 2, cv + hv / 2))
    if pad_t is not None:
        for sy in (-1, 1):
            for sv in (-1, 1):
                out.append(cu(1.5, CAR_BACK + 0.3, CAR_BACK - PAD, cy + sy * (ly / 2 - 3.5), cv + sv * (hv / 2 - 3.5)))
    return out


def part_u_front(name):
    return CAR_BACK - PAD


def carrier_adds():
    adds = [cu(h.POST_D / 2, CAR_FRONT - 0.2, h.STANDOFF_END_U, y, v) for y, v in h.post_points()]       # display posts
    rear = []
    for name, p in REAR_PARTS.items():
        uf = CAR_BACK - PAD
        rear += rail_hooks(p["c"][0], p["c"][1], p["size"][0], p["size"][1], uf - p["t"], p["hook_y"], p["hook_w"], p["wall"], pad_t=p["t"])
    rear += rail_hooks(XIAO_YC, V_CAM, XIAO_W, XIAO_H, XIAO_BACK, (-6.0, 4.0), 5.0, 0)                    # stack back is held by lips too
    return adds, rear


def xiao_sleeve():
    xw, xh = XIAO_W / 2 + 0.3, XIAO_H / 2 + 0.3
    outer = bx(CAR_FRONT - 0.2, XIAO_FRONT - 1.5, XIAO_YC - xw - 1.6, XIAO_YC + xw + 1.6, V_CAM - xh - 1.6, V_CAM + xh + 1.6)
    inner = bx(CAR_FRONT - 1, XIAO_FRONT, XIAO_YC - xw, XIAO_YC + xw + 3.0, V_CAM - xh, V_CAM + xh)
    return (outer - inner) & ball(RI - 0.5)


def carrier_cuts():
    xw, xh = XIAO_W / 2 + 0.3, XIAO_H / 2 + 0.3
    c = [bx(CAR_BACK - 1, CAR_FRONT + 1, XIAO_YC - xw, XIAO_YC + xw, V_CAM - xh, V_CAM + xh)]                  # stack passes through
    c.append(bx(CAR_BACK - 1, CAR_FRONT + 1, XIAO_YC + xw - 0.5, 38.0, V_CAM - 6.5, V_CAM + 6.5))              # USB-C plug access
    for y, v in h.post_points() + h.plate_boss_points():
        c.append(cu(h.M2_CLR / 2, CAR_BACK - 1, CAR_FRONT + h.POST_D, y, v))
        c.append(cu(CBORE_D / 2, CAR_BACK - 1, CAR_BACK + CBORE_DEPTH, y, v))
    ang = math.degrees(math.atan2(h.HDR12_VENDOR[1], h.HDR12_VENDOR[0]))
    sy, sv = pol(ang, 43.0, 0.0, h.V_L)
    c.append(bd.Pos(0, sy, sv) * bd.Rot(ang, 0, 0) * bx(CAR_BACK - 1, CAR_FRONT + 1, -2.75, 2.75, -8.0, 8.0))   # 12-pin cable
    for y, v in TIE_SLOTS:
        c.append(bx(CAR_BACK - 1, CAR_FRONT + 1, y - 1.6, y + 1.6, v - 0.8, v + 0.8))
    return fuse(c)


@model
def head3_carrier():
    plate = bx(CAR_BACK, CAR_FRONT, -BIG, BIG, -BIG, BIG) & ball(RI - 0.3)
    front_adds, rear_adds = carrier_adds()
    body = plate + (fuse(front_adds) & ball(RI - 0.3)) + xiao_sleeve() + (fuse(rear_adds) & ball(RI - 0.3))
    body = W(body) & h.wbox(-ZF + FOOT_T + 0.6)
    body = body - W(carrier_cuts())
    return finish(body, "head3_carrier", GREY)


def adapter_solid(servo):
    """plate between the foot and the servo horn. The horn arms are glued flat to its underside; pins enter the horn's holes."""
    hn = SERVOS[servo]["horn"]
    z0 = Z_SEAT
    p = bd.Pos(0, 0, Z_FOOT - PLATE_T / 2) * bd.Cylinder(PLATE_R, PLATE_T)
    cuts = [bd.Pos(0, 0, z0 + hn["recess_t"] / 2 - 0.05) * bd.Cylinder(hn["recess_d"] / 2, hn["recess_t"] + 0.1)]    # horn screw head
    for k in range(4):
        x, y = pol(45 + 90 * k, FOOT_PCD_R)
        cuts.append(bd.Pos(x, y, Z_FOOT - PLATE_T / 2) * bd.Cylinder(1.2, PLATE_T + 2))
        cuts.append(bd.Pos(x, y, z0 + 0.8 - 0.05) * bd.Cylinder(2.1, 1.7))
    cuts.append(bd.Pos(0, CABLE_Y, Z_FOOT - PLATE_T / 2) * bd.Cylinder(CABLE_D / 2 + 1.1, PLATE_T + 2))
    for sy in (-TIE_Y, TIE_Y):
        cuts.append(bd.Pos(TIE_X, sy, Z_FOOT - PLATE_T / 2) * bd.Box(5.5, 2.8, PLATE_T + 2))
    p = p - fuse(cuts)
    for px in hn["pins"]:                                      # locating pins into the arm holes (hole 1.2, pin 1.0)
        p = p + bd.Pos(px, 0, z0 - hn["pin_l"] / 2 + 0.1) * bd.Cylinder(hn["pin_d"] / 2, hn["pin_l"] + 0.2)
    return p


@model
def head3_adapter_sg90():
    return finish(adapter_solid("sg90"), "head3_adapter_sg90", GREY)


@model
def head3_adapter_gh37d():
    return finish(adapter_solid("gh37d"), "head3_adapter_gh37d", GREY)


def base_cup_solid(servo):
    s = SERVOS[servo]
    zt, zb, hc = z_plate(servo), z_bot(servo), cup_h(servo)
    slope = BASE_R_BOT - BASE_R_TOP
    outer = bd.Pos(0, 0, zb + hc / 2) * bd.Cone(BASE_R_BOT, BASE_R_TOP, hc)
    hi = hc - BASE_TOP_T
    ri_bot = BASE_R_BOT - BASE_WALL
    ri_top = ri_bot - slope * hi / hc
    inner = bd.Pos(0, 0, zb + hi / 2 - 0.05) * bd.Cone(ri_bot, ri_top, hi + 0.1)
    body = outer - inner
    zc_top = Z_FOOT - 1.0
    collar = bd.Pos(0, 0, (zt - 0.5 + zc_top) / 2) * (bd.Cylinder(COLLAR_R[1], zc_top - zt + 0.5) - bd.Cylinder(COLLAR_R[0], zc_top - zt + 1.0))
    body = body + collar
    bosses = fuse([bd.Pos(*pol(a, BOSS_R_POS), zb + 6.0) * bd.Cylinder(4.2, 12.0) for a in (90, 210, 330)])
    body = body + (bosses & outer)
    cuts = [bd.Pos(*pol(a, BOSS_R_POS), zb + 4.9) * bd.Cylinder(1.3, 10.2) for a in (90, 210, 330)]   # M3 self-tap pilots
    xc = s["L"] / 2 - s["shaft_off"]
    cuts.append(bd.Pos(xc, 0, zt - BASE_TOP_T / 2) * bd.Box(s["L"] + 1.0, s["Wd"] + 1.0, BASE_TOP_T + 2))      # body pocket
    for sx in (-1, 1):                                                                                          # tab screw pilots
        cuts.append(bd.Pos(xc + sx * s["hole_pitch"] / 2, 0, zt - BASE_TOP_T / 2) * bd.Cylinder(s["hole_d"] * 0.42, BASE_TOP_T + 2))
    cuts.append(bd.Pos(0, CABLE_Y, zt - BASE_TOP_T / 2) * bd.Cylinder(CABLE_D / 2 + 0.5, BASE_TOP_T + 2))     # wires go up here
    return body - fuse(cuts)


@model
def head3_base_cup_sg90():
    return finish(base_cup_solid("sg90"), "head3_base_cup_sg90", GREY)


@model
def head3_base_cup_gh37d():
    return finish(base_cup_solid("gh37d"), "head3_base_cup_gh37d", GREY)


def base_plate_solid(servo):
    zb = z_bot(servo)
    p = bd.Pos(0, 0, zb - BASE_PLATE_T / 2) * bd.Cylinder(BASE_R_BOT, BASE_PLATE_T)
    cuts = []
    for a in (90, 210, 330):
        x, y = pol(a, BOSS_R_POS)
        cuts.append(bd.Pos(x, y, zb - BASE_PLATE_T / 2) * bd.Cylinder(1.7, BASE_PLATE_T + 2))
        cuts.append(bd.Pos(x, y, zb - BASE_PLATE_T + 1.1 - 0.05) * bd.Cylinder(3.1, 2.3))
    return p - fuse(cuts)


@model
def head3_base_plate_sg90():
    return finish(base_plate_solid("sg90"), "head3_base_plate_sg90", GREY)


@model
def head3_base_plate_gh37d():
    return finish(base_plate_solid("gh37d"), "head3_base_plate_gh37d", GREY)


SG_SHAFT = (1.525, 27.785)      # shaft centre in the STEP's own frame (x along the tabs, z across); y = shaft axis
SG_HORN_TOP_Y = 37.92           # top face of the double-arm horn in the STEP frame
SG_KEEP = ("NAUO1", "NAUO3", "NAUO5", "NAUO6", "NAUO7")    # body, double-arm horn, 2 tab screws, horn screw
SG_NAMES = {"NAUO1": "body", "NAUO3": "horn", "NAUO5": "tab_screw_1", "NAUO6": "tab_screw_2", "NAUO7": "horn_screw"}


def _world_leaves(node, parent=None):
    here = (bd.Location() if parent is None else parent) * node.location
    if node.children:
        for c in node.children:
            yield from _world_leaves(c, here)
    else:
        yield str(node.label), node.located(here)


def sg90_real():
    """the real Tower Pro SG90 (STEP from GrabCAD) placed so that the horn top touches the adapter plate"""
    src = read_xbf(h.HERE / "vendor" / "sg90_tower_pro.xbf")
    plane = bd.Plane(origin=(-SG_SHAFT[0], SG_SHAFT[1], Z_SEAT - SG_HORN_TOP_Y), x_dir=(1, 0, 0), z_dir=(0, -1, 0))
    loc = bd.Location(plane)
    out = []
    for name, leaf in _world_leaves(src):
        if name in SG_KEEP:
            sh = loc * leaf
            sh.label = "env_sg90_" + SG_NAMES[name]
            out.append(sh)
    return out


def servo_env(servo):
    """box model of the servo + horn (used for the GH-S37D, which has no CAD)"""
    s = SERVOS[servo]
    zt = z_tab(servo)
    xc = s["L"] / 2 - s["shaft_off"]
    zb_servo = zt - below_tab(servo)
    ztop = zt + s["body_top_above_tab"]
    body = bd.Pos(xc, 0, (zb_servo + ztop) / 2) * bd.Box(s["L"], s["Wd"], ztop - zb_servo)
    tabs = bd.Pos(xc, 0, zt - s["tab_t"] / 2) * bd.Box(s["tab_span"], s["Wd"], s["tab_t"])
    housing = bd.Pos(0, 0, (ztop + zt + s["housing_above_tab"]) / 2) * bd.Cylinder(s["Wd"] / 2, zt + s["housing_above_tab"] - ztop)
    return finish(body + tabs + housing, f"env_servo_{servo}", SERVO_BLUE)


def horn_env(servo):
    hn = SERVOS[servo]["horn"]
    arms = bd.Pos(0, 0, Z_SEAT - 0.7) * bd.Box(2 * hn["half"], hn["arm_w"], 1.4)
    hub = bd.Pos(0, 0, (Z_SEAT - 1.4 + z_tab(servo) + SERVOS[servo]["housing_above_tab"]) / 2) * bd.Cylinder(3.45, Z_SEAT - 1.4 - z_tab(servo) - SERVOS[servo]["housing_above_tab"])
    return finish(arms + hub, f"env_horn_{servo}", HORN_GREY)


def servo_parts(servo=SERVO_DEFAULT):
    return sg90_real() if servo == "sg90" else [servo_env(servo), horn_env(servo)]


# =================================================================================================
# ASSEMBLIES
# =================================================================================================
def mirrored(shape, label):
    m = bd.mirror(shape, bd.Plane.XZ)
    m.label = label
    m.color = shape.color
    return m


def real_loc(plane):
    return bd.Rot(0, -TILT, 0) * bd.Location(plane)


def vendor(name, plane, label, color=None):
    s = real_loc(plane) * read_xbf(h.HERE / "vendor" / f"{name}.xbf")
    s.label = label
    if color:
        s.color = color
    return s


def env_parts():
    """bought parts: real Adafruit STEP models (amp 3006, LED ring 1463, speaker 3968) and envelopes for the rest"""
    uf = CAR_BACK - PAD
    ay, av = REAR_PARTS["amp"]["c"]
    amp = vendor("adafruit_3006", bd.Plane(origin=(uf, ay - AMP_SZ[0] / 2, av - AMP_SZ[1] / 2), x_dir=(0, 0, 1), z_dir=(-1, 0, 0)), "env_amp_3006")
    u_ring = h.INNER_BACK_U + RING_PCB3
    ring = vendor("adafruit_1463", bd.Plane(origin=(u_ring, 0, 0), x_dir=(0, 1, 0), z_dir=(-1, 0, 0)), "env_led_ring_1463")
    spk = vendor("adafruit_3968", bd.Plane(origin=(u_ring, 0, 0), x_dir=(0, 1, 0), z_dir=(1, 0, 0)), "env_speaker_3968")
    xiao = bx(XIAO_BACK, XIAO_FRONT, XIAO_YC - XIAO_W / 2, XIAO_YC + XIAO_W / 2, V_CAM - XIAO_H / 2, V_CAM + XIAO_H / 2) \
        + bx(XIAO_FRONT, XIAO_FRONT + BARREL_L, -LENS_SQ / 2, LENS_SQ / 2, V_CAM - LENS_SQ / 2, V_CAM + LENS_SQ / 2)
    plug = bx(XIAO_BACK - 0.5, XIAO_BACK + 5.0, XIAO_YC + XIAO_W / 2, XIAO_YC + XIAO_W / 2 + XIAO_PLUG_L, V_CAM - 4.5, V_CAM + 4.5)
    by, bv = REAR_PARTS["buck"]["c"]
    py_, pv = REAR_PARTS["perf"]["c"]
    ang = math.degrees(math.atan2(h.HDR12_VENDOR[1], h.HDR12_VENDOR[0]))
    hy, hv = pol(ang, 37.65, 0.0, h.V_L)
    plug12 = bd.Pos(0, hy, hv) * bd.Rot(ang, 0, 0) * bx(h.BOARD_U0 - 5.2, h.BOARD_U0 - 1.9, -6.8, 6.8, -4.35, 4.35)
    out = [amp, ring, spk,
           finish(W(xiao), "env_xiao_stack", "#2da44e"),
           finish(W(plug), "env_xiao_usb_plug", "#6e7781"),
           finish(W(h.board_env(uf, by, bv, BUCK_SZ[0], BUCK_SZ[1], BUCK_H, inset=1.8, pcb=BUCK_T)), "env_buck", "#bf8700"),
           finish(W(h.board_env(uf, py_, pv, PERF_SZ[0], PERF_SZ[1], PERF_H, inset=1.8, pcb=PERF_T)), "env_power_perfboard", "#9a6700"),
           finish(W(plug12), "env_plug_12pin", "#6e7781"),
           ant_env()]
    return out


def printed_children(servo=SERVO_DEFAULT):
    ear = head3_ear_outer().shape
    inner = head3_ear_inner().shape
    cheek = head3_cheek().shape
    adapter = head3_adapter_sg90() if servo == "sg90" else head3_adapter_gh37d()
    cup = head3_base_cup_sg90() if servo == "sg90" else head3_base_cup_gh37d()
    plate = head3_base_plate_sg90() if servo == "sg90" else head3_base_plate_gh37d()
    out = [head3_front().shape, head3_rear().shape, head3_carrier().shape, head3_spk_clamp().shape,
           ear, mirrored(ear, "head3_ear_outer_R"), inner, mirrored(inner, "head3_ear_inner_R"),
           head3_teeth().shape, cheek, mirrored(cheek, "head3_cheek_R"), head3_crown().shape,
           adapter.shape, cup.shape, plate.shape]
    return out


@model
def lumi_v3_printed():
    """printed parts + base + servo envelope (light: no vendor board). Default servo: SG90."""
    kids = printed_children() + servo_parts()
    return bd.Compound(children=kids, label="lumi_v3_printed")


@model
def lumi_v3_full():
    """everything: printed parts, base, servo, the real Waveshare 2.1B and Adafruit parts, envelopes for the rest"""
    kids = printed_children() + servo_parts() + env_parts() + [h.board_vendor()]
    return bd.Compound(children=kids, label="lumi_v3_full")


# =================================================================================================
# PRINT ORIENTATION (Bambu A1, bed 256 x 256 x 256, no AMS: one plate = one colour)
#   front shell  face down (overhang 30.5 deg max, no supports except the 4 foot screw bosses)
#   rear lid     seam down, dome up (inner overhang up to 60 deg near the back panel: supports on, see notes)
#   carrier      rear side down (supports under the plate; the hook lips sit on the bed), teeth back down, ears on their back, inlays flat
#   base cup     servo-tab plate down, adapter and base plate upside down so pockets/counterbores face up
# Positions are bed coordinates in mm (bed centre = 128, 128). Each p_* model is one part, each plate_* one print job.
# =================================================================================================
BED = 256.0
ROT_OPEN_DOWN = bd.Rot(0, 90 + TILT, 0)       # world part of the shells -> open side (+u) down
ROT_BACK_DOWN = bd.Rot(0, -90 + TILT, 0)      # world part -> back side (-u) down
ROT_FACE_FLAT = bd.Rot(0, -90, 0)             # face-frame part -> thickness along u becomes Z (u up)
ROT_FLIP = bd.Rot(180, 0, 0)
ROT_EAR = bd.Rot(-90, 0, 0)                   # local ear frame: back face (+y) down, ear lies along +y


def pr(shape, rot, cx, cy, label, color):
    s = rot * shape
    bb = s.bounding_box()
    s = bd.Pos(cx - (bb.min.X + bb.max.X) / 2, cy - (bb.min.Y + bb.max.Y) / 2, -bb.min.Z) * s
    s.label = label
    s.color = color
    return s


def part_front(cx=128, cy=128):
    return pr(head3_front().shape, ROT_OPEN_DOWN, cx, cy, "head3_front", GREY)


def part_test_face(cx=128, cy=128):
    return pr(head3_test_face().shape, ROT_OPEN_DOWN, cx, cy, "head3_test_face", GREY)


def part_rear(cx=128, cy=128):
    return pr(head3_rear().shape, ROT_OPEN_DOWN, cx, cy, "head3_rear", GREY)


def part_carrier(cx=128, cy=128):
    return pr(head3_carrier().shape, ROT_BACK_DOWN, cx, cy, "head3_carrier", GREY)


def part_spk_clamp(cx=128, cy=128):
    return pr(head3_spk_clamp().shape, ROT_BACK_DOWN, cx, cy, "head3_spk_clamp", GREY)


def part_ear(cx=128, cy=128, tag=""):
    return pr(ear_outer_local(), ROT_EAR, cx, cy, "head3_ear_outer" + tag, WHITE)


def part_inlay(cx=128, cy=128, tag=""):
    return pr(ear_inner_local(), ROT_EAR, cx, cy, "head3_ear_inner" + tag, PINK)


def part_teeth(cx=128, cy=128):
    return pr(head3_teeth().shape, ROT_BACK_DOWN, cx, cy, "head3_teeth", WHITE)


def part_cheek(cx=128, cy=128, tag=""):
    return pr(lumps(CHEEK_SPEC) - local_ball(), bd.Rot(0, 0, 0), cx, cy, "head3_cheek" + tag, WHITE)


def part_crown(cx=128, cy=128):
    return pr(lumps(CROWN_SPEC) - local_ball(), bd.Rot(0, 0, 0), cx, cy, "head3_crown", WHITE)


def part_adapter(servo, cx=128, cy=128):
    return pr(adapter_solid(servo), ROT_FLIP, cx, cy, f"head3_adapter_{servo}", GREY)


def part_cup(servo, cx=128, cy=128):
    return pr(base_cup_solid(servo), ROT_FLIP, cx, cy, f"head3_base_cup_{servo}", GREY)


def part_base_plate(servo, cx=128, cy=128):
    return pr(base_plate_solid(servo), ROT_FLIP, cx, cy, f"head3_base_plate_{servo}", GREY)


def plate(label, kids):
    return bd.Compound(children=kids, label=label)


@model
def p_front():
    return part_front()


@model
def p_test_face():
    return part_test_face()


@model
def p_rear():
    return part_rear()


@model
def p_carrier():
    return part_carrier()


@model
def p_spk_clamp():
    return part_spk_clamp()


@model
def p_ear_outer():
    return part_ear()


@model
def p_ear_inner():
    return part_inlay()


@model
def p_teeth():
    return part_teeth()


@model
def p_cheek():
    return part_cheek()


@model
def p_crown():
    return part_crown()


@model
def p_adapter_sg90():
    return part_adapter("sg90")


@model
def p_adapter_gh37d():
    return part_adapter("gh37d")


@model
def p_base_cup_sg90():
    return part_cup("sg90")


@model
def p_base_cup_gh37d():
    return part_cup("gh37d")


@model
def p_base_plate():
    return part_base_plate("sg90")


@model
def plate_0_grey_test_face():
    return plate("plate_0_grey_test_face", [part_test_face()])


@model
def plate_1_grey_front():
    return plate("plate_1_grey_front", [part_front()])


@model
def plate_2_grey_lid_carrier():
    kids = [part_rear(65, 75), part_carrier(190, 75), part_spk_clamp(60, 195)]
    return plate("plate_2_grey_lid_carrier", kids)


def base_plate_job(servo):
    return plate(f"plate_base_{servo}", [part_cup(servo, 70, 100), part_base_plate(servo, 180, 100), part_adapter(servo, 128, 190)])


@model
def plate_3_grey_base_sg90():
    return base_plate_job("sg90")


@model
def plate_3_grey_base_gh37d():
    return base_plate_job("gh37d")


@model
def plate_4_white():
    kids = [part_ear(60, 128, "_1"), part_ear(105, 128, "_2"), part_teeth(160, 128), part_cheek(200, 100, "_1"),
            part_cheek(200, 160, "_2"), part_crown(230, 128)]
    return plate("plate_4_white", kids)


@model
def plate_5_pink():
    return plate("plate_5_pink", [part_inlay(110, 128, "_1"), part_inlay(145, 128, "_2")])


if __name__ == "__main__":
    lumi_v3_printed()
    lumi_v3_full()
