"""Lumi head v2: a sliced sphere with a flat glass face, built around the REAL Waveshare 2.1B (curved) board.

Frames
  face frame : origin = ball centre, +X (u) = face normal, +Y (y) = right, +Z (v) = up in the face plane.
  world frame: the face frame tilted up by TILT about Y (the pan axis stays world Z). Only the foot is world-aligned.

Printed parts (all fixed with M2 screws, nothing floats):
  head_front   front shell: flat face, lens pocket, camera window, plate bosses, foot with servo holes
  head_rear    rear lid: flat back, grille, LED-ring light window, speaker/ring seat, spigot + 4 seam screws
  head_chassis the "sheet": bolts to the board's 4 M2 standoffs, XIAO sleeve, posts for amp/power board, cable slots
  head_clamp   small M2 clamps that hold the XIAO, amp and power board by their edge
  head_spk_clamp  presses speaker + LED ring onto the rear panel (3 x M2)
Bought parts are in the assembly as envelopes, except the Waveshare board (vendor STEP, cad/vendor/waveshare_2p1B.xbf).
Every number marked VERIFY is a guess, not a measurement.
"""
import math
from pathlib import Path

import build123d as bd
from cadgen import model, read_xbf

HERE = Path(__file__).parent
BIG = 400.0

# ---- ball ---------------------------------------------------------------------------------
R = 60.0                  # outer radius (ball D120)
WALL = 2.4
RI = R - WALL
TILT = 10.0               # face tilted up so the screen and camera look at someone sitting above desk level
G = 30.5                  # face plane (outer) along u
FACE_T = 3.0              # face plate thickness
BACK_U, BACK_T = -52.0, 2.6   # flat back panel (outer plane, thickness)
S = -34.0                 # seam plane between front shell and rear lid
SPIGOT_H = 5.5
ZF, FOOT_T = 56.0, 4.0    # flat foot (world Z) and its thickness

# ---- Waveshare ESP32-S3-Touch-LCD-2.1B (curved) - measured from the vendor STEP ---------------
LENS_D, LENS_T = 71.8, 3.5            # glass: vendor z 1.2 .. 4.7
LENS_POCKET_D = 72.6
LENS_RECESS = 0.4                     # glass front sits this far behind the face plane
V_L = -6.0                            # lens centre sits this far below the face-plane centre
BOARD_U0 = G - LENS_RECESS - 4.7      # u of vendor z = 0
STANDOFF_END_U = BOARD_U0 - 6.1
STANDOFFS_VENDOR = [(29.5, 13.64), (-29.5, 13.64), (18.0, -27.06), (-18.0, -27.06)]   # vendor x, y
USB_C_VENDOR = [(23.5, -22.4), (-23.5, -22.4)]
HDR12_VENDOR = (21.8, 21.8)           # 12-pin SH1.0 header (UART on pins 9/10), mouth faces outward at 45 deg

# ---- chassis sheet ------------------------------------------------------------------------
PLATE_FRONT, PLATE_T = 15.3, 2.4
PLATE_BACK = PLATE_FRONT - PLATE_T    # 12.9
POST_D = 5.4                          # display posts
BOSS_D = 6.0
BOSS_R = 51.0                         # plate screw bosses (front shell), on a circle
M2_CLR, M2_PILOT, M2_CBORE = 2.4, 1.8, 4.2

# ---- XIAO ESP32-S3 Sense + OV5640 stack (VERIFY: caliper) -------------------------------------
XIAO_W, XIAO_H, XIAO_D = 21.0, 17.8, 15.0   # y, v, u (stack depth without the lens barrel)
BARREL_D, BARREL_L = 8.6, 2.0
V_CAM = 39.5
CAM_HOLE_D, CAM_RECESS_D, CAM_RECESS_T = 9.0, 12.0, 1.0
XIAO_FRONT = G - FACE_T               # camera board front touches the inside of the face plate
XIAO_BACK = XIAO_FRONT - XIAO_D

# ---- other bought parts (VERIFY) --------------------------------------------------------------
AMP = (19.2, 17.8, 7.5)               # y, v, u  Adafruit-style MAX98357A breakout
AMP_C = (38.0, -12.0)
PWR = (40.0, 25.0, 17.6)              # perfboard 40 x 25 with caps, y, v, u
PWR_C = (0.0, -10.0)
SPK_D, SPK_T = 40.0, 6.5
RING_OD, RING_ID, RING_PCB, RING_LED = 44.5, 31.75, 1.6, 1.6
PAD = 1.0                             # board stand-off from the plate
XIAO_PLUG_L = 20.0                    # USB-C plug with strain relief (VERIFY)

# ---- servo interface (VERIFY against the real horn) ---------------------------------------
HORN_PCD, HORN_HOLE_D, HORN_CBORE = 13.86, 3.2, 6.4
CABLE_HOLE_D = 8.0

INNER_BACK_U = BACK_U + BACK_T        # inner flat of the back panel


# ---- helpers ------------------------------------------------------------------------------
def bx(u0, u1, y0, y1, v0, v1):
    u0, u1, y0, y1, v0, v1 = min(u0, u1), max(u0, u1), min(y0, y1), max(y0, y1), min(v0, v1), max(v0, v1)
    return bd.Pos((u0 + u1) / 2, (y0 + y1) / 2, (v0 + v1) / 2) * bd.Box(u1 - u0, y1 - y0, v1 - v0)


def cu(r, u0, u1, y, v):
    """cylinder along u (ends in any order)"""
    u0, u1 = min(u0, u1), max(u0, u1)
    return bd.Pos((u0 + u1) / 2, y, v) * bd.Rot(0, 90, 0) * bd.Cylinder(r, u1 - u0)


def cr(r, r0, r1, ang, u):
    """cylinder along the radial direction (cos a, sin a) in the (y, v) plane, from radius r0 to r1, at axial position u"""
    return bd.Pos(u, 0, 0) * bd.Rot(ang - 90, 0, 0) * bd.Pos(0, 0, (r0 + r1) / 2) * bd.Cylinder(r, r1 - r0)


def ball(r):
    """sphere with its poles on the face axis (u). A Z-axis sphere gives wrong booleans in this kernel (checked by volume)."""
    return bd.Rot(0, 90, 0) * bd.Sphere(r)


def W(shape):
    """face frame -> world (tilt up about Y)"""
    return bd.Rot(0, -TILT, 0) * shape


def wbox(z0, z1=BIG):
    return bd.Pos(0, 0, (z0 + z1) / 2) * bd.Box(2 * BIG, 2 * BIG, z1 - z0)


def fuse(shapes):
    out = None
    for s in shapes:
        out = s if out is None else out + s
    return out


def pol(ang, rad, cy=0.0, cv=0.0):
    return cy + rad * math.cos(math.radians(ang)), cv + rad * math.sin(math.radians(ang))


def vend(x, y):
    """vendor (x, y) -> face frame (y, v)"""
    return x, y + V_L


def finish(shape, label, color):
    shape.label = label
    shape.color = color
    return shape


def seam_u():
    return S + SPIGOT_H / 2


SEAM_ANGLES = (45, 135, 225, 315)
SPK_BOSS_ANGLES = (90, 210, 330)
SPK_BOSS_R = 25.5
SPK_BOSS_TOP = INNER_BACK_U + RING_PCB + SPK_T       # bracket rests here (rear face of the speaker)


def grille_points(pitch=4.2, rmax=13.0):
    pts = []
    n = int(rmax / pitch) + 2
    for j in range(-n, n + 1):
        for i in range(-2 * n, 2 * n + 1):
            y = pitch * (i + j / 2.0)
            v = pitch * j * math.sqrt(3) / 2
            if math.hypot(y, v) <= rmax + 1e-6:
                pts.append((y, v))
    return pts


GRILLE_HOLE_D = 2.6
RING_WIN = (16.2, 21.9)     # light-window annulus (radii), recessed from inside, leaves a thin skin
RING_SKIN = 0.9


# ---- shell ----------------------------------------------------------------------------------
def outer_full():
    o = bx(BACK_U, G, -BIG, BIG, -BIG, BIG) & ball(R)
    o = W(o) & wbox(-ZF)
    try:   # soften the three flat edges
        circles = o.edges().filter_by(bd.GeomType.CIRCLE)
        o = o.fillet(2.5, list(circles))
    except Exception:
        pass
    return o


def cavity():
    c = bx(INNER_BACK_U, G - FACE_T, -BIG, BIG, -BIG, BIG) & ball(RI)
    return W(c) & wbox(-ZF + FOOT_T)


def shell_full():
    return outer_full() - cavity()


def plate_boss_points():
    return [pol(a, BOSS_R) for a in SEAM_ANGLES]


def front_features_add():
    adds = []
    for y, v in plate_boss_points():
        adds.append(cu(BOSS_D / 2, PLATE_FRONT, G - FACE_T + 0.5, y, v))
    return W(fuse(adds) & ball(RI + 0.6))


def front_cuts():
    c = [cu(LENS_POCKET_D / 2, G - FACE_T - 1, G + 1, 0, V_L)]                      # glass pocket (through the face plate)
    c.append(cu(CAM_HOLE_D / 2, G - FACE_T - 1, G + 1, 0, V_CAM))                    # camera hole
    c.append(cu(CAM_RECESS_D / 2, G - CAM_RECESS_T, G + 1, 0, V_CAM))                # window recess for a clear disc
    for y, v in plate_boss_points():                                                  # pilots for the chassis screws
        c.append(cu(M2_PILOT / 2, PLATE_FRONT - 0.1, PLATE_FRONT + 7.0, y, v))
    uu = seam_u()
    ro = math.sqrt(R * R - uu * uu)
    ri = math.sqrt(RI * RI - uu * uu)
    for a in SEAM_ANGLES:                                                             # seam screws: clearance + counterbore
        c.append(cr(M2_CLR / 2, 40.0, 62.0, a, uu))
        c.append(cr(4.0 / 2, ri + 1.4, ro + 3.0, a, uu))
    return W(fuse(c))


def foot_cuts_world():
    c = [bd.Pos(0, 0, -ZF + FOOT_T / 2) * bd.Cylinder(3.0, FOOT_T + 4)]              # horn centre
    for a in (45, 135, 225, 315):
        x, y = pol(a, HORN_PCD / 2)
        c.append(bd.Pos(x, y, -ZF + FOOT_T / 2) * bd.Cylinder(HORN_HOLE_D / 2, FOOT_T + 4))
        c.append(bd.Pos(x, y, -ZF + FOOT_T - 1.0) * bd.Cylinder(HORN_CBORE / 2, 2.2))   # head pocket on the inside
    c.append(bd.Pos(-14.0, 0, -ZF + FOOT_T / 2) * bd.Cylinder(CABLE_HOLE_D / 2, FOOT_T + 4))   # supply cable
    for sy in (-3.5, 3.5):                                                           # zip-tie slots (strain relief)
        c.append(bd.Pos(13.0, sy, -ZF + FOOT_T / 2) * bd.Box(4.5, 1.8, FOOT_T + 4))
    return fuse(c)


@model
def head_front():
    f = shell_full() & W(bx(S, BIG, -BIG, BIG, -BIG, BIG))
    f = f + front_features_add()
    f = f - front_cuts() - foot_cuts_world()
    return finish(f, "head_front", "#f2f2ef")


def spigot():
    ring = bx(S, S + SPIGOT_H, -BIG, BIG, -BIG, BIG) & (ball(RI - 0.2) - ball(RI - 2.6))
    return ring


def rear_adds():
    adds = [spigot()]
    uu = seam_u()
    for a in SEAM_ANGLES:                                         # seam bosses (inside the spigot)
        adds.append(cr(2.8, 41.0, 47.5, a, uu))
    for a in SPK_BOSS_ANGLES:                                     # speaker clamp bosses
        y, v = pol(a, SPK_BOSS_R)
        adds.append(cu(2.6, INNER_BACK_U - 0.3, SPK_BOSS_TOP, y, v))
    return W(fuse(adds) & ball(RI - 0.0)) & wbox(-ZF + FOOT_T + 0.2)   # keep the spigot out of the foot hub


def rear_cuts():
    c = []
    for y, v in grille_points():
        c.append(cu(GRILLE_HOLE_D / 2, BACK_U - 1, INNER_BACK_U + 0.1, y, v))
    # light window: annulus recessed from the inside, leaves RING_SKIN of wall
    ann = cu(RING_WIN[1], BACK_U + RING_SKIN, INNER_BACK_U + 0.1, 0, 0) - cu(RING_WIN[0], BACK_U + RING_SKIN - 1, INNER_BACK_U + 1, 0, 0)
    c.append(ann)
    uu = seam_u()
    for a in SEAM_ANGLES:                                         # pilots, entered from outside
        ro = math.sqrt((RI - 0.2) ** 2 - uu * uu)
        c.append(cr(M2_PILOT / 2, 41.5, ro + 0.2, a, uu))
    for a in SPK_BOSS_ANGLES:
        y, v = pol(a, SPK_BOSS_R)
        c.append(cu(M2_PILOT / 2, SPK_BOSS_TOP - 5.0, SPK_BOSS_TOP + 1, y, v))
    return W(fuse(c))


@model
def head_rear():
    l = shell_full() & W(bx(-BIG, S, -BIG, BIG, -BIG, BIG))
    l = l + rear_adds()
    l = l - rear_cuts()
    return finish(l, "head_rear", "#d8d8d4")


# ---- chassis sheet ---------------------------------------------------------------------------
def post_points():
    return [vend(x, y) for x, y in STANDOFFS_VENDOR]


def retainers():
    """(name, post (y, v), lip direction (dy, dv), post end u, bump height)"""
    amp_back = PLATE_BACK - PAD - 1.6
    out = []
    # XIAO: below the stack, lips reach up over its bottom edge
    xb = V_CAM - XIAO_H / 2 - 3.5
    for sy in (-7.0, 7.0):
        out.append((f"xiao_{'l' if sy < 0 else 'r'}", (sy, xb), (0, 1), XIAO_BACK - 1.6, 1.6))
    ay, av = AMP_C
    out.append(("amp_top", (ay - 4.0, av + AMP[1] / 2 + 3.0), (0, -1), amp_back, 0.0))
    out.append(("amp_bot", (ay + 4.0, av - AMP[1] / 2 - 3.0), (0, 1), amp_back, 0.0))
    py, pv = PWR_C
    out.append(("pwr_top", (py - 10.0, pv + PWR[1] / 2 + 3.0), (0, -1), amp_back, 0.0))
    out.append(("pwr_bot", (py + 10.0, pv - PWR[1] / 2 - 3.0), (0, 1), amp_back, 0.0))
    return out


def plate_cuts():
    c = []
    xw, xh = XIAO_W / 2 + 0.3, XIAO_H / 2 + 0.3
    c.append(bx(PLATE_BACK - 1, PLATE_FRONT + 1, -xw, xw, V_CAM - xh, V_CAM + xh))            # XIAO stack passes through
    c.append(bx(PLATE_BACK - 1, PLATE_FRONT + 1, xw - 0.5, 38.0, V_CAM - 6.5, V_CAM + 6.5))   # USB-C plug of the XIAO
    for y, v in post_points():                                                                # display screws
        c.append(cu(M2_CLR / 2, PLATE_BACK - 1, PLATE_FRONT + POST_D, y, v))
        c.append(cu(M2_CBORE / 2, PLATE_BACK - 1, PLATE_BACK + 1.2, y, v))
    for y, v in plate_boss_points():                                                          # plate screws into the shell bosses
        c.append(cu(M2_CLR / 2, PLATE_BACK - 1, PLATE_FRONT + 1, y, v))
        c.append(cu(M2_CBORE / 2, PLATE_BACK - 1, PLATE_BACK + 1.2, y, v))
    # cable slots (tangential 16 x radial 5.5) at the connectors of the display board
    hy, hv = vend(*HDR12_VENDOR)
    ang = math.degrees(math.atan2(HDR12_VENDOR[1], HDR12_VENDOR[0]))
    sy, sv = pol(ang, 43.0, 0.0, V_L)
    c.append(bd.Pos(0, sy, sv) * bd.Rot(ang, 0, 0) * bx(PLATE_BACK - 1, PLATE_FRONT + 1, -2.75, 2.75, -8.0, 8.0))
    # retainer pilots
    for name, (py, pv), d, ue, bump in retainers():
        c.append(cu(M2_PILOT / 2, ue - 1, ue + 3.8, py, pv))
    return fuse(c)


@model
def head_chassis():
    plate = (bx(PLATE_BACK, PLATE_FRONT, -BIG, BIG, -BIG, BIG) & ball(RI - 0.3))
    plate = W(plate) & wbox(-ZF + FOOT_T + 0.6)
    adds = []
    for y, v in post_points():                                                 # display posts end on the standoffs
        adds.append(cu(POST_D / 2, PLATE_FRONT - 0.2, STANDOFF_END_U, y, v))
    xw, xh = XIAO_W / 2 + 0.3, XIAO_H / 2 + 0.3                                # XIAO sleeve (open on +y for the USB-C plug)
    sleeve = bx(PLATE_FRONT - 0.2, XIAO_FRONT - 1.5, -xw - 1.6, xw + 1.6, V_CAM - xh - 1.6, V_CAM + xh + 1.6) \
        - bx(PLATE_FRONT - 1, XIAO_FRONT, -xw, xw + 3.0, V_CAM - xh, V_CAM + xh) \
        - bx(PLATE_FRONT - 1, XIAO_FRONT, xw - 1, xw + 4.0, V_CAM - 6.5, V_CAM + 6.5)
    adds.append(sleeve)
    for name, (py, pv), d, ue, bump in retainers():                           # posts behind the plate
        adds.append(cu(2.3, PLATE_BACK + 0.6, ue, py, pv))
    # pads under the amp and the power board (keep them off the plate by PAD)
    for (cy, cv, w, h) in ((AMP_C[0], AMP_C[1], AMP[0], AMP[1]), (PWR_C[0], PWR_C[1], PWR[0], PWR[1])):
        for sy in (-1, 1):
            for sv in (-1, 1):
                adds.append(cu(2.0, PLATE_BACK - PAD, PLATE_BACK + 0.4, cy + sy * (w / 2 - 3.0), cv + sv * (h / 2 - 3.0)))
    body = plate + W(fuse(adds))
    body = body - W(plate_cuts())
    return finish(body, "head_chassis", "#8f969d")


def clamp_solid(py, pv, d, ue, bump):
    """flat bar behind the post end; hole over the post; lip reaches 3.5 mm over the board edge"""
    dy, dv = d
    t = 1.6
    u0, u1 = ue - t, ue
    if dy == 0:
        y0, y1 = py - 4.0, py + 4.0
        v0, v1 = (pv, pv + 6.0) if dv > 0 else (pv - 6.0, pv)
    else:
        v0, v1 = pv - 4.0, pv + 4.0
        y0, y1 = (py, py + 6.0) if dy > 0 else (py - 6.0, py)
    b = bx(u0, u1, y0, y1, v0, v1)
    if bump > 0:
        if dy == 0:
            bb = bx(u1, u1 + bump, y0 + 1, y1 - 1, (pv + 2.5, pv + 6.0)[0] if dv > 0 else pv - 6.0, (pv + 6.0) if dv > 0 else pv - 2.5)
        b = b + bb
    b = b - cu(M2_CLR / 2, u0 - 1, u1 + 1, py, pv)
    return b


@model
def head_clamp():
    return finish(clamp_solid(0, 0, (0, 1), 0.0, 0.0), "head_clamp", "#3c4047")


@model
def head_spk_clamp():
    """ring that presses the speaker flange (and through it the LED ring) onto the back panel, 3 ears with M2"""
    ue = SPK_BOSS_TOP + 1.6
    ring = cu(22.0, SPK_BOSS_TOP, ue, 0, 0) - cu(9.0, SPK_BOSS_TOP - 1, ue + 1, 0, 0)
    bars, holes = [], []
    for a in SPK_BOSS_ANGLES:
        bars.append(bd.Rot(a - 90, 0, 0) * bx(SPK_BOSS_TOP, ue, -3.0, 3.0, 12.0, SPK_BOSS_R + 3.0))
        y, v = pol(a, SPK_BOSS_R)
        holes.append(cu(M2_CLR / 2, SPK_BOSS_TOP - 1, ue + 1, y, v))
    return finish(W(ring + fuse(bars) - fuse(holes)), "head_spk_clamp", "#3c4047")


# ---- bought parts (envelopes) and the real board ----------------------------------------------
def board_loc():
    plane = bd.Plane(origin=(BOARD_U0, 0, V_L), x_dir=(0, 1, 0), z_dir=(1, 0, 0))
    return bd.Rot(0, -TILT, 0) * bd.Location(plane)


def board_vendor():
    return board_loc() * read_xbf(HERE / "vendor" / "waveshare_2p1B.xbf")


def xiao_stack_face():
    body = bx(XIAO_BACK, XIAO_FRONT, -XIAO_W / 2, XIAO_W / 2, V_CAM - XIAO_H / 2, V_CAM + XIAO_H / 2)
    barrel = cu(BARREL_D / 2, XIAO_FRONT, XIAO_FRONT + BARREL_L, 0, V_CAM)
    return body + barrel


def board_env(front_u, cy, cv, w, hgt, depth, inset=3.5, pcb=1.6):
    """PCB slab to the edge + component block inset from the edge (clamps lie over the free margin)"""
    slab = bx(front_u - pcb, front_u, cy - w / 2, cy + w / 2, cv - hgt / 2, cv + hgt / 2)
    block = bx(front_u - depth, front_u - pcb, cy - w / 2 + inset, cy + w / 2 - inset, cv - hgt / 2 + inset, cv + hgt / 2 - inset)
    return slab + block


def env_list():
    amp_front = PLATE_BACK - PAD
    ay, av = AMP_C
    py, pv = PWR_C
    ang = math.degrees(math.atan2(HDR12_VENDOR[1], HDR12_VENDOR[0]))
    hy, hv = pol(ang, 37.65, 0.0, V_L)
    plug12 = bd.Pos(0, hy, hv) * bd.Rot(ang, 0, 0) * bx(BOARD_U0 - 5.2, BOARD_U0 - 1.9, -6.8, 6.8, -4.35, 4.35)
    d = [
        ("env_xiao_stack", W(xiao_stack_face()), "#2da44e"),
        ("env_xiao_usb_plug", W(bx(XIAO_BACK - 0.5, XIAO_BACK + 5.0, XIAO_W / 2, XIAO_W / 2 + XIAO_PLUG_L, V_CAM - 4.5, V_CAM + 4.5)), "#6e7781"),
        ("env_amp", W(board_env(amp_front, ay, av, AMP[0], AMP[1], AMP[2])), "#bf8700"),
        ("env_power_board", W(board_env(amp_front, py, pv, PWR[0], PWR[1], PWR[2])), "#9a6700"),
        ("env_led_ring", W(cu(RING_OD / 2, INNER_BACK_U, INNER_BACK_U + RING_PCB, 0, 0) - W_inv_cyl()), "#d1242f"),
        ("env_speaker", W(cu(SPK_D / 2, INNER_BACK_U + RING_PCB, SPK_BOSS_TOP, 0, 0)), "#8250df"),
        ("env_plug_12pin", W(plug12), "#6e7781"),
    ]
    return [finish(s, n, c) for n, s, c in d]


def W_inv_cyl():
    return cu(RING_ID / 2, INNER_BACK_U - 1, INNER_BACK_U + RING_PCB + 1, 0, 0)


def clamps_world():
    out = []
    for name, (py, pv), d, ue, bump in retainers():
        out.append(finish(W(clamp_solid(py, pv, d, ue, bump)), f"clamp_{name}", "#3c4047"))
    return out


@model
def head_v2():
    parts = [head_front().shape, head_rear().shape, head_chassis().shape, head_spk_clamp().shape]
    return bd.Compound(children=[*parts, *clamps_world(), *env_list(), board_vendor()], label="head_v2")


if __name__ == "__main__":
    head_v2()
