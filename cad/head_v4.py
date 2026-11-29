"""Lumi v4: seated bunny. A small round head (the display fills the whole face, like the ESP-VoCat) on a body that holds
all the electronics; the camera sits in the chest ("bell" button) tilted up to see faces.

World frame: Z up, +X forward, pan axis = Z. Body: revolved egg, rim at z = 0. Head: sliced sphere, centre at Z_H, face tilted up TILT_H.
Head parts are built in a head-centred frame (face frame u,y,v tilted to "hc world"), then placed with PH().
One colour per part (no AMS): grey body/head, white ears/paws/tail/bell, pink ear inlays/cheek discs.
Every number marked VERIFY is a guess. Real vendor models: Waveshare 2.1B, Adafruit 3006/1463/3968, Tower Pro SG90.
"""
import copy
import math

import build123d as bd
from cadgen import model, read_xbf

import head_v2 as h2
import head_v3 as v3

BIG = 400.0
GREY, WHITE, PINK = "#a6a9ae", "#fbf9f2", "#f4a0bc"     # viewer colours (it renders dark); real filament: mid grey, off-white, soft pink

# ---- head -------------------------------------------------------------------------------------------------------
R_H, WALL_H = 46.0, 2.2
RI_H = R_H - WALL_H
TILT_H = 8.0
FACE_FLAT_R = 39.2
G_H = math.sqrt(R_H ** 2 - FACE_FLAT_R ** 2)       # face plane along u from the head centre (16.4)
FACE_T, LIP_T = 2.5, 0.6                           # face plate, front lip that holds the glass (glass sits 0.6 behind the face)
S_H = 1.6                                          # seam plane (front shell / rear cap)
FOOT_Z, FOOT_T = -41.4, 4.0                        # flat foot (hc world z) and its thickness
U_SCREW = 3.1                                      # the two hidden seam screws, along +-y, under the pink cheek discs
Z_FOOT_W = 60.0                                    # world z of the foot underside
Z_H = Z_FOOT_W - FOOT_Z                            # head centre height

BOARD_U0 = G_H - LIP_T - 4.7
STANDOFF_END_U = BOARD_U0 - 6.1
POSTS = [(x, y) for x, y in h2.STANDOFFS_VENDOR]    # (y, v) in the face frame: the board is centred (no offset)
PL_FRONT = STANDOFF_END_U - 4.0
PL_T = 3.0
PL_BACK = PL_FRONT - PL_T
POST_D = 5.4


def bx(u0, u1, y0, y1, v0, v1):
    u0, u1, y0, y1, v0, v1 = min(u0, u1), max(u0, u1), min(y0, y1), max(y0, y1), min(v0, v1), max(v0, v1)
    return bd.Pos((u0 + u1) / 2, (y0 + y1) / 2, (v0 + v1) / 2) * bd.Box(u1 - u0, y1 - y0, v1 - v0)


def cu(r, u0, u1, y, v):
    u0, u1 = min(u0, u1), max(u0, u1)
    return bd.Pos((u0 + u1) / 2, y, v) * bd.Rot(0, 90, 0) * bd.Cylinder(r, u1 - u0)


def cyl_y(r, y0, y1, u, v):
    return bd.Pos(u, (y0 + y1) / 2, v) * bd.Rot(90, 0, 0) * bd.Cylinder(r, abs(y1 - y0))


def cz(r, z0, z1, x, y):
    z0, z1 = min(z0, z1), max(z0, z1)
    return bd.Pos(x, y, (z0 + z1) / 2) * bd.Cylinder(r, z1 - z0)


def ball(r):
    return bd.Rot(0, 90, 0) * bd.Sphere(r)


def fuse(shapes):
    out = None
    for s in shapes:
        out = s if out is None else out + s
    return out


def pol(ang, rad):
    return rad * math.cos(math.radians(ang)), rad * math.sin(math.radians(ang))


def TH(s):
    return bd.Rot(0, -TILT_H, 0) * s


def PH(s):
    return bd.Pos(0, 0, Z_H) * s


def wbox(z0, z1=BIG):
    return bd.Pos(0, 0, (z0 + z1) / 2) * bd.Box(2 * BIG, 2 * BIG, z1 - z0)


def soft(shape, edges, radii, what=""):
    """fillet with the largest radius the kernel accepts; reports when an edge has to stay sharp"""
    edges = list(edges)
    for r in radii:
        try:
            out = bd.fillet(edges, r)
            if out.is_valid and out.volume > 0:
                return out
        except Exception:
            pass
    print("SOFT: could not round", what)
    return shape


def finish(shape, label, color):
    shape.label = label
    shape.color = color
    return shape


def unit(v):
    n = math.sqrt(sum(c * c for c in v))
    return tuple(c / n for c in v)


def surface_frame(n, r):
    n = unit(n)
    x = unit((-n[1] * n[0], 1.0 - n[1] * n[1], -n[1] * n[2]))
    return bd.Location(bd.Plane(origin=tuple(r * c for c in n), x_dir=x, z_dir=n))


def f2h(u, y, v):
    c, s = math.cos(math.radians(TILT_H)), math.sin(math.radians(TILT_H))
    return (u * c - v * s, y, u * s + v * c)


# =================================================================================================
# HEAD
# =================================================================================================
def head_shell():
    o = bx(-BIG, G_H, -BIG, BIG, -BIG, BIG) & ball(R_H)
    o = TH(o) & wbox(FOOT_Z)
    try:
        o = o.fillet(1.8, list(o.edges().filter_by(bd.GeomType.CIRCLE)))
    except Exception:
        pass
    c = TH(bx(-BIG, G_H - FACE_T, -BIG, BIG, -BIG, BIG) & ball(RI_H)) & wbox(FOOT_Z + FOOT_T)
    return o - c


def front_cuts():
    c = [cu(36.3, G_H - FACE_T - 1, G_H - LIP_T, 0, 0), cu(35.5, G_H - LIP_T - 0.1, G_H + 1, 0, 0)]    # glass pocket + lip opening
    c += [head_sector(HEAD_GROOVE, ph + SNAP_H_ARC / 2 - SNAP_H_BUMP_ARC - 1.0, ph + SNAP_H_ARC / 2 + 1.0) for ph in SNAP_H_PHI]
    return TH(fuse(c))


# ---- head snap (replaces the two seam screws): the cap's ring that reaches into the front shell carries four
# tangential spring arms (they bend in the print layers, like the floor arms); a bump on each clicks into a short
# groove inside the front shell. Open by pulling the cap backwards (hold the ears). Face frame: u along X, rho = radius
# about the face axis, phi = angle about the face axis from +v (top). No arm at the bottom (chin step).
SNAP_H_PHI = (35.0, -35.0, 115.0, -115.0)
SNAP_H_ARC, SNAP_H_BUMP_ARC = 30.0, 10.0
SNAP_H_U0 = S_H + 0.8                              # arms start here (cut free from the ring root), end at the plate (PL_BACK)
SNAP_H_GAP = 1.0                                   # free-end gap (mm)
HEAD_BUMP = [(2.4, 43.0), (2.7, 43.3), (3.7, 44.3), (4.1, 44.3), (5.6, 43.4), (5.6, 43.0)]   # (u, rho): 45 deg retention, 32 deg lead-in; base sunk into the arm
HEAD_GROOVE = [(2.9, 43.0), (2.9, 43.6), (3.8, 44.5), (5.8, 44.5), (5.8, 43.0)]   # 45 deg seam-side face: 0.1 mm play to the bump


def head_sector(pts, a0, a1):
    """revolve a (u, rho) polygon about the face axis from phi = a0 to a1 (deg)"""
    w = bd.Wire.make_polygon([bd.Vector(u, 0.0, r) for u, r in pts], close=True)
    return bd.Rot(a0, 0, 0) * bd.revolve(bd.Face(w), axis=bd.Axis.X, revolution_arc=a1 - a0)


def head_arm_cuts():
    gap = math.degrees(SNAP_H_GAP / 43.0)
    out = []
    for ph in SNAP_H_PHI:
        a0, a1 = ph - SNAP_H_ARC / 2, ph + SNAP_H_ARC / 2
        out.append(head_sector([(S_H - 0.01, 40.6), (SNAP_H_U0, 40.6), (SNAP_H_U0, 44.4), (S_H - 0.01, 44.4)], a0, a1 + gap))
        out.append(head_sector([(S_H - 0.01, 40.6), (PL_BACK + 0.5, 40.6), (PL_BACK + 0.5, 44.4), (S_H - 0.01, 44.4)], a1, a1 + gap))
    return fuse(out)


def head_bumps():
    return fuse([head_sector(HEAD_BUMP, ph + SNAP_H_ARC / 2 - SNAP_H_BUMP_ARC, ph + SNAP_H_ARC / 2 - 0.3) for ph in SNAP_H_PHI])


def foot_cuts():
    c = []
    zlo, zhi = FOOT_Z - 1, FOOT_Z + FOOT_T + 1
    for k in range(4):
        x, y = pol(45 + 90 * k, 11.0)
        c.append(cz(1.2, zlo, zhi, x, y))
        c.append(cz(2.1, FOOT_Z + FOOT_T - 1.8, zhi, x, y))
    c.append(cz(3.0, zlo, zhi, 0, -13.0))                                          # cable hole
    return fuse(c)


EAR_A, EAR_B, EAR_CZ, EAR_T = 16.0, 34.0, 28.0, 12.0       # chunky pillow ears, about 60 mm long, 32 wide, 12 thick
EAR_FILLET = 5.0
INLAY_A, INLAY_B, INLAY_CZ, POCKET_D, INLAY_T, INLAY_CLR = 9.5, 23.0, 31.0, 1.4, 1.9, 0.2
PEG_D, PEG_X, PEG_L, HOLE_CLR = 5.0, 5.0, 9.0, 0.3
EAR_P = unit((-0.36, 0.30, 0.88))                          # where the ear meets the head (on the rear cap)
EAR_AXIS = unit((-0.18, 0.27, 0.95))                       # ear axis: more upright than the surface normal


def local_ball():
    """the head sphere seen from a surface frame (centre R_H below the origin)"""
    return bd.Pos(0, 0, -R_H) * ball(R_H)


def ear_ball():
    """the head sphere seen from the ear frame"""
    return ear_loc().inverse() * ball(R_H)


def ell_slab(a, b, y0, y1, zc):
    s = bd.extrude(bd.Ellipse(a, b), amount=(y1 - y0) / 2, both=True)
    return bd.Pos(0, (y0 + y1) / 2, zc) * bd.Rot(90, 0, 0) * s


def ear_outer_local():
    body = ell_slab(EAR_A, EAR_B, -EAR_T / 2, EAR_T / 2, EAR_CZ)
    faces = body.faces().sort_by(bd.Axis.Y)
    body = bd.fillet(list(faces[0].edges()) + list(faces[-1].edges()), EAR_FILLET)
    body = body - ell_slab(INLAY_A + INLAY_CLR, INLAY_B + INLAY_CLR, -EAR_T / 2 - 1, -EAR_T / 2 + POCKET_D, INLAY_CZ)
    front = body.faces().sort_by(bd.Axis.Y)[0]
    pocket = [e for w in front.inner_wires() for e in w.edges()]
    body = soft(body, pocket, (0.8, 0.5, 0.3), "ear pocket edge")
    body = body - ear_ball()
    for sx in (-1, 1):
        body = body + bd.Pos(sx * PEG_X, 0, 2.0 - PEG_L / 2 - 0.5) * bd.Cylinder(PEG_D / 2, PEG_L + 2.5)
    return body


def ear_inner_local():
    body = ell_slab(INLAY_A, INLAY_B, -EAR_T / 2 - (INLAY_T - POCKET_D), -EAR_T / 2 + POCKET_D, INLAY_CZ)
    return soft(body, body.faces().sort_by(bd.Axis.Y)[0].edges(), (1.2, 0.9, 0.7), "inlay edge")


def ear_loc():
    n, z = EAR_P, EAR_AXIS
    x = unit((-z[1] * z[0], 1.0 - z[1] * z[1], -z[1] * z[2]))
    return bd.Location(bd.Plane(origin=tuple(R_H * c for c in n), x_dir=x, z_dir=z))


def ear_holes():
    hole = fuse([bd.Pos(sx * PEG_X, 0, -6.5) * bd.Cylinder((PEG_D + HOLE_CLR) / 2, 14.0) for sx in (-1, 1)])
    left = ear_loc() * hole
    return left + bd.mirror(left, bd.Plane.XZ)


def cheek_loc(s):
    return surface_frame(unit(f2h(U_SCREW, s * math.sqrt(R_H ** 2 - U_SCREW ** 2), 0)), R_H)


def cheek_local():
    d = bd.Pos(0, 0, (2.4 - 3.0) / 2) * bd.Cylinder(9.0, 5.4)
    d = soft(d, d.faces().sort_by(bd.Axis.Z)[-1].edges(), (1.8, 1.4, 1.0), "cheek edge")
    return d - local_ball()


CHIN_V = -31.0                                     # the seam steps back under the head so the whole foot stays in the front shell


def chin_box(extra=0.0):
    return TH(bx(-32.0 - extra, S_H + (1.0 if extra else 0.0), -24.0 - extra, 24.0 + extra, -BIG, CHIN_V + extra))


@model
def head4_front():
    f = (head_shell() & TH(bx(S_H, BIG, -BIG, BIG, -BIG, BIG))) + (head_shell() & chin_box())
    f = f - front_cuts() - foot_cuts()
    rim = [e for e in f.edges().filter_by(bd.GeomType.CIRCLE) if abs(e.radius - 35.5) < 0.05]
    rim = sorted(rim, key=lambda e: -(e.center().X * math.cos(math.radians(TILT_H)) + e.center().Z * math.sin(math.radians(TILT_H))))[:1]
    f = soft(f, rim, (0.5, 0.35), "glass opening edge")
    return finish(PH(f), "head4_front", GREY)


def spigot_adds():
    ring = TH(bx(S_H - 0.5, PL_BACK, -BIG, BIG, -BIG, BIG) & (ball(RI_H - 0.2) - ball(RI_H - 2.6)))
    ring = ring + TH(bx(S_H - 2.0, S_H, -BIG, BIG, -BIG, BIG) & (ball(RI_H + 1.0) - ball(RI_H - 2.6)))     # root: ties the ring into the cap wall
    return ring - TH(head_arm_cuts()) + TH(head_bumps())


@model
def head4_cap():
    c = head_shell() & TH(bx(-BIG, S_H, -BIG, BIG, -BIG, BIG))
    c = (c + (spigot_adds() & wbox(FOOT_Z + FOOT_T + 0.2))) - chin_box(0.2)     # notch: open toward the face, the cap slides on along u
    c = c - ear_holes()
    return finish(PH(c), "head4_cap", GREY)


@model
def head4_plate():
    """display carrier plate: 4 posts to the display's M2 standoffs, clamped between the cap's spigot and the glass lip"""
    plate = bx(PL_BACK, PL_FRONT, -BIG, BIG, -BIG, BIG) & ball(RI_H - 0.3)
    posts = fuse([cu(POST_D / 2, PL_FRONT - 0.2, STANDOFF_END_U, y, v) for y, v in POSTS])
    body = TH(plate + posts) & wbox(FOOT_Z + FOOT_T + 0.6)
    cuts = []
    for y, v in POSTS:
        cuts.append(cu(1.2, PL_BACK - 1, PL_FRONT + POST_D, y, v))
        cuts.append(cu(2.1, PL_BACK - 1, PL_BACK + 1.8, y, v))
        # stepped bridge over the counterbore (the plate prints back face down): a band as wide as the hole, then a square
        cuts.append(bx(PL_BACK + 1.79, PL_BACK + 1.8 + BRIDGE_STEP, y - 1.2, y + 1.2, v - 1.72, v + 1.72))
        cuts.append(bx(PL_BACK + 1.79, PL_BACK + 1.8 + 2 * BRIDGE_STEP, y - 1.2, y + 1.2, v - 1.2, v + 1.2))
    ang = math.degrees(math.atan2(h2.HDR12_VENDOR[1], h2.HDR12_VENDOR[0]))
    sy, sv = pol(ang, 34.5)
    cuts.append(bd.Pos(0, sy, sv) * bd.Rot(ang, 0, 0) * bx(PL_BACK - 1, PL_FRONT + 1, -2.75, 2.75, -7.0, 7.0))
    return finish(PH(body - TH(fuse(cuts))), "head4_plate", GREY)


@model
def head4_ear_outer():
    return finish(PH(ear_loc() * ear_outer_local()), "head4_ear_outer", WHITE)


@model
def head4_ear_inner():
    return finish(PH(ear_loc() * ear_inner_local()), "head4_ear_inner", PINK)


@model
def head4_cheek():
    return finish(PH(cheek_loc(1) * cheek_local()), "head4_cheek", PINK)


def mirrored(shape, label):
    m = bd.mirror(shape, bd.Plane.XZ)
    m.label = label
    m.color = shape.color
    return m


def board_vendor4():
    plane = bd.Plane(origin=(BOARD_U0, 0, 0), x_dir=(0, 1, 0), z_dir=(1, 0, 0))
    s = PH(bd.Rot(0, -TILT_H, 0) * bd.Location(plane) * read_xbf(h2.HERE / "vendor" / "waveshare_2p1B.xbf"))
    return s


# =================================================================================================
# BODY PROFILE (round seated-bunny pear from the reference image; rim at z = 0, bottom flare kept at 45 deg for printing)
# =================================================================================================
OUT = [(40.5, 0.0), (44.8, 4.5), (47.8, 11.0), (48.8, 19.0), (47.5, 28.0), (43.5, 38.0), (36.5, 47.5), (29.5, 54.0), (26.0, 57.0)]
BODY_WALL = 2.4
RIM_TOP, OPEN_R = 57.5, 22.0
LIP_R = OUT[0][0] - 2.6                             # opening at the bottom (the floor plate fits in here)


def p3(r, z):
    return (r, 0.0, z)


def _sample(n=160):
    e = bd.Spline(*[p3(r, z) for r, z in OUT])
    out = []
    for i in range(n + 1):
        q = e.position_at(i / n)
        out.append((q.X, q.Z))
    return out


OUT_S = _sample()


def offset_pts(pts, t):
    out, n = [], len(pts)
    for i, (r, z) in enumerate(pts):
        r0, z0 = pts[max(i - 1, 0)]
        r1, z1 = pts[min(i + 1, n - 1)]
        tx, tz = r1 - r0, z1 - z0
        L = math.hypot(tx, tz)
        tx, tz = tx / L, tz / L
        out.append((r - t * tz, z + t * tx))
    return out


INS_S = [(LIP_R, -1.0), (LIP_R, 3.6)] + [q for q in offset_pts(OUT_S, BODY_WALL) if q[1] >= 7.0]


def interp(pts, z):
    if z <= pts[0][1]:
        return pts[0][0]
    for (r0, z0), (r1, z1) in zip(pts, pts[1:]):
        if z0 <= z <= z1 and z1 > z0:
            return r0 + (r1 - r0) * (z - z0) / (z1 - z0)
    return pts[-1][0]


def r_out(z):
    return interp(OUT_S, z)


def r_in(z):
    return interp(INS_S, z)


def normal_out(z):
    for (r0, z0), (r1, z1) in zip(OUT_S, OUT_S[1:]):
        if z0 <= z <= z1 and z1 > z0:
            tx, tz = r1 - r0, z1 - z0
            L = math.hypot(tx, tz)
            return (tz / L, -tx / L)
    return (1.0, 0.0)


def rev(edges):
    return bd.revolve(bd.Face(bd.Wire(edges)), axis=bd.Axis.Z)


def outer_rev():
    e = [bd.Spline(*[p3(r, z) for r, z in OUT]), bd.Line(p3(*OUT[-1]), p3(OPEN_R, RIM_TOP)),
         bd.Line(p3(OPEN_R, RIM_TOP), p3(0, RIM_TOP)), bd.Line(p3(0, RIM_TOP), p3(0, 0)), bd.Line(p3(0, 0), p3(*OUT[0]))]
    return rev(e)


def inner_rev(extra=0.0):
    ins = INS_S if not extra else [(LIP_R, -1.0), (LIP_R, 3.6)] + [q for q in offset_pts(OUT_S, BODY_WALL + extra) if q[1] >= 7.0]
    rest = ins[2:]
    pts = [ins[1]] + rest[::14] + ([rest[-1]] if (len(rest) - 1) % 14 else [])
    e = [bd.Line(p3(*ins[0]), p3(*ins[1])), bd.Spline(*[p3(r, z) for r, z in pts]),
         bd.Line(p3(*pts[-1]), p3(OPEN_R, RIM_TOP + 1)), bd.Line(p3(OPEN_R, RIM_TOP + 1), p3(0, RIM_TOP + 1)),
         bd.Line(p3(0, RIM_TOP + 1), p3(0, -1.0)), bd.Line(p3(0, -1.0), p3(*ins[0]))]
    return rev(e)


def box_w(x0, x1, y0, y1, z0, z1):
    return bd.Pos((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2) * bd.Box(abs(x1 - x0), abs(y1 - y0), abs(z1 - z0))


# =================================================================================================
# SERVO + ELECTRONICS DECK (SG90, real numbers from the Tower Pro STEP; see head_v3.SERVOS)
# The deck hangs on three fins: the servo stands on it, the amp slides in under it on rails (the XL4015 is on the floor).
# =================================================================================================
SV = v3.SERVOS["sg90"]
PLATE_T, PLATE_R4 = 6.0, 21.0                       # rides on the bearing tower; still passes the Ø44 neck
Z_SEAT4 = Z_FOOT_W - PLATE_T                       # underside of the adapter plate = top of the horn arms
Z_TAB4 = Z_SEAT4 - SV["horn_top_above_tab"]        # top of the servo tabs
Z_BRK_TOP = Z_TAB4 - SV["tab_t"]                   # top of the deck (tabs rest on it)
BRK_T = 3.0
Z_LEDGE = Z_BRK_TOP - BRK_T                        # underside of the deck, top of the fins
FIN_ANG = (155, 70, -70)                           # clear of the camera stack (front), the boards (sides) and the power port (back)
XS = -1.0                                          # servo body points to the back: the chest stays free for the camera stack
CABLE_Y4 = -13.0
DECK_HOLE = (7.5, -11.5)                           # wires from the head and the servo pass the deck here (inside the bearing tower)
# The deck goes in through the bottom opening (Ø75.8), so it is Ø74.6. It passes the three fins like a bayonet:
# insert it turned BAYO degrees clockwise (seen from above), notches over the fins, lift it just above the fin tops,
# turn it back and set it down; then 3 x M2 into the fins. (The earlier Ø78.5 deck could not get into the body at all.)
FIN_IN = r_in(Z_LEDGE) - 7.0                       # inner edge of the fins (vertical for FIN_DROP, then 45 deg out to the wall)
FIN_DROP = 8.0
FIN_R = FIN_IN + 1.0                               # deck screws into the fins
BRK_R = LIP_R - 0.6
BAYO = 30.0
BAYO_NOTCH_W = 5.6                                 # fin 4.0 + clearance
BRK_FRONT_X = 17.0                                 # the deck is cut flat here (the camera stack and its pin headers pass in front of it)
BRK_NOTCH = (15.0, 19.5)                           # ... and further back to x 15 for |y| < 19.5: room to set the camera holder in after the deck
PAD, LIP_T2, LIP_OVER, POST_W, HOOK_CLR, GAP = 1.2, 1.4, 1.6, 2.4, 0.4, 0.25
DECK_PARTS = {     # c = centre, size (x, y), slide axis, end-wall side, hooks along the slide axis, hook width, wall width
    "amp": dict(c=(-8.0, 21.0), size=(19.05, 17.78), t=1.57, h=2.57, axis="x", wall=-1, hook=(-4.5, 4.5), w=5.0, ww=10.0),
    # wiring board: a perfboard cut to 10 x 7 holes (25.4 x 17.8) for the 5 V and GND buses, the diodes and R1
    "dist": dict(c=(-8.0, -20.0), size=(25.4, 17.78), t=1.6, h=6.6, axis="x", wall=-1, hook=(-7.0, 7.0), w=5.0, ww=10.0),
}


def rails(p, zref, sg):
    """rails on a plate at zref; sg = -1 builds downward (boards hang under the deck)"""
    cx, cy = p["c"]
    sx, sy = p["size"]
    zb = zref + sg * PAD
    la, lb, ca, cb = sx, sy, cx, cy
    mk = lambda a0, a1, b0, b1, z0, z1: box_w(a0, a1, b0, b1, z0, z1)
    zl_f = zb + sg * (p["t"] + GAP)
    zl_r = zl_f + sg * LIP_T2
    out = []
    for s in (-1, 1):
        eb = cb + s * lb / 2
        for ao in p["hook"]:
            a = ca + ao
            out.append(mk(a - p["w"] / 2, a + p["w"] / 2, eb + s * HOOK_CLR, eb + s * (HOOK_CLR + POST_W), zref - sg * 0.3, zl_r))
            out.append(mk(a - p["w"] / 2, a + p["w"] / 2, eb - s * LIP_OVER, eb + s * (HOOK_CLR + POST_W), zl_f, zl_r))
    if p["wall"]:
        ea = ca + p["wall"] * la / 2
        out.append(mk(ea + p["wall"] * HOOK_CLR, ea + p["wall"] * (HOOK_CLR + 1.4), cb - p["ww"] / 2, cb + p["ww"] / 2, zref - sg * 0.3, zb + sg * (p["t"] + 0.6)))
    for sa in (-1, 1):
        for sb in (-1, 1):
            out.append(cz(1.3, zref - sg * 0.3, zb, ca + sa * (la / 2 - 3.0), cb + sb * (lb / 2 - 3.0)))
    return out


@model
def head4_adapter():
    hn = SV["horn"]
    p = cz(PLATE_R4, Z_SEAT4, Z_FOOT_W, 0, 0)
    cuts = [cz(hn["recess_d"] / 2, Z_SEAT4 - 0.1, Z_SEAT4 + hn["recess_t"] + HORN_PLAY, 0, 0)]
    # the head's weight goes into the bearing tower, not into the servo shaft: the horn sits in a pocket with HORN_PLAY
    # of axial play and only turns the plate through its pins
    cuts.append(box_w(-hn["half"] - 0.6, hn["half"] + 0.6, -4.0, 4.0, Z_SEAT4 - 0.1, Z_SEAT4 + HORN_PLAY))
    for k in range(4):
        x, y = pol(45 + 90 * k, 11.0)
        cuts.append(cz(0.9, Z_FOOT_W - 5.0, Z_FOOT_W + 0.1, x, y))
    cuts.append(cz(4.1, Z_SEAT4 - 1, Z_FOOT_W + 1, 0, CABLE_Y4))
    p = p - fuse(cuts)
    for px in hn["pins"]:
        p = p + cz(hn["pin_d"] / 2, Z_SEAT4 - hn["pin_l"], Z_SEAT4 + HORN_PLAY + 0.2, XS * px, 0)
    return finish(p, "head4_adapter", GREY)


# ---- bearing tower: a tube on the deck around the servo. The adapter plate (and the head on it) rests on its rim,
# so the SG90's small shaft bearing only has to turn the head, not carry it. The head and servo wires run inside it.
HORN_PLAY = 0.4
TOWER_RI, TOWER_RO = 18.3, 21.0
TOWER_PEGS = (70.0, -70.0, 145.0, 215.0)
TOWER_PEG_R, TOWER_PEG_D = (TOWER_RI + TOWER_RO) / 2, 3.0


@model
def body4_tower():
    t = cz(TOWER_RO, Z_BRK_TOP, Z_SEAT4, 0, 0) - cz(TOWER_RI, Z_BRK_TOP - 1, Z_SEAT4 + 1, 0, 0)
    t = t - box_w(-BIG, -TOWER_RI + 1.5, -6.9, 6.9, Z_BRK_TOP - 1, Z_TAB4 + 2.8)             # servo tab and its screw head (back)
    pegs = [cz(TOWER_PEG_D / 2, Z_BRK_TOP - 2.4, Z_BRK_TOP + 0.5, *pol(a, TOWER_PEG_R)) for a in TOWER_PEGS]
    return finish(t + fuse(pegs), "body4_tower", GREY)


@model
def body4_deck():
    p = cz(BRK_R, Z_LEDGE, Z_BRK_TOP, 0, 0) & box_w(-BIG, BRK_FRONT_X, -BIG, BIG, Z_LEDGE - 1, Z_BRK_TOP + 1)
    p = p - box_w(BRK_NOTCH[0], BIG, -BRK_NOTCH[1], BRK_NOTCH[1], Z_LEDGE - 1, Z_BRK_TOP + 1)
    adds = []
    for part in DECK_PARTS.values():
        adds += rails(part, Z_LEDGE, -1)
    p = p + fuse(adds)
    xc = XS * (SV["L"] / 2 - SV["shaft_off"])
    cuts = [bd.Pos(xc, 0, (Z_LEDGE + Z_BRK_TOP) / 2) * bd.Box(SV["L"] + 1.0, SV["Wd"] + 1.0, BRK_T + 2)]
    for sx in (-1, 1):
        cuts.append(cz(SV["hole_d"] * 0.42, Z_LEDGE - 1, Z_BRK_TOP + 1, xc + sx * SV["hole_pitch"] / 2, 0))
    cuts.append(cz(4.5, Z_LEDGE - 1, Z_BRK_TOP + 1, *DECK_HOLE))
    cuts += [cz(TOWER_PEG_D / 2 + 0.2, Z_LEDGE - 1, Z_BRK_TOP + 1, *pol(a, TOWER_PEG_R)) for a in TOWER_PEGS]
    for a in FIN_ANG:
        cuts.append(cz(1.2, Z_LEDGE - 1, Z_BRK_TOP + 1, *pol(a, FIN_R)))
        notch = bd.Rot(0, 0, a + BAYO) * box_w(FIN_IN - 0.5, BIG, -BAYO_NOTCH_W / 2, BAYO_NOTCH_W / 2, Z_LEDGE - 1, Z_BRK_TOP + 1)
        cuts.append(notch)
    return finish(p - fuse(cuts), "body4_deck", GREY)


def sg90_real4():
    src = read_xbf(h2.HERE / "vendor" / "sg90_tower_pro.xbf")
    plane = bd.Plane(origin=(-v3.SG_SHAFT[0], v3.SG_SHAFT[1], Z_SEAT4 - v3.SG_HORN_TOP_Y), x_dir=(1, 0, 0), z_dir=(0, -1, 0))
    loc = bd.Rot(0, 0, 180.0) * bd.Location(plane)
    out = []
    for name, leaf in v3._world_leaves(src):
        if name in v3.SG_KEEP:
            sh = loc * leaf
            sh.label = "env_sg90_" + v3.SG_NAMES[name]
            out.append(sh)
    return out


# =================================================================================================
# BODY SHELL
# =================================================================================================
Z_FT = 3.5                                         # top of the floor plate
FLOOR_T = 3.3                                      # floor bottom at z = 0.2 (0.2 above the table, never below the rim)
FLOOR_R = LIP_R - 0.5
# ---- snap-fit floor (no screws): three in-plane spring arms on the floor rim click into a groove in the shell lip;
# a flange on the floor stops it; a pry slot at the back (under the tail) takes a flat screwdriver or a coin edge.
# The arms bend in the print plane (floor printed flat), so the layers are not loaded in peel.
SNAP_ANG = (0.0, 90.0, 270.0)                      # arm centres (deg), clear of the XL4015 standoff pads; the pry slot is at 180 deg
SNAP_ARC = 31.0                                    # arm length in degrees (about 20 mm at r 36.5)
SNAP_T, SNAP_SLOT = 2.2, 1.2                       # arm radial thickness, slot width behind it
SNAP_BUMP_ARC = 12.0                               # bump length at the free end (about 8 mm)
SNAP_BUMP = [(37.3, 1.2), (38.5, 2.4), (38.5, 2.6), (37.3, 3.16)]   # (r, z): 45 deg retention face below, 25 deg lead-in above
FLANGE_R, FLANGE_T = 39.0, 0.8                     # floor flange (hard stop) and the shell counterbore it sits in
CB_R, CB_TOP = 39.3, 1.05
GROOVE = [(37.0, 1.75), (38.7, 1.75), (38.7, 3.0), (37.9, 3.8), (37.0, 3.8)]   # groove in the shell lip (45 deg top: prints without support)

# ---- power port bay: the power connector lives on the FLOOR (back, under the tail), next to the XL4015, so nothing has
# to move when the interior goes from the bench stand into the body. The shell only has a doorway (open to the bottom
# rim, 45 deg gable so it prints without support); the floor carries two cheeks with grooves for a small port cartridge:
#   port_usbc  : bezel with a tunnel for the plug, Adafruit 4090 USB-C breakout on two posts behind it (real CAD)
#   port_cable : bezel with a cable hole, zip-tie bar behind it (any supply on a lead: your 12 V adapter for now)
# The gap under the bezel is where a fingertip or screwdriver pulls the floor out.
PORT_HW, PORT_ZS = 9.0, 12.0                       # doorway half width; straight sides up to PORT_ZS, peak at PORT_ZS + PORT_HW
PORT_DOOR_X = -35.6                                # the doorway cut starts here (inside the lip) and runs outward
PORT_CLR = 0.3
PORT_PLATE_X = (-34.9, -32.5)                      # cartridge plate (in the cheek grooves)
PORT_PLATE_HW, PORT_PLATE_TOP = 10.5, 13.0
PORT_CHEEK_Y, PORT_CHEEK_X1, PORT_CHEEK_TOP = (8.9, 11.9), -31.5, 13.5
PORT_Z0 = Z_FT + 0.1                               # underside of a cartridge (it stands on the floor)
USBC_XF, USBC_Z = -31.3, 6.0                       # Adafruit 4090: front edge of the PCB (x) and PCB underside (z)
USBC_HOLE_Y, USBC_HOLE_BACK = 7.62, 2.54           # its two Ø2.5 holes: 15.24 apart, 2.54 behind the front edge (vendor STEP)
USBC_MID = 2.67                                    # centre of the receptacle above the PCB underside (vendor STEP)
USBC_TUNNEL = (7.0, 3.9)                           # half width / half height of the plug tunnel (overmold up to 13.5 x 7.5)
CABLE_HOLE_R, CABLE_Z = 3.4, 9.0


def gable(hw, z0, zs):
    """(y, z) outline: straight sides from z0 to zs, then 45 deg to a peak"""
    return [(-hw, z0), (hw, z0), (hw, zs), (0.0, zs + hw), (-hw, zs)]


def prism_x(pts, x0, x1):
    w = bd.Wire.make_polygon([bd.Vector((x0 + x1) / 2, y, z) for y, z in pts], close=True)
    return bd.extrude(bd.Face(w), amount=abs(x1 - x0) / 2, both=True)


def port_bay_adds():
    """on the floor: two cheeks with a groove for the cartridge plate, two posts for the USB-C breakout, a zip-tie bar"""
    out = []
    for sg in (-1, 1):
        y0, y1 = sg * PORT_CHEEK_Y[0], sg * PORT_CHEEK_Y[1]
        cheek = box_w(-FLOOR_R, PORT_CHEEK_X1, y0, y1, Z_FT - 0.2, PORT_CHEEK_TOP) & cz(FLOOR_R - 0.1, 0, 30, 0, 0)
        groove = box_w(PORT_PLATE_X[0] - 0.2, PORT_PLATE_X[1] + 0.2, sg * (PORT_CHEEK_Y[0] - 0.1), sg * (PORT_PLATE_HW + 0.2), Z_FT, 30)
        out.append(cheek - groove)
        out.append(cz(2.75, Z_FT - 0.2, USBC_Z, USBC_XF + USBC_HOLE_BACK, sg * USBC_HOLE_Y))
        out.append(box_w(-27.6, -25.6, sg * 3.6, sg * 5.2, Z_FT - 0.2, USBC_Z - 0.3))                # zip-tie bar posts
    out.append(box_w(-27.6, -25.6, -5.2, 5.2, USBC_Z - 1.6, USBC_Z - 0.3))                           # ... and the bar
    return fuse(out)


def port_bay_cuts():
    return [cz(1.05, 1.4, USBC_Z + 1, USBC_XF + USBC_HOLE_BACK, sg * USBC_HOLE_Y) for sg in (-1, 1)]   # M2.5 pilots


def port_cartridge(kind):
    plate = box_w(PORT_PLATE_X[0], PORT_PLATE_X[1], -PORT_PLATE_HW, PORT_PLATE_HW, PORT_Z0, PORT_PLATE_TOP)
    k = PORT_CLR * math.sqrt(2.0)
    bezel = prism_x(gable(PORT_HW - PORT_CLR, PORT_Z0, PORT_ZS + PORT_CLR - k), -70.0, PORT_PLATE_X[0] + 0.1) & outer_rev()
    body = plate + bezel
    if kind == "usbc":
        zc = USBC_Z + USBC_MID
        return body - box_w(-80, PORT_PLATE_X[1] + 1, -USBC_TUNNEL[0], USBC_TUNNEL[0], zc - USBC_TUNNEL[1], zc + USBC_TUNNEL[1])
    return body - bd.Pos(-55.0, 0, CABLE_Z) * bd.Rot(0, 90, 0) * bd.Cylinder(CABLE_HOLE_R, 60.0)


@model
def port_usbc():
    return finish(port_cartridge("usbc"), "port_usbc", GREY)


@model
def port_cable():
    return finish(port_cartridge("cable"), "port_cable", GREY)

CAM_Z = 36.0                                       # lens height on the chest (top button of the three)
PAD_IN = -4.8                                      # inner face of the camera pad (local z, 0 = outline surface)
BTN_X = (0.0, 10.5, 21.0)                          # lens button, two decoy buttons (down the slope)
BTN_D = 8.4
XIAO_W, XIAO_H = 23.3, 17.7                        # user calipers: overall length (with the USB socket) and width
# Real stack geometry (docs/HARDWARE.md): Seeed STEP + expansion-board drawing in ref/seeed_xiao_s3_sense, and the drawing
# of the OV5640 module MJY50AF-F3M-V1 (8.5 x 8.5 x 5.5 mm, cable 70.5 mm). "Stack frame" = middle of the 23.3 x 17.7 footprint,
# y towards the USB end, x towards the D12 side, heights measured from the back of the XIAO PCB.
LENS_DY = 6.33                                     # lens centre from the stack middle towards the USB end (user: 3.5 mm from the USB end of the PCB)
LENS_DX = 0.0                                      # across the stack: the camera is stuck on by hand, the pocket centres it
T_CAN = 12.6                                       # back of the XIAO PCB to the top of the camera's metal can. VERIFY with calipers.
                                                   # On the thin side on purpose: a thicker stack only bows the strap, a thinner one would rattle
LENS_POCKET_D = 2.4                                     # the can's top rests on the floor of the lens pocket, this far past the pad face
XIAO_D = T_CAN - LENS_POCKET_D                          # pad face to the back of the stack
STACK_OFF = (-LENS_DX, -LENS_DY)                   # stack middle in the camera frame: the holder moves, the lens stays on the centre line
MIC_S = (-7.30, -3.01)                             # mic sound port in the stack frame (D11 side, next to the camera connector)
MIC_TOP = 6.41                                     # top of the mic
MIC_LOCAL = (MIC_S[0] + STACK_OFF[0], MIC_S[1] + STACK_OFF[1])     # ... in the camera frame
MIC_HOLE_D, MIC_BORE_D, MIC_TUBE_R, MIC_GAP = 2.4, 2.6, 2.3, 0.6   # hole in the chest, tube bore, tube outer radius, air gap tube / mic
SD_TOP, FPC_TOP = 8.03, 7.43                       # tops of the SD slot and the camera connector
HS_L, HS_W, HS_H = 10.0, 10.0, 10.0                # heatsink 1 x 1 x 1 cm (user), sits on the rear of the board
HS_SLOT_W = HS_W + 0.4                             # heatsink slot in the cradle back plate (x), full length in y
LENS_SQ = 8.62


def surf_loc(z):
    """frame on the chest outline at height z: local z = outward normal, local x = down the slope"""
    nr, nz = normal_out(z)
    return bd.Location(bd.Plane(origin=(r_out(z), 0, z), x_dir=(nz, 0, -nr), z_dir=(nr, 0, nz)))


def cam_loc():
    return surf_loc(CAM_Z)


CAM_PITCH = math.degrees(math.atan2(normal_out(CAM_Z)[1], normal_out(CAM_Z)[0]))
BTN_Z = tuple(CAM_Z - d * math.cos(math.radians(CAM_PITCH)) for d in BTN_X)


def fin(angle):
    zt = Z_LEDGE
    a, b = FIN_IN, r_in(zt) + 1.5
    zv = zt - FIN_DROP                                  # vertical inner edge (the deck screws need material under them)
    zc = zv - 1.0
    while zc > 8.0 and a + (zv - zc) < r_in(zc) + 1.5:     # run the 45 deg underside down until it meets the wall (the test
        zc -= 0.5                                           # was inverted: it stopped at once and left a 10 mm flat shelf)
    # outer edge follows the wall 1.5 mm inside it (one straight line from top to bottom cut back into the cavity where the
    # wall bulges out, which left a sliver face crossing the wall: non-manifold edges in the mesh)
    n = max(2, int(math.ceil(zt - zc)))
    wall = [bd.Vector(r_in(zt - (zt - zc) * k / n) + 1.5, 0, zt - (zt - zc) * k / n) for k in range(1, n + 1)]
    pts = [bd.Vector(a, 0, zt), bd.Vector(b, 0, zt)] + wall + [bd.Vector(a, 0, zv)]
    return bd.Rot(0, 0, angle) * bd.extrude(bd.Face(bd.Wire.make_polygon(pts, close=True)), amount=2.0, both=True)


def pad_solid():
    h = 1.0 - PAD_IN
    zc = (PAD_IN + 1.0) / 2
    a = bd.Pos(0, 0, zc) * bd.Cylinder(14.0, h)
    b = bd.Pos(BTN_X[2] / 2, 0, zc) * bd.Box(BTN_X[2], 14.0, h)
    c = bd.Pos(BTN_X[2], 0, zc) * bd.Cylinder(7.0, h)
    return (cam_loc() * (a + b + c)) & outer_rev()


@model
def body4_shell():
    outer, inner = outer_rev(), inner_rev()
    body = outer - inner
    adds = [fin(a) for a in FIN_ANG]
    body = body + (fuse(adds) & outer) + pad_solid()
    cuts = [cz(0.9, Z_LEDGE - 5.9, Z_LEDGE + 0.1, *pol(a, FIN_R)) for a in FIN_ANG]
    cuts += snap_cuts_shell()
    lens_cuts = [bd.Pos(0, 0, PAD_IN + (LENS_POCKET_D - 0.3) / 2) * bd.Box(9.4, 9.4, LENS_POCKET_D + 0.3),       # pocket for the camera's can (8.5 square)
                 bd.Pos(0, 0, -1.5) * bd.Cylinder(3.6, 2.0),                                         # round window under the lens button
                 bd.Pos(MIC_LOCAL[0], MIC_LOCAL[1], 0) * bd.Cylinder(MIC_HOLE_D / 2, 14.0)]          # microphone hole (meets the holder's sound tube)
    lens_cuts += [bd.Pos(12.4, 0, PAD_IN + 1.0) * bd.Cylinder(0.9, 2.2),                           # cradle M2 pilot (shallow: glue as well)
                  bd.Pos(CR_PIN_X, 0, PAD_IN + 1.0) * bd.Cylinder(PAD_PIN_HOLE_D / 2, 2.2)]        # hole for the cradle's filament pin
    cuts.append(cam_loc() * fuse(lens_cuts))
    cuts += [surf_loc(z) * (bd.Pos(0, 0, 1.1) * bd.Cylinder(BTN_D / 2 + 0.1, 4.0)) for z in BTN_Z]   # button seats along the surface normal
    cuts.append(prism_x(gable(PORT_HW, -1.0, PORT_ZS), -70.0, PORT_DOOR_X))                         # power port doorway (back, under the tail)
    return finish(body - fuse(cuts), "body4_shell", GREY)


BTN_DARK = "#222831"
LENS_HOLE_D = 6.6                                  # open centre: a printed "window" would not be optically clear


def button_local():
    b = bd.Cylinder(BTN_D / 2, 2.2)                    # z from -1.1: 0.8 in the seat, the rest is a dome
    return bd.Pos(0, 0, 0.3) * bd.fillet(list(b.faces().sort_by(bd.Axis.Z)[-1].edges()), 1.1)


def lens_ring_local():
    """same outline as a button, but a smaller top round: the ring wall is only 0.9 mm and the 1.1 round ran it to a knife edge"""
    b = bd.Cylinder(BTN_D / 2, 2.2)
    b = bd.Pos(0, 0, 0.3) * bd.fillet(list(b.faces().sort_by(bd.Axis.Z)[-1].edges()), 0.5)
    return b - bd.Cylinder(LENS_HOLE_D / 2, 6.0)


def button_solid(i):
    return surf_loc(BTN_Z[i]) * button_local()


@model
def body4_button_lens():
    return finish(surf_loc(BTN_Z[0]) * lens_ring_local(), "body4_button_lens", BTN_DARK)


@model
def body4_button_dark():
    return finish(button_solid(1), "body4_button_dark", BTN_DARK)


# ---- floor plate: thin speaker + LED underglow ring ---------------------------------------------------
BRIDGE_STEP = 0.2                                  # one layer: stepped bridges over recesses that print upside down
SPK_D, SPK_H = 28.0, 4.5                           # thin round speaker: GENERIC, VERIFY (no part chosen yet)


def ring_sector(pts, a0, a1):
    """revolve an (r, z) polygon about Z from angle a0 to a1 (deg)"""
    w = bd.Wire.make_polygon([bd.Vector(r, 0.0, z) for r, z in pts], close=True)
    s = bd.revolve(bd.Face(w), axis=bd.Axis.Z, revolution_arc=a1 - a0)
    return bd.Rot(0, 0, a0) * s


def annulus_sector(r0, r1, z0, z1, a0, a1):
    return ring_sector([(r0, z0), (r1, z0), (r1, z1), (r0, z1)], a0, a1)


def snap_cuts_shell():
    groove = bd.revolve(bd.Face(bd.Wire.make_polygon([bd.Vector(r, 0.0, z) for r, z in GROOVE], close=True)), axis=bd.Axis.Z)
    cb = cz(CB_R, -1.0, CB_TOP, 0, 0)
    return [groove, cb]            # the power port doorway at the back doubles as the pry slot


@model
def body4_floor():
    z0 = Z_FT - FLOOR_T
    p = cz(FLOOR_R, z0, Z_FT, 0, 0) + cz(FLANGE_R, z0, z0 + FLANGE_T, 0, 0)
    p = p + (cz(15.5, Z_FT - 0.3, Z_FT + 2.5, 0, 0) - cz(SPK_D / 2 + 0.3, Z_FT - 1, Z_FT + 3.0, 0, 0))    # speaker seat wall (glue the speaker in)
    gap = math.degrees(SNAP_SLOT / 36.5)
    r_slot = FLOOR_R - SNAP_T
    cuts = [cz(1.1, z0 - 1, Z_FT + 0.1, y, v) for y, v in h2.grille_points(3.6, 9.5)]
    cuts.append(cz(21.9, 1.3, Z_FT + 0.1, 0, 0) - cz(16.2, z0 - 1, Z_FT + 1, 0, 0))                  # LED window (skin under the ring)
    for a in SNAP_ANG:
        a0, a1 = a - SNAP_ARC / 2, a + SNAP_ARC / 2
        cuts.append(annulus_sector(r_slot - SNAP_SLOT, r_slot, z0 - 1, Z_FT + 1, a0, a1 + gap))      # slot behind the arm
        cuts.append(annulus_sector(r_slot - SNAP_SLOT, FLANGE_R + 1, z0 - 1, Z_FT + 1, a1, a1 + gap))  # free end
    p = p + fuse([xl_stadium(c, XL_PAD_HALF, z0 + 0.5, XL_PAD_TOP) for c in xl_holes()])           # standoff pads
    for c in xl_holes():
        cuts.append(xl_stadium(c, XL_SLOT_W / 2, z0 - 1, XL_PAD_TOP + 1))                               # M3 slot
        cuts.append(xl_stadium(c, XL_RECESS_W / 2, z0 - 1, z0 + XL_RECESS_D))                           # nut / screw head recess from below
        # stepped bridge over the recess (it prints upside down): the first layer above it leaves the slot's band open
        # along the whole recess, so it is two strips anchored at both round ends; the next layer closes the band ends
        # across those strips. A flat roof with a slot through it would leave every bridge line hanging at the slot.
        cuts.append(xl_band(c, XL_SLOT_W / 2, xl_axis(c)[2] / 2 + math.sqrt((XL_RECESS_W / 2) ** 2 - (XL_SLOT_W / 2) ** 2), z0 + XL_RECESS_D - 0.01, z0 + XL_RECESS_D + BRIDGE_STEP))
    p = p + port_bay_adds()
    cuts += port_bay_cuts()
    p = p - fuse(cuts)
    bumps = [ring_sector(SNAP_BUMP, a + SNAP_ARC / 2 - SNAP_BUMP_ARC, a + SNAP_ARC / 2 - 0.3) for a in SNAP_ANG]
    return finish(p + fuse(bumps), "body4_floor", WHITE)


@model
def body4_snap_coupon():
    """test print: the bottom 9 mm of the body shell, to try the click fit with the real floor before printing the whole shell"""
    return finish(body4_shell().shape & wbox(-1.0, 9.0), "body4_snap_coupon", GREY)


# ---- camera holder v2: open back (pin headers point backward, beside the heat sink) -------------------------
# The stack goes in from behind (along the lens axis): side walls and end stops locate it, the front rests on the chest
# pad (lens in the pocket). Nothing touches the back of the board except a screwed strap that presses only on the heat
# sink, between the two header rows. The +y end is open in the middle for the USB-C plug.
# Local frame: z = out of the chest, y = along the 23.3 side (USB at +y), x = down the slope.
CR_WALL = 1.2
# locating pin on the up-slope side: a 4 mm piece of 1.75 mm filament glued into a hole through the flange, 1.8 mm sticking
# out into the pad's hole. (It was a printed peg, which stood 1.8 mm proud of the flange face that lies on the bed:
# the whole holder printed on that one peg.) Names carry the CR_ prefix: PEG_L once silently replaced the ear pegs' length.
CR_PIN_X, CR_PIN_D, CR_PIN_HOLE_D, CR_PIN_OUT = -12.4, 1.75, 1.95, 1.8
PAD_PIN_HOLE_D = 2.1                               # the pad's hole for the pin (printed holes come out undersize)
USB_GAP = 6.6                                      # half width of the +y opening (USB-C overmold up to 12 mm)
TOWER_L = 5.5                                      # strap towers reach this far past the stack ends
STRAP_T, STRAP_W = 2.0, 6.0
HDR_X = 7.62                                       # header rows at +-0.3" (XIAO footprint, VERIFY on your board)
HDR_N, HDR_P = 7, 2.54
HDR_PLASTIC, HDR_PIN = 2.5, 6.0                    # standard 2.54 male header: plastic body, pin above it
DUPONT_L = 14.0                                    # female Dupont housing (only to check whether jumpers fit in the body)


def stack_shift(s):
    """stack frame -> camera frame"""
    return bd.Pos(STACK_OFF[0], STACK_OFF[1], 0) * s


def cam_dims():
    xw, xh = XIAO_W / 2 + 0.3, XIAO_H / 2 + 0.3
    zb = PAD_IN - XIAO_D                           # back face of the stack
    zs = zb - HS_H                                 # strap underside = back of the heat sink
    return xw, xh, zb, zs


def strap_screws():
    xw, xh, _, _ = cam_dims()
    # the -y screw sits 1.9 mm into its tower (it used to break out of the strap's end)
    return [(0.0, -(xw + CR_WALL + 1.9))] + [(sx * (USB_GAP + xh + CR_WALL) / 2, xw + TOWER_L / 2 + 0.3) for sx in (-1, 1)]


def mic_tube_local():
    """sound tube (camera frame): from the chest pad down to MIC_GAP above the mic, so the mic hears the room through the hole
    in the chest and not the inside of the body. Cut back where the SD slot and the camera connector stand higher than the mic."""
    _, xh, zb, _ = cam_dims()
    z0 = zb + MIC_TOP + MIC_GAP
    mx, my = MIC_LOCAL
    t = cz(MIC_TUBE_R, z0, PAD_IN, mx, my) + box_w(STACK_OFF[0] - xh - 0.1, mx, my - MIC_TUBE_R, my + MIC_TUBE_R, z0, PAD_IN)
    keep = box_w(-6.27, 5.73, -2.61, 3.49, zb, zb + SD_TOP + 0.4) + box_w(-8.4, 8.5, -11.9, -4.96, zb, zb + FPC_TOP + 0.4)
    return t - stack_shift(keep) - cz(MIC_BORE_D / 2, z0 - 1, PAD_IN + 1, mx, my)


_WALL_LOCAL = []


def wall_keepout_local():
    """the body wall plus 0.4 mm, in the camera frame: the holder is shifted sideways, where the wall curves in towards it"""
    if not _WALL_LOCAL:
        band = (outer_rev() - inner_rev(0.4)) & (cam_loc() * box_w(-30, 30, -40, 40, -30, 5))
        _WALL_LOCAL.append(cam_loc().inverse() * band)
    return _WALL_LOCAL[0]


def cradle_local():
    """camera frame (lens axis at the origin). The flange, its screw and its peg belong to the chest pad; everything that holds
    the stack is built in the stack frame and moved by STACK_OFF."""
    xw, xh, zb, zs = cam_dims()
    z_f0, z_f1 = PAD_IN - 2.0, PAD_IN
    ow = xh + CR_WALL
    y0, y1 = -xw - CR_WALL, xw + TOWER_L
    flange = bd.Pos(0, 0, (z_f0 + z_f1) / 2) * bd.Cylinder(13.5, 2.0)
    walls = box_w(-ow, ow, y0, xw + CR_WALL, zb, z_f0 + 0.1)                      # full depth only along the stack (the chest curves away)
    stops = [box_w(sg * USB_GAP, sg * ow, xw, xw + CR_WALL, zb, z_f0 + 0.1) for sg in (-1, 1)]      # +y end stops beside the plug
    towers = [box_w(-3.5, 3.5, y0 - TOWER_L + 1.2, y0 + CR_WALL, zs, zb + 4.0)]
    towers += [box_w(sg * USB_GAP, sg * ow, xw, y1, zs, zb + 4.0) for sg in (-1, 1)]
    frame = walls + fuse(towers)
    frame = frame - box_w(-xh, xh, -xw, BIG, zb - 30, z_f1 + 1) + fuse(stops)
    frame = frame - fuse([cz(0.85, zs - 1, zs + 8.0, x, y) for x, y in strap_screws()])              # M2 pilots for the strap
    path = stack_shift(box_w(-xh, xh, -xw, xw, zb - 30, z_f1 + 1))                                     # the stack comes in from behind
    body = (flange - path) + stack_shift(frame) + mic_tube_local()
    # fixed in the chest by ONE M2 (down-slope side: its screwdriver path passes under the deck) and a filament pin (up-slope
    # side, into the old pilot hole of the pad: no screwdriver can reach there once the servo is in)
    body = body - cz(1.2, z_f0 - 1, z_f1 + 1, 12.4, 0) - wall_keepout_local()
    return body - cz(CR_PIN_HOLE_D / 2, z_f0 - 1, z_f1 + 1, CR_PIN_X, 0)


def cradle_pin_local():
    """the filament pin (hardware, not printed), as fitted: flush with the flange's back, CR_PIN_OUT into the pad"""
    return cz(CR_PIN_D / 2, PAD_IN - 2.0, PAD_IN + CR_PIN_OUT, CR_PIN_X, 0)


def stack_local():
    """the real XIAO Sense + OV5640 as boxes (camera frame), from the vendor numbers: enough for clearances, light for the checks"""
    _, _, zb, _ = cam_dims()
    b = lambda x0, x1, y0, y1, h0, h1: box_w(x0, x1, y0, y1, zb + h0, zb + h1)
    parts = [b(-8.89, 8.89, -11.09, 9.86, 0.0, 1.25),            # XIAO PCB
             b(-6.4, 6.3, -10.9, 3.3, 1.25, 4.18),               # shield, board-to-board connector, antenna socket
             b(-4.48, 4.46, 4.09, 11.39, 0.26, 4.46),            # USB-C socket
             b(-8.89, 8.89, -11.39, 3.28, 4.18, 5.43),           # expansion PCB
             b(-5.97, 5.43, -2.31, 3.19, 5.38, SD_TOP),          # SD slot
             b(-8.07, 8.13, -11.26, -5.26, 5.42, FPC_TOP),       # camera connector
             b(-8.10, -4.60, -4.33, -1.68, 5.43, MIC_TOP)]       # microphone
    cam = box_w(-LENS_SQ / 2, LENS_SQ / 2, -LENS_SQ / 2, LENS_SQ / 2, zb + SD_TOP, zb + T_CAN) + cz(3.25, zb + T_CAN, zb + T_CAN + 0.9, 0, 0)
    return stack_shift(fuse(parts)) + cam


def heatsink_local():
    _, _, zb, zs = cam_dims()
    return stack_shift(box_w(-HS_W / 2, HS_W / 2, -HS_L / 2, HS_L / 2, zs, zb))


def usb_plug_local():
    _, _, zb, _ = cam_dims()
    return stack_shift(box_w(-4.5, 4.5, XIAO_W / 2, XIAO_W / 2 + 20.0, zb - 0.5, zb + 5.0))


def strap_local():
    xw, xh, zb, zs = cam_dims()
    ow = xh + CR_WALL
    z0, z1 = zs - STRAP_T, zs
    sp = box_w(-STRAP_W / 2, STRAP_W / 2, -(xw + CR_WALL + TOWER_L - 1.2), xw + 1.0, z0, z1)
    sp = sp + box_w(-3.5, 3.5, -(xw + CR_WALL + TOWER_L - 1.2), -xw, z0, z1)
    sp = sp + box_w(-ow, ow, xw, xw + TOWER_L, z0, z1)
    return stack_shift(sp - fuse([cz(1.2, z0 - 1, z1 + 1, x, y) for x, y in strap_screws()]))


def headers_local(length=HDR_PLASTIC + HDR_PIN):
    _, _, zb, _ = cam_dims()
    half = HDR_N * HDR_P / 2
    return stack_shift(fuse([box_w(sx * HDR_X - HDR_P / 2, sx * HDR_X + HDR_P / 2, -half, half, zb - length, zb) for sx in (-1, 1)]))


# ---- bench test stand: everything the interior hangs on inside the shell, at the same places, so the wired interior
# moves into the shell later without rewiring: snap ring (floor clicks in), 3 fin columns (deck screws on), chest pad
# (camera holder: peg + 1 screw). The power port is on the floor. One print, upright, no supports.
STAND_LEG_Y = ((-24.0, -20.5), (14.5, 18.0))          # legs beside the holder (it is 6.3 mm off-centre) and its screw path


def stand_pad_local():
    """chest pad replica in the camera frame: same face (PAD_IN), same lens pocket with a floor (the camera's can rests on it,
    as in the body), lens window, mic hole, peg hole and screw pilot"""
    plate = box_w(-15.5, 15.5, STAND_LEG_Y[0][0], STAND_LEG_Y[1][1], PAD_IN, PAD_IN + 4.0)
    cuts = [bd.Pos(0, 0, PAD_IN + (LENS_POCKET_D - 0.5) / 2) * bd.Box(9.4, 9.4, LENS_POCKET_D + 0.5), cz(3.6, PAD_IN, PAD_IN + 5, 0, 0),
            cz(MIC_HOLE_D / 2, PAD_IN - 1, PAD_IN + 5, *MIC_LOCAL)]
    cuts += [bd.Pos(12.4, 0, PAD_IN + 1.0) * bd.Cylinder(0.9, 2.2), bd.Pos(CR_PIN_X, 0, PAD_IN + 1.0) * bd.Cylinder(PAD_PIN_HOLE_D / 2, 2.2)]
    return plate - fuse(cuts)


@model
def bench_stand():
    ring = body4_shell().shape & wbox(-1.0, 6.0)
    cols = []
    # 45 deg underside where a column reaches in past the ring (it starts above the floor and its pads)
    wedge = [bd.Vector(FIN_IN - 1.0, 0, 5.4), bd.Vector(LIP_R, 0, 5.4), bd.Vector(FIN_IN - 1.0, 0, 5.5 + LIP_R - FIN_IN + 1.0)]
    wedge = bd.extrude(bd.Face(bd.Wire.make_polygon(wedge, close=True)), amount=2.5, both=True)
    for a in FIN_ANG:
        top = bd.Rot(0, 0, a) * (box_w(FIN_IN, FIN_IN + 8.0, -2.0, 2.0, 5.5, Z_LEDGE) - wedge)
        cols.append(top)
    pad = cam_loc() * stand_pad_local()
    legs = [box_w(41.0, 48.5, y0, y1, 0.0, 26.5) for y0, y1 in STAND_LEG_Y]                      # beside the holder and its screw path; down to the bed,
                                                                                                 # out under the pad's lower edge (it started 0.3 mm outside them)
    body = ring + fuse(cols) + pad + fuse(legs)                 # the power port is on the floor now: nothing to mount here
    body = body - fuse([cz(0.9, Z_LEDGE - 5.9, Z_LEDGE + 0.1, *pol(a, FIN_R)) for a in FIN_ANG])
    return finish(body, "bench_stand", "#8c959f")


@model
def body4_cam_strap():
    return finish(cam_loc() * strap_local(), "body4_cam_strap", GREY)


@model
def body4_cradle():
    return finish(cam_loc() * cradle_local(), "body4_cradle", GREY)


# ---- glued outer parts: print with the glue side on the bed ---------------------------------------------
# Each glued part wraps a curved surface, so its glue side is a shallow dish whose rim runs out to a knife edge. Printed
# on that rim, the first layer is thinner than one line (it is dropped) and the part starts in mid-air. So the part is cut
# flat GLUE_LAND above its lowest point along its glue direction: a real first layer, at most a 0.6 mm shadow line at the
# outline when fitted, glue contact unchanged inside. The dish above the land is hidden; tree supports fill it.
GLUE_LAND = 0.6


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def down_rot(d):
    """rotation that turns the world direction d straight down (that side of the part goes on the bed)"""
    d = unit(d)
    x = unit(cross((0, 0, 1) if abs(d[2]) < 0.9 else (1, 0, 0), d))
    return bd.Location(bd.Plane(origin=(0, 0, 0), x_dir=x, z_dir=tuple(-c for c in d))).inverse()


def glue_land(shape, d, t=GLUE_LAND):
    rot = down_rot(d)
    s = rot * shape
    return rot.inverse() * (s & wbox(s.bounding_box().min.Z + t))


def out_normal(x, y, z):
    """outward normal of the body outline at a point (azimuth from x, y)"""
    nr, nz = normal_out(z)
    az = math.atan2(y, x)
    return (nr * math.cos(az), nr * math.sin(az), nz)


def mirror_y(d):
    return (d[0], -d[1], d[2])


def arm_dir():
    acc = [0.0, 0.0, 0.0]
    for i in range(21):
        for k, c in enumerate(out_normal(*arm_point(i / 20))):
            acc[k] -= c
    return unit(acc)


def tail_dir():
    return tuple(-c for c in out_normal(-1.0, 0.0, TAIL_Z))


BOW_TILT = 14.0
BOW_DIR = (-math.cos(math.radians(BOW_TILT)), 0.0, -math.sin(math.radians(BOW_TILT)))   # the bow's back (towards the collar)


# ---- slim pink collar, real bow shape, sausage arms, feet, tail --------------------------------------
COLLAR_R, COLLAR_Z = 28.5, (54.0, 62.0)


def head_clear():
    return bd.Pos(0, 0, Z_H) * ball(R_H + 2.2)


def z_body(r):
    """outline height at radius r on the shoulder (the rim line above r = 26)"""
    if r <= OUT[-1][0]:
        return OUT[-1][1] + (RIM_TOP - OUT[-1][1]) * (OUT[-1][0] - r) / (OUT[-1][0] - OPEN_R)
    top = [q for q in OUT_S if q[1] > 40.0]
    for (r0, z0), (r1, z1) in zip(top, top[1:]):
        if r1 <= r <= r0:
            return z0 + (z1 - z0) * (r0 - r) / (r0 - r1)
    return top[0][1]


def collar_solid(land=0.0):
    """round band as one revolved profile: seated on the shoulder, rounded outside, clear of the head sphere.
    land > 0: the profile's lowest point is cut flat this far up (print land, see GLUE_LAND; booleans on this revolve fail)"""
    r_i, r_o = OPEN_R + 0.5, COLLAR_R
    zc, rad = (COLLAR_Z[1] + 55.4) / 2, (COLLAR_Z[1] - 55.4) / 2
    rc = r_o - rad
    n = 26
    rs = [r_i + (r_o - r_i) * i / n for i in range(n + 1)]
    low, high = [], []
    for r in rs:
        k = math.sqrt(max(rad ** 2 - (r - rc) ** 2, 0.0)) if r > rc else rad
        low.append((r, max(z_body(r) + 0.05, zc - k)))
        high.append((r, min(Z_H - math.sqrt((R_H + 2.2) ** 2 - r ** 2), zc + k)))
    if land:
        z_cut = min(z for _, z in low) + land
        low = [(r, max(z, z_cut)) for r, z in low]
    keep = [i for i in range(n + 1) if high[i][1] - low[i][1] > 0.02]
    pts = [low[i] for i in keep] + [high[i] for i in reversed(keep)]
    w = bd.Wire.make_polygon([bd.Vector(r, 0.0, z) for r, z in pts], close=True)
    return bd.revolve(bd.Face(w), axis=bd.Axis.Z)


@model
def body4_collar():
    return finish(collar_solid(GLUE_LAND), "body4_collar", PINK)


def ellipsoid(ax, ay, az, x=0.0, y=0.0, z=0.0):
    return bd.Pos(x, y, z) * bd.scale(ball(1.0), by=(ax, ay, az))


def bow_lobe(s):
    """puffy ribbon loop: a big soft ellipsoid tapering into a small one at the knot, no edges at all"""
    big = ellipsoid(3.2, 6.8, 6.6, y=s * 9.2)
    neck = ellipsoid(2.4, 5.5, 3.0, y=s * 4.2)
    return big + neck


@model
def body4_bow():
    knot = ellipsoid(3.4, 3.2, 4.2, x=1.0)
    bow = bow_lobe(1) + bow_lobe(-1) + knot
    bow = bd.Pos(COLLAR_R + 2.2, 0, 56.5) * (bd.Rot(0, -BOW_TILT, 0) * bow)
    return finish(glue_land(bow - outer_rev() - collar_solid() - head_clear(), BOW_DIR), "body4_bow", PINK)


def arm_point(t):
    z = 47.0 - 29.0 * t
    az = math.radians(102.0 - 54.0 * t ** 1.15)
    r = r_out(z) + 3.2
    return (r * math.cos(az), r * math.sin(az), z)


@model
def body4_arm():
    n = 40
    arm = fuse([bd.Pos(*arm_point(i / (n - 1))) * ball(8.0 + 1.4 * i / (n - 1)) for i in range(n)]) - outer_rev()
    return finish(glue_land(arm, arm_dir()), "body4_arm", WHITE)


PAW_Z, PAW_R = 7.0, 10.8                           # foot ball centre height (was 10.5): the table cuts a flat sole of Ø16 off it, so the foot
                                                   # prints sole-down without support (dome edge 40 deg; the glue side follows the body's
                                                   # 25-45 deg bottom curve). At 10.5 the sole was Ø5 and every orientation needed support.


@model
def body4_foot():
    x, y = pol(30.0, r_out(PAW_Z) + 3.0)
    return finish((bd.Pos(x, y, PAW_Z) * ball(PAW_R) - outer_rev()) & wbox(0.0), "body4_foot", WHITE)


TAIL_Z = 26.0                                      # 2 mm higher than before: the power plug passes under it


@model
def body4_tail():
    t = (bd.Pos(-(r_out(TAIL_Z) + 4.5), 0, TAIL_Z) * ball(12.0) - outer_rev()) & wbox(0.0)
    relief = prism_x(gable(PORT_HW + 0.4, -1.0, PORT_ZS), -70.0, -30.0) & (bd.Pos(-0.6, 0, 0) * outer_rev())    # 0.6 mm over the port doorway
    return finish(glue_land(t - relief, tail_dir()), "body4_tail", WHITE)


# =================================================================================================
# ASSEMBLY
# =================================================================================================
def vendor(name, plane, label):
    s = bd.Location(plane) * read_xbf(h2.HERE / "vendor" / f"{name}.xbf")
    s.label = label
    return s


def env_parts():
    ax, ay = DECK_PARTS["amp"]["c"]
    zb = Z_LEDGE - PAD
    amp = vendor("adafruit_3006", bd.Plane(origin=(ax - 9.525, ay - 8.89, zb), x_dir=(0, 1, 0), z_dir=(0, 0, -1)), "env_amp_3006")
    ring = vendor("adafruit_1463", bd.Plane(origin=(0, 0, Z_FT + 1.6), x_dir=(1, 0, 0), z_dir=(0, 0, -1)), "env_led_ring_1463")
    spk = finish(cz(SPK_D / 2, Z_FT, Z_FT + SPK_H, 0, 0), "env_speaker_thin_generic", "#8250df")
    xiao, plug, hs = stack_local(), usb_plug_local(), heatsink_local()
    usb = vendor("adafruit_4090", bd.Plane(origin=(USBC_XF + 13.97, -10.16, USBC_Z), x_dir=(0, 1, 0), z_dir=(0, 0, 1)), "env_usbc_4090")
    d = DECK_PARTS["dist"]
    dist = finish(box_w(d["c"][0] - d["size"][0] / 2, d["c"][0] + d["size"][0] / 2, d["c"][1] - d["size"][1] / 2, d["c"][1] + d["size"][1] / 2, zb - d["t"], zb)
                  + box_w(d["c"][0] - d["size"][0] / 2 + 2.5, d["c"][0] + d["size"][0] / 2 - 2.5, d["c"][1] - d["size"][1] / 2 + 2.5, d["c"][1] + d["size"][1] / 2 - 2.5,
                          zb - d["h"], zb - d["t"]), "env_wiring_board", "#bf8700")
    return [amp, ring, spk, xl4015_env(), xl4015_hardware(), usb, dist, finish(cam_loc() * xiao, "env_xiao_stack", "#2da44e"),
            finish(cam_loc() * hs, "env_heatsink", "#d0d7de"), finish(cam_loc() * headers_local(), "env_xiao_headers", "#24292f"),
            finish(cam_loc() * plug, "env_xiao_usb_plug", "#6e7781"), finish(cam_loc() * cradle_pin_local(), "env_cradle_pin", "#e6e6e6"),
            board_vendor4()]


def printed_children():
    ear, inner, cheek = head4_ear_outer().shape, head4_ear_inner().shape, head4_cheek().shape
    arm, foot = body4_arm().shape, body4_foot().shape
    btn = body4_button_dark().shape
    b2 = button_solid(2)
    b2.label, b2.color = "body4_button_dark_2", BTN_DARK
    return [head4_front().shape, head4_cap().shape, head4_plate().shape, head4_adapter().shape,
            ear, mirrored(ear, "head4_ear_outer_R"), inner, mirrored(inner, "head4_ear_inner_R"),
            cheek, mirrored(cheek, "head4_cheek_R"),
            body4_shell().shape, body4_floor().shape, body4_deck().shape, body4_cradle().shape, body4_cam_strap().shape,
            body4_tower().shape, port_usbc().shape,
            body4_button_lens().shape, btn, b2, body4_collar().shape, body4_bow().shape,
            arm, mirrored(arm, "body4_arm_R"), foot, mirrored(foot, "body4_foot_R"), body4_tail().shape]


def face_preview():
    """black glass and two white eyes, only to compare the look with the reference image"""
    glass = PH(TH(cu(35.9, G_H - LIP_T - 3.5, G_H - LIP_T, 0, 0)))
    eyes = []
    for y in (-13.0, 13.0):
        e = bd.extrude(bd.Ellipse(10.0, 5.5), amount=0.2)
        eyes.append(PH(TH(bd.Pos(G_H - LIP_T, y, 3.0) * (bd.Rot(0, 90, 0) * e))))
    return [finish(glass, "preview_glass", "#0d0e10"), finish(eyes[0] + eyes[1], "preview_eyes", "#ffffff")]


# ---- XL4015 buck (user calipers: 61 x 37.1 x 12). Mounting holes from the cover CAD the user supplied
# (ref/Buck Converter cover, Buck_C_Lower_V2.stl): 4 x Ø3.5 on 54.4 x 31.2, centred on the board (least-squares fit of the
# hole walls). Board flat on the floor, long side along y, on 4 brass M3 standoffs (5 mm, user) on printed pads.
# The pads carry 10 mm slots (user request: the spacing could not be measured), pointing at the board centre:
# 5.3 mm of travel inward, 1.3 mm outward (no room outward: the floor edge). From below, a recess for a nut or screw head.
XL_L, XL_W, XL_H = 61.0, 37.1, 12.0
XL_HOLE_X, XL_HOLE_Y = 31.2 / 2, 54.4 / 2         # half spacing across (x) and along (y) the board
XL_PIN = 1.5                                       # solder pins under the PCB (VERIFY: is the 12 mm with or without them?)
XL_CX = -2.0                                       # board centre x: clear of the camera strap, corner inside the Ø75.8 opening
XL_STANDOFF = 5.0                                  # brass hex standoff (user)
XL_PAD_TOP = 4.9                                   # pad top (floor top is 3.5): PCB bottom = 9.9
XL_SLOT_W = 3.4
XL_TRAVEL = {1: (4.0, 2.6), -1: (5.5, 1.1)}         # (inward, outward) from the CAD hole centre, front / back holes: 10.0 overall;
                                                   # limited by the LED ring (inner end) and the floor edge (outer end)
XL_PAD_HALF = XL_SLOT_W / 2 + 1.9                  # pad half width (hex standoff 6.35 across corners sits on it)
XL_RECESS_W, XL_RECESS_D = 6.5, 2.6                # recess from below for an M3 nut (6.35 a/c) or pan head; web above it 2.1 mm
XL_PCB_Z = XL_PAD_TOP + XL_STANDOFF                # PCB underside
XL_Z0 = XL_PCB_Z - XL_PIN                          # lowest point (pins)


def xl_holes():
    """(centre, unit vector away from the board centre) for each mounting hole, world xy"""
    out = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            dx, dy = sx * XL_HOLE_X, sy * XL_HOLE_Y
            n = math.hypot(dx, dy)
            out.append(((XL_CX + dx, dy), (dx / n, dy / n)))
    return out


def xl_axis(hole):
    """slot centre, direction (deg) and travel length of a mounting hole's slot (radial, away from the board centre)"""
    (cx, cy), (ux, uy) = hole
    t_in, t_out = XL_TRAVEL[1 if cx > XL_CX else -1]
    a = (cx - ux * t_in, cy - uy * t_in)
    b = (cx + ux * t_out, cy + uy * t_out)
    return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), math.degrees(math.atan2(uy, ux)), t_in + t_out


def xl_stadium(hole, half_w, z0, z1):
    """slot-shaped prism along the hole's radial direction (away from the board centre), travel from XL_TRAVEL"""
    mid, ang, L = xl_axis(hole)
    body = bd.Box(L, 2 * half_w, z1 - z0) + bd.Pos(-L / 2, 0, 0) * bd.Cylinder(half_w, z1 - z0) + bd.Pos(L / 2, 0, 0) * bd.Cylinder(half_w, z1 - z0)
    return bd.Pos(mid[0], mid[1], (z0 + z1) / 2) * bd.Rot(0, 0, ang) * body


def xl_band(hole, half_w, half_len, z0, z1):
    """straight band along the slot axis, half_len from the slot centre to each end"""
    mid, ang, _ = xl_axis(hole)
    return bd.Pos(mid[0], mid[1], (z0 + z1) / 2) * bd.Rot(0, 0, ang) * bd.Box(2 * half_len, 2 * half_w, z1 - z0)


def xl4015_env():
    pcb = box_w(XL_CX - XL_W / 2, XL_CX + XL_W / 2, -XL_L / 2, XL_L / 2, XL_PCB_Z, XL_PCB_Z + 1.6)
    top = box_w(XL_CX - XL_W / 2 + 1.5, XL_CX + XL_W / 2 - 1.5, -XL_L / 2 + 1.5, XL_L / 2 - 1.5, XL_PCB_Z + 1.6, XL_PCB_Z + XL_H)
    pins = box_w(XL_CX - XL_W / 2 + 4.0, XL_CX + XL_W / 2 - 4.0, -XL_L / 2 + 7.0, XL_L / 2 - 7.0, XL_Z0, XL_PCB_Z)
    return finish(pcb + top + pins, "env_xl4015", "#1f6feb")


def xl4015_hardware():
    """brass standoffs (hex 5.5 a/f as Ø6.35 cylinders) at the CAD hole positions"""
    st = [cz(3.17, XL_PAD_TOP, XL_PCB_Z, *c) for c, _ in xl_holes()]
    return finish(fuse(st), "env_xl4015_standoffs", "#d4a72c")


def grouped(name, kids):
    g = bd.Compound(children=kids, label=name)
    return g


@model
def lumi_v4_grouped():
    """three groups so the outside can be hidden in one click: outer_shell, inner_frame, electronics"""
    kids = {k.label: k for k in printed_children()}
    inner_names = ("head4_plate", "head4_adapter", "body4_deck", "body4_cradle", "body4_cam_strap", "body4_floor", "body4_tower", "port_usbc")
    inner = [kids.pop(n) for n in inner_names]
    env = env_parts() + sg90_real4()
    return bd.Compound(children=[grouped("outer_shell", list(kids.values())), grouped("inner_frame", inner),
                                 grouped("electronics", env)], label="lumi_v4_grouped")


@model
def lumi_v4_printed():
    return bd.Compound(children=printed_children() + sg90_real4(), label="lumi_v4_printed")


@model
def lumi_v4_preview():
    return bd.Compound(children=printed_children() + face_preview(), label="lumi_v4_preview")


@model
def lumi_v4_full():
    return bd.Compound(children=printed_children() + sg90_real4() + env_parts(), label="lumi_v4_full")


# =================================================================================================
# PRINT ORIENTATION (Bambu A1, 256 x 256 mm, no AMS: one plate = one filament)
# =================================================================================================
BED = 256.0
ROT_OPEN_DOWN = bd.Rot(0, 90 + TILT_H, 0) * bd.Pos(0, 0, -Z_H)     # head shells: face / open side on the bed
ROT_BACK_DOWN = bd.Rot(0, -90 + TILT_H, 0) * bd.Pos(0, 0, -Z_H)    # display plate: rear face on the bed
ROT_FLIP = bd.Rot(180, 0, 0)
ROT_EAR = bd.Rot(-90, 0, 0)                                        # ear frame: back face on the bed, pocket up
ROT_NONE = bd.Rot(0, 0, 0)
ROT_PORT = bd.Rot(0, 90, 0)                                         # port cartridges: inner plate face on the bed, tunnel / hole vertical
# glued parts (arms, tail, bow): down_rot(glue direction), the flat land of the glue side on the bed (see GLUE_LAND)


def pr(shape, rot, cx, cy, label, color):
    q = rot * shape
    bb = q.bounding_box()
    q = bd.Pos(cx - (bb.min.X + bb.max.X) / 2, cy - (bb.min.Y + bb.max.Y) / 2, -bb.min.Z) * q
    q.label, q.color = label, color
    return q


def plate(label, kids):
    return bd.Compound(children=kids, label=label)


def jobs():
    """plate name -> [(part name, shape, rotation, x, y, colour)].
    interior_*: everything inside (plus the bench stand), printed first, wired and tested on the stand;
    outer_*: the visible shells, one plate per filament colour (A1 without AMS)."""
    arm, foot = body4_arm().shape, body4_foot().shape
    return {
        "interior_1_grey": [
            ("bench_stand", bench_stand().shape, ROT_NONE, 62, 62, GREY),
            ("servo_deck", body4_deck().shape, ROT_FLIP, 185, 62, GREY),
            ("display_plate", head4_plate().shape, ROT_BACK_DOWN, 60, 190, GREY),
            ("camera_cradle", cradle_local(), ROT_FLIP, 150, 165, GREY),
            ("camera_strap", strap_local(), ROT_NONE, 150, 220, GREY),
            ("servo_adapter", head4_adapter().shape, ROT_FLIP, 212, 175, GREY),
            ("bearing_tower", body4_tower().shape, ROT_FLIP, 212, 226, GREY),
            ("port_usbc", port_usbc().shape, ROT_PORT, 118, 213, GREY),
            ("port_cable", port_cable().shape, ROT_PORT, 118, 240, GREY)],
        "interior_2_white_floor": [
            ("floor", body4_floor().shape, ROT_NONE, 128, 128, WHITE)],
        "outer_1_grey_body": [
            ("body_shell", body4_shell().shape, ROT_NONE, 128, 128, GREY)],
        "outer_2_grey_head": [
            ("head_front", head4_front().shape, ROT_OPEN_DOWN, 65, 128, GREY),
            ("head_cap", head4_cap().shape, ROT_OPEN_DOWN, 185, 128, GREY)],
        "outer_3_white": [
            ("ear_1", ear_outer_local(), ROT_EAR, 30, 60, WHITE),
            ("ear_2", ear_outer_local(), ROT_EAR, 75, 60, WHITE),
            ("arm_L", arm, down_rot(arm_dir()), 40, 170, WHITE),
            ("arm_R", mirrored(arm, "a"), down_rot(mirror_y(arm_dir())), 105, 170, WHITE),
            ("foot_L", foot, ROT_NONE, 165, 60, WHITE),                       # sole on the bed
            ("foot_R", mirrored(foot, "f"), ROT_NONE, 200, 60, WHITE),
            ("tail", body4_tail().shape, down_rot(tail_dir()), 180, 170, WHITE)],
        "outer_4_pink": [
            ("ear_inlay_1", ear_inner_local(), ROT_EAR, 30, 60, PINK),
            ("ear_inlay_2", ear_inner_local(), ROT_EAR, 60, 60, PINK),
            ("cheek_1", cheek_local(), ROT_FLIP, 100, 40, PINK),          # flat face on the bed, the dish that fits the head up
            ("cheek_2", cheek_local(), ROT_FLIP, 100, 75, PINK),
            ("collar", body4_collar().shape, ROT_NONE, 170, 60, PINK),
            ("bow", body4_bow().shape, down_rot(BOW_DIR), 60, 150, PINK)],
        "outer_5_black_buttons": [
            ("button_lens_ring", lens_ring_local(), ROT_NONE, 113, 128, BTN_DARK),     # 6.6 mm apart (were 1.6)
            ("button_1", button_local(), ROT_NONE, 128, 128, BTN_DARK),
            ("button_2", button_local(), ROT_NONE, 143, 128, BTN_DARK)],
    }


PLATE_NAMES = ("interior_1_grey", "interior_2_white_floor", "outer_1_grey_body", "outer_2_grey_head", "outer_3_white",
               "outer_4_pink", "outer_5_black_buttons")


def make_plate(name):
    return plate(name, [pr(sh, rot, x, y, lab, col) for lab, sh, rot, x, y, col in jobs()[name]])


@model
def interior_1_grey():
    return make_plate("interior_1_grey")


@model
def interior_2_white_floor():
    return make_plate("interior_2_white_floor")


@model
def outer_1_grey_body():
    return make_plate("outer_1_grey_body")


@model
def outer_2_grey_head():
    return make_plate("outer_2_grey_head")


@model
def outer_3_white():
    return make_plate("outer_3_white")


@model
def outer_4_pink():
    return make_plate("outer_4_pink")


@model
def outer_5_black_buttons():
    return make_plate("outer_5_black_buttons")


@model
def lumi_v4_bench():
    """the interior on the bench stand, as wired and tested before the shells are printed (no head: the display lies on the desk)"""
    kids = [bench_stand().shape, body4_floor().shape, body4_deck().shape, body4_cradle().shape, body4_cam_strap().shape, head4_adapter().shape,
            body4_tower().shape, port_usbc().shape]
    env = [e for e in env_parts() if not e.label.startswith("ESP32")] + sg90_real4()
    return bd.Compound(children=[grouped("printed_interior", kids), grouped("electronics", env)], label="lumi_v4_bench")


if __name__ == "__main__":
    lumi_v4_printed()
    lumi_v4_preview()
