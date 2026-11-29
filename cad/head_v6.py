"""Lumi v6: the same seated bunny, rebuilt for printing and for strength (owner, 2026-11-15: v5 parts were weak, came
away with their supports, and the board pads on the deck were in the wrong place).

What was wrong in v4 / v5 (root causes, not symptoms):
  * one-piece body filled through a 76 mm hole: it forced a bayonet deck, snap arms, a bore-and-flange camera dock and a
    contorted assembly path, all made of 1.0 to 1.5 mm tongues, Ø2.2 snap necks and Ø1.4 pins;
  * decorative parts mated on the curved body, so none of them had a flat face to print on (arm: 10 mm2 first layer);
  * supports were needed in many places, and removing them broke the small features next to them.

v6 architecture: CORE + SKIN.
  * base tray (the bottom 12 mm of the body, with the floor): everything inside stands on it and is screwed to it from
    below. USB-C breakout on two posts, port notch in its rim.
  * servo frame (deck + 4 legs), bearing tower, head adapter, camera pod (+ strap): the core. It is complete and testable
    on the bench without any shell (the v4 / v5 bench stand is gone).
  * body shell: a bell that drops straight down over the finished core, 4 screws from below. The camera looks through a
    window, nothing is mounted on the shell except arms, tail and buttons.
  * head: front shell screwed onto a tenon of the adapter, display plate screwed to bosses of the front shell, rear cap
    held by 2 screws under the cheeks. Rear of the head: a flat speaker grille on a 45 degree cone, so the cap prints
    flat side down.

Design rules (checked by cad/dfm_check_v6.py on the exported STLs; every part prints with supports OFF):
  R1 flat first layer (>= 60 mm2, >= 150 mm2 for anything taller than 15 mm)
  R2 no layer starts in mid-air           R3 overhang <= 45 deg, bridges <= 10 mm and anchored at both ends
  R4 no wall or rib under 1.2 mm (3 lines) R5 no free-standing pin under Ø3
Joints: M2 self-tapping into printed pilots (Ø1.7, >= 2.2 mm of wall around, >= 5 mm engaged) for the structure and for
the boards that have M2 holes, plus the SG90's own screws. No snap arms, no crush ribs, no pegs under Ø4.
Screw heads that sit in a counterbore printed against the bed are closed by a one-layer membrane (0.2 mm): the bridge
over the counterbore prints clean, the screw pierces the membrane at first assembly.

Frames as v4: Z up, +X forward, pan axis Z, body rim z = 0.
"""
import math

import build123d as bd
from cadgen import model

import head_v2 as h2
import head_v4 as v4
import head_v5 as v5          # importing it sets the measured camera numbers in v4 (camera 6.0 mm high, stack 14.0 mm)

GREY, WHITE, PINK, BTN_DARK = v4.GREY, v4.WHITE, v4.PINK, v4.BTN_DARK
BIG = v4.BIG
bx, cu, cz, box_w, fuse, pol, TH, PH, wbox, finish = v4.bx, v4.cu, v4.cz, v4.box_w, v4.fuse, v4.pol, v4.TH, v4.PH, v4.wbox, v4.finish
unit, ring_sector, annulus_sector = v4.unit, v4.ring_sector, v4.annulus_sector
rev_profile, prism_z, cross = v5.rev_profile, v5.prism_z, v5.cross

# ---- fasteners -------------------------------------------------------------------------------------------------
SCR_PILOT, SCR_CLR, SCR_HEAD_D, SCR_HEAD_H = 1.7, 2.4, 4.6, 2.0      # M2 everywhere: self-tapping pilot, clearance hole, counterbore for a pan / socket head (was M3: 2.6, 3.4, 6.6, 3.0)
M2_PILOT, M2_CLR = 1.7, 2.4
MEMBRANE = 0.2                                                   # one layer over a counterbore that prints against the bed

# ---- camera stack position (camera frame: z = outward normal of the chest at the lens, origin on the outer surface) ------
# v5 put the top of the module flush on a pad at -8.4 with the lens can in a 6 mm pocket of the shell. The v6 shell drops over
# the core, so nothing of the stack may reach into the wall: the lens barrel ends 0.6 mm behind the inner face of the 2.4 mm wall.
MODULE_TOP = -9.0                     # top of the SD slot (the plane the stack rests on), camera frame z
v4.PAD_IN = MODULE_TOP                # v4.cam_dims(), stack_local(), heatsink_local() ... follow this


def loc(origin, x_dir, z_dir):
    return bd.Location(bd.Plane(origin=tuple(origin), x_dir=tuple(x_dir), z_dir=tuple(z_dir)))


def cyl(r, z0, z1, x=0.0, y=0.0):
    return cz(r, z0, z1, x, y)


def rbox(x0, x1, y0, y1, z0, z1, r):
    """box with its four vertical edges rounded (radius r)"""
    b = bd.Box(abs(x1 - x0), abs(y1 - y0), abs(z1 - z0))
    b = bd.fillet(b.edges().filter_by(bd.Axis.Z), r)
    return bd.Pos((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2) * b


# =================================================================================================
# BODY: outline of v4, split at SEAM_Z into the base tray and the shell
# =================================================================================================
SEAM_Z = 12.0
TRAY_FLOOR = 3.0
INNER_PTS = [q for q in v4.offset_pts(v4.OUT_S, v4.BODY_WALL)]


def r_in6(z):
    """true inner radius of the 2.4 mm wall at height z (v4.r_in has the old floor lip below z = 7)"""
    pts = INNER_PTS
    if z <= pts[0][1]:
        return pts[0][0]
    for (r0, z0), (r1, z1) in zip(pts, pts[1:]):
        if z0 <= z <= z1 and z1 > z0:
            return r0 + (r1 - r0) * (z - z0) / (z1 - z0)
    return pts[-1][0]


def body_dir(az, z):
    """outward normal of the body outline at azimuth az (deg), height z"""
    nr, nz = v4.normal_out(z)
    a = math.radians(az)
    return (nr * math.cos(a), nr * math.sin(a), nz)


def body_pt(az, z, off=0.0):
    """point on the body outline, moved `off` along the outward normal"""
    n = body_dir(az, z)
    a = math.radians(az)
    r = v4.r_out(z)
    return (r * math.cos(a) + off * n[0], r * math.sin(a) + off * n[1], z + off * n[2])


def surf_frame(az, z, depth=0.0, spin=0.0):
    """frame on the body: local z = outward normal, local x = along the surface, turned `spin` deg from 'around the body
    towards the front' (decreasing azimuth on the +y side); origin `depth` below the surface"""
    n = body_dir(az, z)
    a = math.radians(az)
    e_az = (math.sin(a), -math.cos(a), 0.0)                       # around the body, towards the front for az in 0..180
    e_up = cross(n, e_az)
    e_up = unit(e_up) if e_up[2] > 0 else unit(tuple(-c for c in e_up))
    s, c = math.sin(math.radians(spin)), math.cos(math.radians(spin))
    x = unit(tuple(c * e_az[i] - s * e_up[i] for i in range(3)))   # spin > 0 turns the x axis downwards
    return loc(body_pt(az, z, -depth), x, n)


def wall_belt(z0, z1, t, a0, a1, lead=None):
    """extra wall thickness t on the inside of the shell between z0 and z1 over the azimuth sector a0..a1, with a 45 deg
    lead-in below (it prints upright without support) and a taper above"""
    lead = t if lead is None else lead
    n = max(4, int((z1 - z0) / 2.0))
    zs = [z0 + (z1 - z0) * i / n for i in range(n + 1)]
    inner = [(r_in6(z0 - lead) + 0.01, z0 - lead)] + [(r_in6(z) - t, z) for z in zs] + [(r_in6(z1 + 0.6 * t) + 0.01, z1 + 0.6 * t)]
    outer = [(r_in6(z) + 0.6, z) for z in [z1 + 0.6 * t] + zs[::-1] + [z0 - lead]]
    return ring_sector(inner + outer, a0, a1)


# ---- shell-to-tray screws ----------------------------------------------------------------------------------------
SHELL_SCREW_ANG = (90.0, -90.0, 145.0, -145.0)        # clear of the camera (front), the USB port (back) and the frame legs
SHELL_SCREW_R = 36.0                                  # the counterbore must stay inside the tray's bottom face (r 40.5)
LUG_R, COL_R = 4.0, 5.8                               # boss radius in the shell (pilot), column radius in the tray (2.5 mm around the counterbore)
SHELL_HEAD_Z = 6.0                                    # head seat: an M2 x 12 then has 6 mm in the shell
SHELL_PILOT_TOP, SHELL_LUG_TOP = 21.0, 22.5

# ---- frame legs / tower lugs --------------------------------------------------------------------------------------
LEG_ANG = (72.0, -72.0, 125.0, -125.0)
LEG_R, LEG_D = 26.0, 9.0
PAD_TOP = 6.0                                         # leg pads on the tray floor: 3 mm of floor under each screw head
Z_DECK0, Z_DECK1 = v4.Z_LEDGE, v4.Z_BRK_TOP           # 34.98 .. 37.98: the servo tabs rest on the deck's top
DECK_R, DECK_FRONT_X = 30.8, 14.0
Z_TWR_TOP = v5.Z_AD0                                  # 52.0: the adapter rests on the tower's rim
TOWER_RI, TOWER_RO = v4.TOWER_RI, v4.TOWER_RO         # 18.3, 21.0
TWR_LUG_T = 4.0

# ---- USB-C breakout (Adafruit 4090) on the tray ----------------------------------------------------------------------
USB_XF = -40.8                                        # front edge of its PCB (the receptacle's mouth)
USB_Z = 6.0                                           # PCB underside
USB_HOLE_Y, USB_HOLE_BACK, USB_MID = v4.USBC_HOLE_Y, v4.USBC_HOLE_BACK, v4.USBC_MID
PORT_HW, PORT_Z0 = 6.8, 4.7                           # port notch in the tray rim: 13.6 wide, from z 4.7 up to the seam

# ---- camera pod foot ----------------------------------------------------------------------------------------------------
POD_FOOT_Z = (PAD_TOP, PAD_TOP + 3.5)
POD_SCREWS = ((20.5, -26.5), (20.5, 15.9))            # world x, y of the two foot screws (outside the pod's own outline)

# ---- feet -----------------------------------------------------------------------------------------------------------------------
FOOT_AZ, FOOT_SCREW_Z = 30.0, 6.2


def tray_cavity():
    zs = [TRAY_FLOOR + i for i in range(0, 12)]
    pts = [(0.0, TRAY_FLOOR)] + [(r_in6(z), z) for z in zs] + [(0.0, zs[-1])]
    return rev_profile(pts)


def tray_upstand():
    """locating ring that reaches 2.5 mm up into the shell, on a 45 deg corbel; interrupted at the screws and the port"""
    r1 = r_in6(SEAM_Z) - 0.2
    r0 = r1 - 1.9
    ring = rev_profile([(r0, 14.5), (r1 - 0.5, 14.5), (r1, 14.0), (r1, SEAM_Z), (r1 + 0.7, SEAM_Z), (r1 + 0.7, SEAM_Z - 3.5), (r0, SEAM_Z - 1.0)])
    gaps = [bd.Rot(0, 0, a) * box_w(SHELL_SCREW_R - 8.0, 60.0, -6.5, 6.5, SEAM_Z - 0.01, 20.0) for a in SHELL_SCREW_ANG]
    gaps.append(box_w(-60.0, -30.0, -PORT_HW - 2.0, PORT_HW + 2.0, SEAM_Z - 0.01, 20.0))
    return ring - fuse(gaps)


def screw_column(a, z0, z1, r=LUG_R):
    """boss at a shell screw with a web out to the wall (tray: z0..z1 below the seam, shell: above it)"""
    b = cyl(r, z0, z1, SHELL_SCREW_R, 0.0) + box_w(SHELL_SCREW_R, 60.0, -2.5, 2.5, z0, z1)
    return bd.Rot(0, 0, a) * b


def usb_posts():
    out = [cyl(2.6, TRAY_FLOOR - 0.1, USB_Z, USB_XF + USB_HOLE_BACK, sg * USB_HOLE_Y) for sg in (-1, 1)]
    out.append(box_w(USB_XF + 11.6, USB_XF + 13.4, -8.0, 8.0, TRAY_FLOOR - 0.1, USB_Z))          # rest under the PCB's rear edge
    return fuse(out)


TIE_ANCHORS = ((-10.0, 30.0, 0.0), (-10.0, -30.0, 0.0), (-24.0, 0.0, 90.0), (4.0, 0.0, 90.0))   # x, y, turn: cable-tie saddles on the floor


def tie_anchor(x, y, turn):
    """a saddle on the floor for a 2.5 mm cable tie: boards and connectors without mounting holes are tied down here"""
    s = box_w(-6.0, 6.0, -2.0, 2.0, TRAY_FLOOR - 0.1, TRAY_FLOOR + 4.2) - box_w(-3.2, 3.2, -3.0, 3.0, TRAY_FLOOR - 0.2, TRAY_FLOOR + 1.8)
    return bd.Pos(x, y, 0) * bd.Rot(0, 0, turn) * s


def foot_axis(s):
    """(point on the outline, outward normal) of the screw that holds foot s (+1 left, -1 right)"""
    return body_pt(s * FOOT_AZ, FOOT_SCREW_Z), body_dir(s * FOOT_AZ, FOOT_SCREW_Z)


@model
def body6_tray():
    """base tray: floor + the bottom 12 mm of the body. Prints as it stands, no supports."""
    outer = v4.outer_rev() & box_w(-80, 80, -80, 80, -1.0, SEAM_Z)
    p = outer - tray_cavity()
    adds = [tray_upstand()]
    adds += [screw_column(a, TRAY_FLOOR - 0.1, SEAM_Z, COL_R) for a in SHELL_SCREW_ANG]
    adds += [cyl(5.5, TRAY_FLOOR - 0.1, PAD_TOP, *pol(a, LEG_R)) for a in LEG_ANG]                # leg pads
    adds += [cyl(4.5, TRAY_FLOOR - 0.1, PAD_TOP, x, y) + cyl(SPIGOT_D / 2, PAD_TOP - 0.1, PAD_TOP + SPIGOT_H, x, y) for x, y in POD_SCREWS]   # camera pod pads with locating spigots
    adds += [usb_posts()] + [tie_anchor(*t) for t in TIE_ANCHORS]
    p = p + (fuse(adds) & (v4.outer_rev() & box_w(-80, 80, -80, 80, 0.0, 14.6)))
    cuts = []
    for a in SHELL_SCREW_ANG:
        x, y = pol(a, SHELL_SCREW_R)
        cuts += [cyl(SCR_HEAD_D / 2, -1.0, SHELL_HEAD_Z, x, y), cyl(SCR_CLR / 2, SHELL_HEAD_Z + MEMBRANE, SEAM_Z + 1, x, y)]
    for a in LEG_ANG:
        x, y = pol(a, LEG_R)
        cuts += [cyl(SCR_HEAD_D / 2, -1.0, TRAY_FLOOR, x, y), cyl(SCR_CLR / 2, TRAY_FLOOR + MEMBRANE, PAD_TOP + 1, x, y)]
    cuts += [cyl(SCR_PILOT / 2, 1.0, PAD_TOP + 3, x, y) for x, y in POD_SCREWS]
    cuts += [cyl(M2_PILOT / 2, 1.2, USB_Z + 1, USB_XF + USB_HOLE_BACK, sg * USB_HOLE_Y) for sg in (-1, 1)]
    cuts.append(box_w(-70.0, USB_XF - 0.1, -PORT_HW, PORT_HW, PORT_Z0, 20.0))                     # port notch, open to the seam
    for s in (1, -1):
        p0, n = foot_axis(s)
        cuts.append(loc(p0, cross((0, 0, 1), n), n) * bd.Pos(0, 0, -5.0) * bd.Cylinder(SCR_CLR / 2, 14.0))
    return finish(p - fuse(cuts), "body6_tray", GREY)


# =================================================================================================
# SERVO FRAME (deck + legs, prints deck down) and BEARING TOWER (prints lug side down)
# =================================================================================================
SERVO_XC = v4.XS * (v4.SV["L"] / 2 - v4.SV["shaft_off"])          # -5.15: middle of the servo body
CABLE_OPEN6 = (5.2, 11.0, -12.6, -6.7)                            # opening beside the servo for the wires from the head and the servo
CABLE_SLIT6 = (-10.9, -7.9)                                       # 3 mm slit from the opening to the front edge: soldered cables slide in


def frame_legs():
    out = []
    for a in LEG_ANG:
        x, y = pol(a, LEG_R)
        leg = cyl(LEG_D / 2, PAD_TOP, Z_DECK0 + 0.1, x, y)
        flare = bd.Pos(x, y, Z_DECK0 - 1.25) * bd.Cone(LEG_D / 2, LEG_D / 2 + 2.5, 2.5)          # wider where it meets the deck
        out += [leg, flare]
    return fuse(out) & (cyl(DECK_R, 0.0, 60.0) & box_w(-BIG, DECK_FRONT_X, -BIG, BIG, 0.0, 60.0))


@model
def body6_frame():
    """deck with four legs. The SG90 hangs in the cutout on its two tabs (its own screws into 3 mm bosses); the legs stand on
    the tray's pads (M2 from below) and take the tower's screws from above."""
    deck = cyl(DECK_R, Z_DECK0, Z_DECK1) & box_w(-BIG, DECK_FRONT_X, -BIG, BIG, Z_DECK0 - 1, Z_DECK1 + 1)
    p = deck + frame_legs() + v5.servo_bosses()
    SV = v4.SV
    cuts = [box_w(SERVO_XC - (SV["L"] + 1.0) / 2, SERVO_XC + (SV["L"] + 1.0) / 2, -(SV["Wd"] + 1.0) / 2, (SV["Wd"] + 1.0) / 2, Z_DECK0 - 5, Z_DECK1 + 1)]
    x0, x1, y0, y1 = CABLE_OPEN6
    cuts.append(rbox(x0, x1, y0, y1 + 2.0, Z_DECK0 - 1, Z_DECK1 + 1, 1.5))
    cuts.append(box_w(x1 - 1.0, DECK_FRONT_X + 1, CABLE_SLIT6[0], CABLE_SLIT6[1], Z_DECK0 - 1, Z_DECK1 + 1))
    cuts += [cyl(v5.SERVO_PILOT_R, Z_DECK0 - v5.SERVO_BOSS_H - 1, Z_DECK1 + 1, x, 0.0) for x in v5.servo_screw_x()]
    for a in LEG_ANG:
        x, y = pol(a, LEG_R)
        cuts += [cyl(SCR_PILOT / 2, PAD_TOP - 1, PAD_TOP + 9.0, x, y), cyl(SCR_PILOT / 2, Z_DECK1 - 11.0, Z_DECK1 + 1, x, y)]
    return finish(p - fuse(cuts), "body6_frame", GREY)


TAB_WIN_HW, TAB_WIN_Z = 6.9, v4.Z_TAB4 + 3.4                      # window over the rear servo tab and its screw head


@model
def body6_tower():
    """bearing tube around the servo: the head's adapter rests on its rim, so the SG90's shaft only turns the head. Four lugs,
    M2 from above through the deck into the frame's legs."""
    t = cyl(TOWER_RO, Z_DECK1, Z_TWR_TOP) - cyl(TOWER_RI, Z_DECK1 - 1, Z_TWR_TOP + 1)
    lugs = []
    for a in LEG_ANG:
        x, y = pol(a, LEG_R)
        web = bd.Rot(0, 0, a) * box_w(TOWER_RI + 1.0, LEG_R, -LEG_D / 2, LEG_D / 2, Z_DECK1, Z_DECK1 + TWR_LUG_T)
        lugs += [cyl(LEG_D / 2, Z_DECK1, Z_DECK1 + TWR_LUG_T, x, y), web]
    t = t + fuse(lugs) - cyl(TOWER_RI, Z_DECK1 - 1, Z_TWR_TOP + 1)
    # window for the rear tab (it reaches past the tube): straight sides, 45 deg roof (the tower prints lug side down)
    hw, zt = TAB_WIN_HW, TAB_WIN_Z
    w = bd.Wire.make_polygon([bd.Vector(-10.0, y, z) for y, z in [(-hw, Z_DECK1 - 1), (hw, Z_DECK1 - 1), (hw, zt), (0.0, zt + hw), (-hw, zt)]], close=True)
    t = t - bd.extrude(bd.Face(w), amount=20.0, dir=(-1, 0, 0))
    cuts = [cyl(SCR_CLR / 2, Z_DECK1 - 1, Z_DECK1 + TWR_LUG_T + 1, *pol(a, LEG_R)) for a in LEG_ANG]
    return finish(t - fuse(cuts), "body6_tower", GREY)


# =================================================================================================
# HEAD ADAPTER: horn pocket below, flange under the shell's neck, tenon + 3 screws for the head
# =================================================================================================
NECK_BORE_R = 23.5                                   # opening of the shell's neck
AD_R = 21.0
TENON_X, TENON_HW, TENON_CH, TENON_TOP = (-7.0, 10.0), 7.0, 4.0, 66.0     # x range, half width, rear corner chamfers, top (2 mm above the foot)
HEAD_SCREWS = ((-15.5, 0.0), (7.5, -14.0), (12.0, 10.5))                  # M2 through the head's foot into the adapter
HEAD_CABLE = (-11.0, 4.0, 9.2, 13.2)                                      # x0, x1, y0, y1: slot for the display + speaker wires
Z_FOOT0, Z_FOOT1 = v4.Z_FOOT_W, v4.Z_FOOT_W + v4.FOOT_T                   # 60 .. 64


def neck_cone_r(z):
    """inner radius of the shell's neck cone (the straight top run of the inner profile)"""
    (r0, z0), (r1, z1) = INNER_PTS[-12], INNER_PTS[-1]
    return r1 + (r0 - r1) * (z1 - z) / (z1 - z0)


def tenon(grow=0.0, z0=Z_FOOT0 - 0.1, z1=TENON_TOP):
    (x0, x1), hw, ch = TENON_X, TENON_HW, TENON_CH
    g = grow
    pts = [(x1 + g, -hw - g), (x1 + g, hw + g), (x0 + ch, hw + g), (x0 - g, hw - ch + g * 0.41), (x0 - g, -hw + ch - g * 0.41), (x0 + ch, -hw - g)]
    return prism_z(pts, z0, z1)


def cable_slot(z0, z1, grow=0.0):
    x0, x1, y0, y1 = HEAD_CABLE
    return rbox(x0 - grow, x1 + grow, y0 - grow, y1 + grow, z0, z1, 1.5)


def horn_pocket6():
    """the horn's OUTER outline (vendor model) + 0.2 mm, as a pocket in the adapter's underside. v5 offset the whole section, so
    every screw hole of the horn became a Ø0.9 pillar in the pocket."""
    horn = [s for s in v5.sg90_real5() if s.label.endswith("horn")][0]
    slab = horn & box_w(-30, 30, -30, 30, 52.9, 53.1)
    face = slab.faces().sort_by(bd.Axis.Z)[0]
    z0, z1 = v5.Z_AD0 - 0.1, v4.Z_SEAT4 + v4.HORN_PLAY
    try:
        f2 = bd.offset(bd.Face(face.outer_wire()), amount=0.2)
        f2 = f2 if isinstance(f2, bd.Face) else f2.faces()[0]
        pocket = bd.Pos(0, 0, z0 - f2.center().Z) * bd.extrude(f2, amount=z1 - z0, dir=(0, 0, 1))
        if pocket.volume > 50 and len(pocket.faces()) < 40:
            return pocket
    except Exception as ex:
        print("horn pocket offset failed, using a slot:", ex)
    return v5.slot_z((0, -16.2), (0, 16.2), 3.65, z0, z1)


@model
def head6_adapter():
    """rests on the tower; the horn turns it through a pocket of the horn's own shape. Its flange sits 1 mm under the shell's
    neck cone: lifting Lumi by the head loads the shell, not the servo shaft. The head's foot sits on the shoulder around the
    tenon (the tenon takes the pan torque and the sideways knocks), three M2 hold it down."""
    z_a = v5.Z_AD0
    gap = 1.3
    pts = [(0.0, z_a), (26.5, z_a), (26.5, z_a + 0.8)]
    z = z_a + 0.8
    while neck_cone_r(z) - gap > 26.5:
        z += 0.2
    pts.append((26.5, z))
    z_top = z + (26.5 - AD_R) * (INNER_PTS[-1][1] - INNER_PTS[-12][1]) / (INNER_PTS[-12][0] - INNER_PTS[-1][0])
    pts += [(AD_R, z_top), (AD_R, Z_FOOT0 - 1.0), (AD_R - 1.0, Z_FOOT0), (0.0, Z_FOOT0)]
    body = rev_profile(pts) + tenon()
    cuts = [horn_pocket6(), cyl(2.3, z_a - 1, TENON_TOP + 1), cable_slot(z_a - 1, Z_FOOT0 + 1)]
    cuts += [cyl(SCR_PILOT / 2, Z_FOOT0 - 5.6, Z_FOOT0 + 1, x, y) for x, y in HEAD_SCREWS]
    return finish(body - fuse(cuts), "head6_adapter", GREY)


# =================================================================================================
# BODY SHELL: a bell over the core
# =================================================================================================
NECK_TOP, NECK_RIM_TOP, PLINTH_R, PLINTH_Z = v4.RIM_TOP, 60.3, 29.5, 54.0     # flat seat for the collar around a short neck rim
NECK_RIM_R = 25.7
COLLAR_KEY_W = 5.0
ARM_AZ, ARM_Z, ARM_SPIN = 78.0, 30.5, 30.0            # arm centre on the body, its long axis 30 deg below 'around the body'
ARM_L, ARM_R, ARM_SIDE, ARM_DEPTH = 15.0, 8.5, 3.0, 4.0   # centre distance of the two ends, radius, straight side height, pocket depth at the centre
ARM_PAD_T, ARM_PAD_Z, ARM_PAD_AZ = 5.0, (20.5, 41.5), (55.0, 101.0)
TAIL_Z, TAIL_R, TAIL_OUT, TAIL_DEPTH = v4.TAIL_Z, 12.0, 4.5, 1.6      # ball r 12, centre 4.5 outside the surface; pocket 1.6 deep at its centre
TAIL_PAD_T, TAIL_PAD_Z, TAIL_PAD_AZ = 3.0, (18.5, 36.0), (165.0, 195.0)
POCKET_CLR = 0.2
BTN_D, BTN_T, BTN_STEM_D = 8.4, 2.0, 5.0              # the two decoy buttons: a disc on the surface, a Ø5 stem pressed through the wall
BTN6_X = (0.0, 11.6, 21.8)                            # lens, decoy, decoy: distance down the slope from the lens
BTN6_Z = tuple(v4.CAM_Z - d * math.cos(math.radians(v4.CAM_PITCH)) for d in BTN6_X)
WINDOW_D = 8.0                                        # window in the shell's wall in front of the lens
BEZEL_D, BEZEL_T, BEZEL_IN, BEZEL_R0, BEZEL_R1 = 11.0, 1.2, 0.8, 3.5, 4.3   # dark lens bezel: 0.8 mm sunk, conical bore (the view cone stays > 90 deg)


def stadium(L, r, z0, z1):
    """two round ends L apart along local x, radius r, from z0 to z1"""
    return bd.Pos(0, 0, (z0 + z1) / 2) * (bd.Box(L, 2 * r, z1 - z0) + bd.Pos(-L / 2, 0, 0) * bd.Cylinder(r, z1 - z0) + bd.Pos(L / 2, 0, 0) * bd.Cylinder(r, z1 - z0))


def arm_frame(s=1):
    f = surf_frame(ARM_AZ, ARM_Z, ARM_DEPTH, ARM_SPIN)
    return f if s > 0 else bd.Location(bd.Plane(origin=(f.position.X, -f.position.Y, f.position.Z),
                                                x_dir=(f.x_axis.direction.X, -f.x_axis.direction.Y, f.x_axis.direction.Z),
                                                z_dir=(f.z_axis.direction.X, -f.z_axis.direction.Y, f.z_axis.direction.Z)))


def arm_local():
    """flat back on z = 0 (the pocket floor), straight sides, round top. Prints flat side down."""
    L, r, h = ARM_L, ARM_R, ARM_SIDE
    top = bd.Pos(0, 0, h) * (bd.Rot(0, 90, 0) * bd.Cylinder(r, L) + bd.Pos(-L / 2, 0, 0) * bd.Sphere(r) + bd.Pos(L / 2, 0, 0) * bd.Sphere(r))
    body = stadium(L, r, 0.0, h + 0.01) + (top & bd.Pos(0, 0, h + r / 2) * bd.Box(L + 2 * r + 2, 2 * r + 2, r))
    return body - cyl(SCR_PILOT / 2, -1.0, 7.5)


def tail_frame():
    return surf_frame(180.0, TAIL_Z, TAIL_DEPTH, 0.0)


def tail_local():
    b = bd.Pos(0, 0, TAIL_DEPTH + TAIL_OUT) * bd.Sphere(TAIL_R) & bd.Pos(0, 0, 20.0) * bd.Box(60, 60, 40.0)
    return b - cyl(SCR_PILOT / 2, -1.0, 8.0)


def tail_pocket_r():
    return math.sqrt(TAIL_R ** 2 - (TAIL_OUT + TAIL_DEPTH) ** 2 + (TAIL_OUT + TAIL_DEPTH) ** 2 - TAIL_OUT ** 2) + POCKET_CLR      # the ball's radius where it crosses the surface


def screw_seat(depth_in):
    """cut for an M2 from inside the shell along local -z: clearance hole and a flat seat for the head `depth_in` below the origin"""
    return cyl(SCR_CLR / 2, -depth_in - 1.0, 1.0) + cyl(SCR_HEAD_D / 2 + 0.3, -depth_in - 12.0, -depth_in)


def shell_neck():
    """flat seat for the collar (z 57.5, out to r 29.5) and a short rim that centres it; the old neck ended in a feather edge"""
    plinth = rev_profile([(NECK_BORE_R, NECK_TOP), (PLINTH_R, NECK_TOP), (PLINTH_R, PLINTH_Z), (26.5, PLINTH_Z), (NECK_BORE_R, 56.3)])
    rim = rev_profile([(NECK_BORE_R, NECK_TOP - 0.1), (NECK_RIM_R, NECK_TOP - 0.1), (NECK_RIM_R, NECK_RIM_TOP), (NECK_BORE_R, NECK_RIM_TOP)])
    key = box_w(-NECK_RIM_R - 1.6, -NECK_RIM_R + 0.5, -COLLAR_KEY_W / 2, COLLAR_KEY_W / 2, NECK_TOP - 0.1, NECK_RIM_TOP)   # at the back
    return plinth + rim + key


@model
def body6_shell():
    """the body from the seam up. Prints as it stands (rim on the bed), no supports. Inside it carries only the four screw lugs,
    the backing belts of the arm and tail pockets."""
    keep = v4.outer_rev() & wbox(SEAM_Z)
    body = (v4.outer_rev() - v4.inner_rev()) & wbox(SEAM_Z)
    adds = [screw_column(a, SEAM_Z, SHELL_LUG_TOP) for a in SHELL_SCREW_ANG]
    adds += [wall_belt(ARM_PAD_Z[0], ARM_PAD_Z[1], ARM_PAD_T, s * ARM_PAD_AZ[0], s * ARM_PAD_AZ[1]) if s > 0 else
             wall_belt(ARM_PAD_Z[0], ARM_PAD_Z[1], ARM_PAD_T, -ARM_PAD_AZ[1], -ARM_PAD_AZ[0]) for s in (1, -1)]
    adds.append(wall_belt(TAIL_PAD_Z[0], TAIL_PAD_Z[1], TAIL_PAD_T, TAIL_PAD_AZ[0], TAIL_PAD_AZ[1]))
    body = body + (fuse(adds) & keep) + shell_neck()
    cuts = [cyl(NECK_BORE_R, 50.0, 70.0)]
    cuts += [cyl(SCR_PILOT / 2, SEAM_Z - 1, SHELL_PILOT_TOP, *pol(a, SHELL_SCREW_R)) for a in SHELL_SCREW_ANG]
    for s in (1, -1):
        f = arm_frame(s)
        cuts.append(f * stadium(ARM_L, ARM_R + POCKET_CLR, 0.0, 30.0))
        cuts.append(f * screw_seat(v4.BODY_WALL + ARM_PAD_T - ARM_DEPTH - 0.9))
    cuts.append(tail_frame() * cyl(tail_pocket_r(), 0.0, 30.0))
    cuts.append(tail_frame() * screw_seat(v4.BODY_WALL + TAIL_PAD_T - TAIL_DEPTH - 0.7))
    cam = v4.cam_loc()
    chest = [cyl(WINDOW_D / 2, -8.0, 3.0), cyl(BEZEL_D / 2 + 0.03, -BEZEL_IN, 4.0),
             cyl(v4.MIC_HOLE_D / 2, -10.0, 4.0, v4.MIC_LOCAL[0], v4.MIC_LOCAL[1])]
    cuts.append(cam * fuse(chest))
    for z in BTN6_Z[1:]:
        cuts.append(v4.surf_loc(z) * cyl(BTN_STEM_D / 2 + 0.03, -10.0, 3.0))
    return finish(body - fuse(cuts), "body6_shell", GREY)


# =================================================================================================
# CAMERA POD (prints front plate down) + STRAP (flat). It stands on the tray: the camera is part of the core.
# Stack frame: middle of the 23.3 x 17.7 footprint, y towards the USB end, x down the slope, z along the lens (camera frame z).
# The stack goes in from behind; its top (SD slot) rests on the front plate, the camera's can sits in the plate's window (this
# locates it), the side walls guide the XIAO board, the strap presses on the heat sink between the two pin-header rows.
# =================================================================================================
POD_WALL, POD_FRONT = 2.4, -6.6                       # wall thickness; front face of the plate (camera frame z) = the print bed
POD_PLATE_Y0 = -6.0                                   # the plate ends here; further towards -y the body wall comes too close
STRAP_T = 2.4
CAN_SOCKET = v4.LENS_SQ + 0.26                       # 8.88: the camera's can is 8.62 square (owner)
SPIGOT_D, SPIGOT_H = 6.0, 1.5                         # locating spigots on the tray's two pod pads (the screws alone would leave +-0.4 mm)
TWR_Y = (10.3, 17.0)                                  # +y strap towers (stack frame y), beside the USB plug
TWR_X = (6.9, 13.7)
TWR_M_L = 5.0                                         # the -y end block is this much thicker than a wall (7.4 in all)
POD_FOOT_X = (17.5, 31.5)                             # the foot on the tray (world x); its ears carry the two screws
POD_EAR = 10.2


def prism_up(pts, z0, z1):
    """extrude an (x, y) polygon from z0 up to z1, whatever its winding"""
    w = bd.Wire.make_polygon([bd.Vector(x, y, z0) for x, y in pts], close=True)
    return bd.extrude(bd.Face(w), amount=z1 - z0, dir=(0, 0, 1))


def pod_stack():
    """the holder in the stack frame. The camera module is NOT fixed to the XIAO stack (it lies on the SD slot on its flex cable), so
    the plate's square socket is what puts the lens on the window's axis: 8.62 mm can (owner's calipers) in an 8.88 mm socket, 3 mm
    deep. Behind it the stack, in front of it (1.2 mm away) the shell's wall: the camera cannot leave the socket once the shell is on."""
    xw, xh, zb, zs = v4.cam_dims()
    ow, ye = xh + POD_WALL, xw + POD_WALL
    zf, zp, zw = POD_FRONT, MODULE_TOP + 0.1, zb - 2.5              # bed face, back of the plate, rear end of the guide walls
    plate = box_w(-ow, ow, POD_PLATE_Y0, ye, zp, zf)
    walls = fuse([box_w(sg * xh, sg * ow, -ye, ye, zw, zf) for sg in (-1, 1)])
    end_m = box_w(-ow, ow, -ye - TWR_M_L, -xw, zs, zf)                             # thick end block: it carries the strap's -y screw
    stops = fuse([box_w(sg * TWR_X[0], sg * ow, xw, ye, zw, zf) for sg in (-1, 1)])
    tower_p = box_w(TWR_X[0], TWR_X[1], TWR_Y[0], TWR_Y[1], zs, zf)                # one +y tower, on the down-slope side (the other
    body = plate + walls + end_m + stops + tower_p                                 # side would run into the deck and the bearing tower)
    # nothing may hang in front of a 45 deg line behind the plate's -y edge (the pod prints plate down; the body wall is there anyway)
    w = bd.Wire.make_polygon([bd.Vector(0, y, z) for y, z in [(POD_PLATE_Y0, zf + 0.01), (POD_PLATE_Y0 - 40.0, zf - 40.0), (POD_PLATE_Y0 - 40.0, zf + 1.0), (POD_PLATE_Y0, zf + 1.0)]], close=True)
    body = body - bd.extrude(bd.Face(w), amount=30.0, both=True)
    # ... and the end block must not start in mid-air between the two side walls: its front is a 45 deg gable that grows out of them
    zg = zf + (-xw - POD_PLATE_Y0)
    g = bd.Wire.make_polygon([bd.Vector(x, -xw, z) for x, z in [(-xh, zg), (0.0, zg - xh), (xh, zg), (xh, zf + 1.0), (-xh, zf + 1.0)]], close=True)
    body = body - bd.extrude(bd.Face(g), amount=TWR_M_L + POD_WALL + 1.0, dir=(0, -1, 0))
    ly, h = v4.LENS_DY, CAN_SOCKET / 2
    cuts = [box_w(-h, h, ly - h, ly + h, zp - 1, zf + 1),                                      # socket for the camera's can
            cyl(v4.MIC_BORE_D / 2, zp - 1, zf + 1, *v4.MIC_S),                                 # sound hole over the microphone
            cyl(SCR_PILOT / 2, zs - 1, zs + 6.0, *STRAP_SCREWS()[0]), cyl(SCR_PILOT / 2, zs - 1, zs + 9.0, *STRAP_SCREWS()[1])]
    return body - fuse(cuts)


def STRAP_SCREWS():
    xw = v4.cam_dims()[0]
    return ((0.0, -xw - (POD_WALL + TWR_M_L) / 2), ((TWR_X[0] + TWR_X[1]) / 2, (TWR_Y[0] + TWR_Y[1]) / 2))


def strap_stack():
    """flat strap behind the heat sink, between the two pin-header rows (all 14 pins stay free), two M2"""
    xw, xh, zb, zs = v4.cam_dims()
    ye = xw + POD_WALL
    z0, z1 = zs - STRAP_T, zs
    bar = box_w(-4.0, 4.0, -ye - TWR_M_L, TWR_Y[1], z0, z1) + box_w(-4.0, TWR_X[1], TWR_Y[0], TWR_Y[1], z0, z1)
    return bar - fuse([cyl(SCR_CLR / 2, z0 - 1, z1 + 1, x, y) for x, y in STRAP_SCREWS()])


def cam_xz(x, z):
    """world (x, z) in the plane y = 0 -> camera frame (x, z)"""
    nr, nz = v4.normal_out(v4.CAM_Z)
    dx, dz = x - v4.r_out(v4.CAM_Z), z - v4.CAM_Z
    return dx * nz - dz * nr, dx * nr + dz * nz


def pod_foot_world():
    """foot plate on the tray pads (world frame) and the 45 deg slab that carries it from the pod's lower wall"""
    xw, xh, zb, zs = v4.cam_dims()
    y0, y1 = v4.STACK_OFF[1] - (xw + POD_WALL), v4.STACK_OFF[1] + TWR_Y[1]
    (x0, x1), (z0, z1), e = POD_FOOT_X, POD_FOOT_Z, POD_EAR
    outline = [(x1, y0), (x1 - e, y0 - e), (x0, y0 - e), (x0, y1 + e), (x1 - e, y1 + e), (x1, y1)]
    foot = prism_up(outline, z0, z1)
    ow = xh + POD_WALL
    fb, ft = cam_xz(x1, z0), cam_xz(x1, z1)                    # the foot's front edge, bottom and top, in the camera frame
    za = fb[1] + (fb[0] - ow)                                  # 45 deg (in the print) from the wall to the foot's front edge
    xr = v4.r_out(v4.CAM_Z) + (ow - 0.5) * v4.normal_out(v4.CAM_Z)[1] + zs * v4.normal_out(v4.CAM_Z)[0]     # world x of the wall's rear end
    pts = [(ow - 0.5, za), fb, cam_xz(xr, z1 - 0.5), (ow - 0.5, zs)]                  # a solid block between the lower wall and the foot
    w = bd.Wire.make_polygon([bd.Vector(x, y0, z) for x, z in pts], close=True)
    slab = v4.cam_loc() * bd.extrude(bd.Face(w), amount=y1 - y0, dir=(0, 1, 0))
    return foot + slab


@model
def body6_pod():
    xw, xh, zb, zs = v4.cam_dims()
    arm_room = v4.stack_shift(box_w(-4.3, TWR_X[1] + 0.4, TWR_Y[0] - 0.3, TWR_Y[1] + 0.4, zs - STRAP_T - 0.6, zs))   # the strap's arm lies here
    pod = v4.cam_loc() * v4.stack_shift(pod_stack()) + (pod_foot_world() - v4.cam_loc() * arm_room)
    holes = [cyl(SCR_CLR / 2, 0.0, 20.0, x, y) + cyl(SPIGOT_D / 2 + 0.1, 0.0, POD_FOOT_Z[0] + SPIGOT_H + 0.3, x, y) for x, y in POD_SCREWS]
    return finish(pod - fuse(holes), "body6_pod", GREY)


@model
def body6_strap():
    return finish(v4.cam_loc() * v4.stack_shift(strap_stack()), "body6_strap", GREY)


def pod_print():
    return v4.cam_loc().inverse() * body6_pod().shape


def strap_print():
    return v4.cam_loc().inverse() * body6_strap().shape


# =================================================================================================
# ELECTRONICS (envelopes and vendor models, for the checks and the viewer)
# =================================================================================================
def env6_core():
    cam = v4.cam_loc()
    usb = v4.vendor("adafruit_4090", bd.Plane(origin=(USB_XF + 13.97, -10.16, USB_Z), x_dir=(0, 1, 0), z_dir=(0, 0, 1)), "env_usbc_4090")
    out = [finish(cam * v4.stack_local(), "env_xiao_stack", "#2da44e"), finish(cam * v4.heatsink_local(), "env_heatsink", "#d0d7de"),
           finish(cam * v4.headers_local(), "env_xiao_headers", "#24292f"), finish(cam * v4.usb_plug_local(), "env_xiao_usb_plug", "#6e7781"), usb]
    return out + v5.sg90_real5()


@model
def lumi_v6_core():
    """the core as it stands on the bench: tray, frame, tower, adapter, camera pod + strap, with the electronics"""
    kids = [body6_tray().shape, body6_frame().shape, body6_tower().shape, head6_adapter().shape, body6_pod().shape, body6_strap().shape]
    return bd.Compound(children=[v4.grouped("printed_core", kids), v4.grouped("electronics", env6_core())], label="lumi_v6_core")


# =================================================================================================
# HEAD: front shell (prints face down), rear cap (prints on its flat speaker grille), display plate, speaker cup
# Face frame: u along the face normal (towards the viewer), rho = distance from the face axis.
# =================================================================================================
R_H, RI_H, S_H, G_H = v4.R_H, v4.RI_H, v4.S_H, v4.G_H
REAR_U, REAR_WALL = -45.0, 2.6                        # flat rear face (the speaker grille) and its thickness
CONE_C = R_H * math.sqrt(2.0)                         # outer 45 deg cone, tangent to the head sphere: rho - u = CONE_C
PLATE_BOSS_ANG, PLATE_BOSS_RHO = (90.0, 200.0, 340.0), 39.6     # three ribs in the front shell carry the display plate (angle from +y)
U_CHEEK = 4.6                                         # the cap's two screws, under the cheek discs (v4 / v5: 3.1)
RING_R0, RING_U = 41.0, (-1.2, 5.6)                   # the cap's locating ring inside the front shell
v5.SPK_U_F = -40.0                                    # speaker's front face; 2.4 mm to the grille wall (3 mm foam ring)
INLAY6_CLR = 0.1
CHEEK_R, CHEEK_STEM = 10.0, 7.0                       # cheek disc Ø20 (v4: 18): 3.3 mm of wall between its stem holes and the screw hole
EAR_CH = 2.5                                          # chamfer of the ear's back edge (it lies on the bed)
TNG_HW, TNG_T, TNG_Z = 7.0, 5.0, (-8.5, 2.5)          # ear tongue: 14 wide on the back face, 45 deg sides, 5 thick; along the ear axis
TNG_SCREW_Z = -5.0                                    # M2 x 6 across the tongue inside the head: the ear cannot be pulled out


def rev_u(pts):
    """revolve a (u, rho) polygon about the face axis"""
    w = bd.Wire.make_polygon([bd.Vector(u, r, 0.0) for u, r in pts], close=True)
    return bd.revolve(bd.Face(w), axis=bd.Axis.X)


_HEAD_SHELL = []


def head6_shell():
    """v4's head (sphere, flat face, flat foot) with a flat rear face on a 45 deg cone: the cap prints on that flat without
    support, and the flat is the speaker grille. Head frame, before PH."""
    if _HEAD_SHELL:
        return _HEAD_SHELL[0]
    t = R_H / math.sqrt(2.0)
    outer = (bx(-BIG, G_H, -BIG, BIG, -BIG, BIG) & v4.ball(R_H)) + rev_u([(REAR_U, 0.0), (REAR_U, CONE_C + REAR_U), (-t, t), (-t, 0.0)])
    outer = bx(REAR_U, BIG, -BIG, BIG, -BIG, BIG) & outer
    # face rim: a true 45 deg cone (v4: a 1.8 mm round; the front shell prints face down and a round or shallow edge on the bed overhangs)
    r0 = v4.FACE_FLAT_R - 0.6
    outer = outer - rev_u([(G_H + 0.1, r0 - 0.1), (G_H + 0.1, 60.0), (G_H - 8.0, 60.0), (G_H - 8.0, r0 + 8.0)])
    o = TH(outer) & wbox(v4.FOOT_Z)
    ci, ti, ui = CONE_C - v4.WALL_H * math.sqrt(2.0), RI_H / math.sqrt(2.0), REAR_U + REAR_WALL
    cav = (bx(-BIG, G_H - v4.FACE_T, -BIG, BIG, -BIG, BIG) & v4.ball(RI_H)) + rev_u([(ui, 0.0), (ui, ci + ui), (-ti, ti), (-ti, 0.0)])
    cav = bx(ui, BIG, -BIG, BIG, -BIG, BIG) & cav
    c = TH(cav) & wbox(v4.FOOT_Z + v4.FOOT_T)
    _HEAD_SHELL.append(o - c)
    return _HEAD_SHELL[0]


def cheek_loc6(s):
    return v4.surface_frame(unit(v4.f2h(U_CHEEK, s * math.sqrt(R_H ** 2 - U_CHEEK ** 2), 0.0)), R_H)


def cheek6_local():
    """cheek disc: covers the cap screw (room for an M2 button or pan head), two Ø4 stems pressed into the front shell.
    Prints crown down."""
    d = bd.Pos(0, 0, 0.2) * bd.Cylinder(CHEEK_R, 6.4)                   # z -3.0 .. 3.4
    d = bd.chamfer(list(d.faces().sort_by(bd.Axis.Z)[-1].edges()), 1.2)
    d = d - v4.local_ball() - cyl(3.5, -4.0, 2.2)
    return d + fuse([cyl(2.0, -2.3, 0.6, 0.0, sy * CHEEK_STEM) for sy in (-1, 1)])


def tongue_prism(grow=0.0, z0=TNG_Z[0], z1=TNG_Z[1]):
    """ear tongue in the ear frame: flat on the ear's back face (the bed when the ear prints), 45 deg sides"""
    g, yb = grow, v4.EAR_T / 2
    pts = [(-TNG_HW - 2.4 * g, yb + g), (TNG_HW + 2.4 * g, yb + g), (TNG_HW - TNG_T + 0.4 * g, yb - TNG_T - g), (-(TNG_HW - TNG_T) - 0.4 * g, yb - TNG_T - g)]
    w = bd.Wire.make_polygon([bd.Vector(x, y, z0) for x, y in pts], close=True)
    return bd.extrude(bd.Face(w), amount=z1 - z0, dir=(0, 0, 1))


def ear6_local():
    """v4's ear with a chamfer instead of a round on the back edge (it lies on the bed), and one flat tongue instead of two
    round pegs that needed support. Prints back down, no supports."""
    body = v4.ell_slab(v4.EAR_A, v4.EAR_B, -v4.EAR_T / 2, v4.EAR_T / 2, v4.EAR_CZ)
    body = bd.chamfer(list(body.faces().sort_by(bd.Axis.Y)[-1].edges()), EAR_CH)
    body = bd.fillet(list(body.faces().sort_by(bd.Axis.Y)[0].edges()), v4.EAR_FILLET)
    body = body - v4.ell_slab(v4.INLAY_A + INLAY6_CLR, v4.INLAY_B + INLAY6_CLR, -v4.EAR_T / 2 - 1, -v4.EAR_T / 2 + v4.POCKET_D, v4.INLAY_CZ)
    body = body - v4.ear_ball() + tongue_prism()
    return body - v4.cyl_y(SCR_PILOT / 2, v4.EAR_T / 2 - TNG_T - 1.0, v4.EAR_T / 2 + 1.0, 0.0, TNG_SCREW_Z)


def cap_ring():
    """locating ring of the cap inside the front shell, on a 45 deg corbel, with a boss at each side for the cheek screws"""
    u0, u1 = RING_U
    ring = rev_u([(u0 - 3.4, RING_R0 + 3.4), (u0, RING_R0), (u1, RING_R0), (u1, 46.0), (u0 - 3.4, 46.0)])
    w = bd.Wire.make_polygon([bd.Vector(u, y, 0.0) for u, y in [(8.4, 35.5), (8.4, 44.5), (-8.4, 44.5), (0.6, 35.5)]], close=True)
    boss = bd.extrude(bd.Face(w), amount=5.0, both=True)
    allr = ring + boss + bd.mirror(boss, bd.Plane.XZ)
    gaps = fuse([bd.Rot(a, 0, 0) * bx(2.4, 9.0, 36.0, 47.0, -4.6, 4.6) for a in PLATE_BOSS_ANG])      # room for the plate's screw heads
    allr = allr - gaps
    return (allr & v4.ball(RI_H - 0.25)) + (allr & (bx(-BIG, S_H, -BIG, BIG, -BIG, BIG) & v4.ball(RI_H + 0.4)))


@model
def head6_front():
    """front shell with the foot. Three ribs carry the display plate (M2), the foot sits on the adapter's tenon (3 x M2 from inside,
    before the display goes in), the cap's screws pass through the sides under the cheeks."""
    sh = head6_shell()
    f = (sh & TH(bx(S_H, BIG, -BIG, BIG, -BIG, BIG))) + (sh & v4.chin_box())
    ribs = fuse([bd.Rot(a, 0, 0) * bx(v4.PL_FRONT, G_H - v4.FACE_T + 0.1, 36.7, 47.0, -3.5, 3.5) for a in PLATE_BOSS_ANG])
    f = f + TH(ribs & v4.ball(R_H - 0.3))
    cuts = [cu(36.3, G_H - v4.FACE_T - 1, G_H - v4.LIP_T, 0, 0), cu(35.5, G_H - v4.LIP_T - 0.1, G_H + 1, 0, 0)]      # glass pocket, lip opening
    cuts += [bd.Rot(a, 0, 0) * cu(SCR_PILOT / 2, v4.PL_FRONT - 1.0, v4.PL_FRONT + 9.5, PLATE_BOSS_RHO, 0.0) for a in PLATE_BOSS_ANG]
    cuts += [v4.cyl_y(SCR_CLR / 2, sg * 40.0, sg * 49.0, U_CHEEK, 0.0) for sg in (-1, 1)]
    f = f - TH(fuse(cuts))
    f = f - fuse([cheek_loc6(sg) * fuse([cyl(2.03, -4.0, 1.5, 0.0, sy * CHEEK_STEM) for sy in (-1, 1)]) for sg in (-1, 1)])
    f = PH(f)
    world = [tenon(0.2, Z_FOOT0 - 1, Z_FOOT1 + 1), cable_slot(Z_FOOT0 - 1, Z_FOOT1 + 1, 0.2)]
    world += [cyl(SCR_CLR / 2, Z_FOOT0 - 1, Z_FOOT1 + 1, x, y) for x, y in HEAD_SCREWS]
    return finish(f - fuse(world), "head6_front", GREY)


@model
def head6_cap():
    """rear cap: located by its ring in the front shell, held by one M2 on each side (under the cheeks). The flat rear is the
    speaker grille; the ears plug in with a flat tongue each."""
    sh = head6_shell()
    c = sh & TH(bx(-BIG, S_H, -BIG, BIG, -BIG, BIG))
    chin = TH(bx(-33.0, 10.0, -24.2, 24.2, -BIG, v4.CHIN_V + 0.2))               # the front shell's chin: the cap's ring stops beside it
    c = (c + (TH(cap_ring()) & wbox(v4.FOOT_Z + v4.FOOT_T + 0.2))) - v4.chin_box(0.2) - chin
    pitch, rmax, rh = v5.SPK_GRILLE
    cuts = [cu(rh, REAR_U - 1, REAR_U + REAR_WALL + 1, y, vv) for y, vv in h2.grille_points(pitch, rmax)]
    cuts += [v4.cyl_y(SCR_PILOT / 2, sg * 34.5, sg * 44.6, U_CHEEK, 0.0) for sg in (-1, 1)]
    slot = v4.ear_loc() * tongue_prism(0.2, TNG_Z[0] - 6.0, TNG_Z[1] + 6.0)
    c = c - TH(fuse(cuts)) - slot - bd.mirror(slot, bd.Plane.XZ)
    return finish(PH(c), "head6_cap", GREY)


@model
def head6_plate():
    """display carrier: 4 posts on the display's M2 standoffs (M2 x 10 from behind, no counterbores), 3 x M2 into the ribs of the
    front shell. Prints back down, posts up."""
    PLb, PLf, END = v4.PL_BACK, v4.PL_FRONT, v4.STANDOFF_END_U
    plate = bx(PLb, PLf, -BIG, BIG, -BIG, BIG) & v4.ball(RI_H - 0.35)
    posts = fuse([cu(v4.POST_D / 2, PLf - 0.2, END, y, v) for y, v in v4.POSTS])
    cuts = [cu(M2_CLR / 2, PLb - 1, END + 1, y, v) for y, v in v4.POSTS]
    ang = math.degrees(math.atan2(h2.HDR12_VENDOR[1], h2.HDR12_VENDOR[0]))
    sy, sv = pol(ang, 34.5)
    cuts.append(bd.Pos(0, sy, sv) * bd.Rot(ang, 0, 0) * bx(PLb - 1, PLf + 1, -2.75, 2.75, -7.0, 7.0))            # the display's 12-pin header
    cuts.append(v5.cup_groove_face())
    cuts += [bd.Rot(a, 0, 0) * cu(SCR_CLR / 2, PLb - 1, PLf + 1, PLATE_BOSS_RHO, 0.0) for a in PLATE_BOSS_ANG]
    cuts += [bx(PLb - 1, PLf + 1, sg * 34.9, sg * 50.0, -5.8, 5.8) for sg in (-1, 1)]                             # the cap's screw bosses
    body = TH(plate + posts - fuse(cuts)) & wbox(v4.FOOT_Z + v4.FOOT_T + 3.5)
    return finish(PH(body), "head6_plate", GREY)


CUP6_STEP_FROM_FRONT = 13.0                           # the wide pocket runs 13 mm behind the speaker's front face, then the bore narrows


def cup6_face():
    """speaker cup in the face frame. Like v5's, but the wide pocket (flange diameter + clearance) is CUP6_STEP_FROM_FRONT deep
    measured from the speaker's front face, so it takes the whole of a speaker whose body is wider than the vendor model near the
    flange. The bore narrows to the tube (CUP_RI) only after that. The crush ribs stay at the flange."""
    u_f = v4.PL_BACK + v5.CUP_GROOVE_D - 0.1                  # front end, in the plate's groove
    u_flange_back = v5.SPK_U_F + v5.SPK_FL_T                  # the flange's back face (the ribs end here)
    u_r = u_flange_back - v5.CUP_CB                           # rear rim: the flange sticks out 1 mm
    u_step = v5.SPK_U_F + CUP6_STEP_FROM_FRONT                # floor of the wide pocket, where the bore narrows
    u_fl = u_step + (v5.CUP_RF - v5.CUP_RO)                   # start of the 45 deg flare (it prints rim up: widening upwards)
    pocket_r = v5.SPK_FL_R + v5.SPK_POCKET_CLR
    prof = [(v5.CUP_RI, u_f), (v5.CUP_FOOT_R, u_f), (v5.CUP_FOOT_R, u_f - 1.0), (v5.CUP_RO, u_f - 1.0 - (v5.CUP_FOOT_R - v5.CUP_RO)),
            (v5.CUP_RO, u_fl), (v5.CUP_RF, u_step), (v5.CUP_RF, u_r), (pocket_r, u_r), (pocket_r, u_step), (v5.CUP_RI, u_step)]
    w = bd.Wire.make_polygon([bd.Vector(u, r, 0) for r, u in prof], close=True)
    cup = bd.revolve(bd.Face(w), axis=bd.Axis.X)
    ribs = [cu(0.6, u_r, u_flange_back + 0.01, *pol(a, v5.SPK_FL_R - v5.SPK_RIB_BITE + 0.6)) for a in (90.0, 210.0, 330.0)]
    notch = bd.Pos(u_f - 1.25, 0, -(v5.CUP_RI + v5.CUP_RO) / 2) * bd.Box(2.6, 3.0, 3.0)     # wire notch at the plate end, at the bottom
    return cup + fuse(ribs) - notch


def cup6_print():
    """the cup standing on its plate end (the front end on the bed)"""
    return bd.Rot(0, 90, 0) * cup6_face()


@model
def head6_cup():
    """speaker cup: stands on the plate (groove), the speaker's flange sits in the wide pocket that runs 13 mm behind the front face"""
    return finish(PH(TH(cup6_face())), "head6_cup", GREY)


@model
def head6_ear():
    return finish(PH(v4.ear_loc() * ear6_local()), "head6_ear", WHITE)


@model
def head6_cheek():
    return finish(PH(cheek_loc6(1) * cheek6_local()), "head6_cheek", PINK)


# =================================================================================================
# OUTER PARTS: every one has a flat face to print on and is screwed from inside, pressed in or held by the next part
# =================================================================================================
COLLAR_R0, COLLAR_R1, COLLAR_Z0, COLLAR_Z1 = NECK_RIM_R + 0.15, 30.5, NECK_TOP + 0.1, 62.0
BOW_X, BOW_DZ = COLLAR_R1 + 1.8, 2.0                  # bow centre: in front of the collar, 2 mm above the collar's flat underside


@model
def body6_collar():
    """collar and bow in one piece (same colour). Flat underside on the shell's seat, centred by the neck rim, kept from turning by
    the rim's key at the back, kept from lifting by the head above it: no fastener."""
    r0, r1, z0, z1 = COLLAR_R0, COLLAR_R1, COLLAR_Z0, COLLAR_Z1
    ring = rev_profile([(r0, z0), (r1 - 0.6, z0), (r1, z0 + 0.6), (r1, z1 - 1.4), (r1 - 1.4, z1), (r0, z1)])
    bow = v4.bow_lobe(1) + v4.bow_lobe(-1) + v4.ellipsoid(3.4, 3.2, 4.2, x=1.0)
    bow = wbox(z0) & (bd.Pos(BOW_X, 0, z0 + BOW_DZ) * bow)                      # box first: a sphere-first boolean leaves a spike here
    # room for the head above (sphere R_H + 1.2 about the head centre), as a revolved polygon instead of a sphere boolean
    rs = [22.0 + 1.5 * k for k in range(13)]
    clear = rev_profile([(r, v4.Z_H - math.sqrt((R_H + 1.2) ** 2 - r ** 2)) for r in rs] + [(rs[-1], 90.0), (rs[0], 90.0)])
    part = ring + bow - clear
    part = part - box_w(-NECK_RIM_R - 1.9, -NECK_RIM_R + 0.6, -COLLAR_KEY_W / 2 - 0.2, COLLAR_KEY_W / 2 + 0.2, z0 - 1, z1 + 1)
    return finish(part, "body6_collar", PINK)


@model
def body6_arm():
    """left arm (the right one is the same part): flat back in a pocket of the shell, one M2 from inside the shell"""
    return finish(arm_frame(1) * arm_local(), "body6_arm", WHITE)


@model
def body6_tail():
    return finish(tail_frame() * tail_local(), "body6_tail", WHITE)


@model
def body6_foot():
    """left foot: v4's shape (it prints on its sole), one M2 from inside the tray"""
    f = v4.body4_foot().shape
    a = math.radians(FOOT_AZ)
    f = f - bd.Pos(0.25 * math.cos(a), 0.25 * math.sin(a), 0) * (v4.outer_rev() & wbox(SEAM_Z - 0.3))      # 0.25 mm to the shell that slides down past it
    p0, n = foot_axis(1)
    return finish(f - loc(p0, cross((0, 0, 1), n), n) * cyl(SCR_PILOT / 2, -1.0, 8.0), "body6_foot", WHITE)


def bezel_local():
    """dark lens bezel: pressed 0.8 mm into the shell, conical bore so the view cone stays wide. z = 0 on the shell's surface."""
    r = BEZEL_D / 2
    b = rev_profile([(BEZEL_R0, 0.0), (r, 0.0), (r, BEZEL_T - 0.3), (r - 0.3, BEZEL_T), (BEZEL_R1, BEZEL_T)])
    return bd.Pos(0, 0, -BEZEL_IN) * b


def button6_local():
    """decoy button: a disc on the surface (chamfered rim), a Ø5 stem pressed through the wall. Prints face down."""
    d = bd.Pos(0, 0, BTN_T / 2) * bd.Cylinder(BTN_D / 2, BTN_T)
    d = bd.chamfer(list(d.faces().sort_by(bd.Axis.Z)[-1].edges()), 0.6)
    return d + cyl(BTN_STEM_D / 2, -2.6, 0.1)


@model
def body6_bezel():
    return finish(v4.cam_loc() * bezel_local(), "body6_bezel", BTN_DARK)


@model
def body6_button():
    return finish(v4.surf_loc(BTN6_Z[1]) * button6_local(), "body6_button", BTN_DARK)


COUPON_PILOTS = (1.5, 1.6, 1.7, 1.8)


@model
def test6_coupon():
    """print this first (5 minutes): four M2 pilot holes, Ø1.5 / 1.6 / 1.7 / 1.8 from the chamfered corner, and one counterbore with
    its membrane. The model uses Ø1.7; if your filament wants another one, change SCR_PILOT before printing the rest."""
    b = box_w(0.0, 44.0, 0.0, 10.0, 0.0, 10.0) - prism_up([(-1.0, -1.0), (3.0, -1.0), (-1.0, 3.0)], -1.0, 11.0)
    cuts = [cyl(d / 2, 2.0, 11.0, 6.0 + 8.0 * k, 5.0) for k, d in enumerate(COUPON_PILOTS)]
    cuts += [cyl(SCR_HEAD_D / 2, -1.0, 3.0, 38.0, 5.0), cyl(SCR_CLR / 2, 3.0 + MEMBRANE, 11.0, 38.0, 5.0)]
    return finish(b - fuse(cuts), "test6_coupon", GREY)


# =================================================================================================
# ASSEMBLIES (for the live viewer; do not snapshot the whole model, see CLAUDE.md)
# =================================================================================================
def speaker6():
    return v5.speaker_head()


def outer6_children():
    arm, foot, ear, cheek = body6_arm().shape, body6_foot().shape, head6_ear().shape, head6_cheek().shape
    inlay = v4.head4_ear_inner().shape
    arm_r = finish(arm_frame(-1) * arm_local(), "body6_arm_R", WHITE)
    b2 = finish(v4.surf_loc(BTN6_Z[2]) * button6_local(), "body6_button_2", BTN_DARK)
    return [body6_shell().shape, head6_front().shape, head6_cap().shape, ear, v4.mirrored(ear, "head6_ear_R"), inlay,
            v4.mirrored(inlay, "head4_ear_inner_R"), cheek, v4.mirrored(cheek, "head6_cheek_R"), body6_collar().shape, arm, arm_r,
            foot, v4.mirrored(foot, "body6_foot_R"), body6_tail().shape, body6_bezel().shape, body6_button().shape, b2]


def core6_children():
    return [body6_tray().shape, body6_frame().shape, body6_tower().shape, head6_adapter().shape, body6_pod().shape, body6_strap().shape,
            head6_plate().shape, head6_cup().shape]


@model
def lumi_v6_grouped():
    """three groups: outer_shell, core (everything printed inside), electronics"""
    env = env6_core() + [speaker6(), v4.board_vendor4()]
    return bd.Compound(children=[v4.grouped("outer_shell", outer6_children()), v4.grouped("core", core6_children()),
                                 v4.grouped("electronics", env)], label="lumi_v6_grouped")


@model
def lumi_v6_preview():
    """outside only, with the black glass and two eyes: the look"""
    return bd.Compound(children=outer6_children() + [body6_tray().shape] + v4.face_preview(), label="lumi_v6_preview")


# =================================================================================================
# WHAT cad/check_v6.py COMPARES
# =================================================================================================
CORE_NAMES = ("base_tray", "servo_frame", "bearing_tower", "head_adapter", "camera_pod", "camera_strap", "xiao_stack", "heatsink",
              "xiao_headers", "usb_plug", "usbc_4090", "sg90", "foot_L", "foot_R")
# the horn sits in the adapter's pocket; the ear tongues pass through the cap; the cup stands in the plate's groove with the speaker in it
ALLOWED = {("head_adapter", "sg90"), ("speaker_cup", "speaker")}       # ... and the cup's three ribs grip the speaker's flange (0.1 mm)


def check_parts():
    foot, ear, cheek, arm = body6_foot().shape, head6_ear().shape, head6_cheek().shape, body6_arm().shape
    return {"base_tray": body6_tray().shape, "servo_frame": body6_frame().shape, "bearing_tower": body6_tower().shape,
            "head_adapter": head6_adapter().shape, "camera_pod": body6_pod().shape, "camera_strap": body6_strap().shape,
            "body_shell": body6_shell().shape, "head_front": head6_front().shape, "head_cap": head6_cap().shape,
            "display_plate": head6_plate().shape, "speaker_cup": head6_cup().shape, "ear_L": ear, "ear_R": v4.mirrored(ear, "e"),
            "cheek_L": cheek, "cheek_R": v4.mirrored(cheek, "c"), "collar": body6_collar().shape, "arm_L": arm,
            "arm_R": arm_frame(-1) * arm_local(), "foot_L": foot, "foot_R": v4.mirrored(foot, "f"), "tail": body6_tail().shape,
            "bezel": body6_bezel().shape, "button_1": body6_button().shape, "button_2": v4.surf_loc(BTN6_Z[2]) * button6_local()}


def lens_alignment():
    """numbers that show the lens sits behind the shell's window: everything is built on the same camera frame (v4.cam_loc), so the
    socket, the lens and the window share one axis by construction; the play is what the fits leave"""
    xw, xh, zb, zs = v4.cam_dims()
    can_top = zb + v4.T_CAN
    return {"socket centre minus window centre (x, y)": (0.0, 0.0),
            "can 8.62 in socket": f"{CAN_SOCKET:.2f} (play +-{(CAN_SOCKET - v4.LENS_SQ) / 2:.2f})",
            "socket depth around the can": f"{POD_FRONT - MODULE_TOP:.1f} of the can's {v4.T_CAN - v4.SD_TOP:.1f}",
            "lens barrel front behind the wall's inner face": f"{-v4.BODY_WALL - (can_top + 0.9):.2f}",
            "window radius minus lens barrel radius": f"{WINDOW_D / 2 - 3.25:.2f}",
            "play pod on tray spigots / shell on tray ring": "+-0.10 / +-0.20"}


def check_env():
    cam = v4.cam_loc()
    sg = [s for s in v5.sg90_real5() if s.label.endswith("body")][0]
    usb = v4.box_w(USB_XF, USB_XF + 13.97, -10.16, 10.16, USB_Z, USB_Z + 4.77)
    display = PH(TH(cu(35.9, v4.STANDOFF_END_U + 0.05, G_H - v4.LIP_T - 0.3, 0, 0)))             # glass + module + board as one disc
    spk = PH(TH(cu(v5.SPK_FL_R, v5.SPK_U_F, v5.SPK_U_F + v5.SPK_FL_T, 0, 0) + cu(v5.SPK_BODY_R, v5.SPK_U_F, v5.SPK_U_F + v5.SPK_DEPTH, 0, 0)))
    return {"xiao_stack": cam * v4.stack_local(), "heatsink": cam * v4.heatsink_local(), "xiao_headers": cam * v4.headers_local(),
            "usb_plug": cam * v4.usb_plug_local(), "usbc_4090": usb, "sg90": sg, "display": display, "speaker": spk}


# =================================================================================================
# PRINT ORIENTATION (Bambu A1, 256 x 256; supports OFF for every part; one filament per plate)
# =================================================================================================
ROT_NONE, ROT_FLIP = v4.ROT_NONE, v4.ROT_FLIP
ROT_FACE_DOWN, ROT_REAR_DOWN, ROT_EAR = v4.ROT_OPEN_DOWN, v4.ROT_BACK_DOWN, v4.ROT_EAR
pr = v4.pr


def jobs6():
    """plate -> [(part name, shape, rotation onto the bed, x, y, colour)]"""
    foot = body6_foot().shape
    return {
        "core_1_grey": [
            ("base_tray", body6_tray().shape, ROT_NONE, 58, 58, GREY),
            ("servo_frame", body6_frame().shape, ROT_FLIP, 150, 45, GREY),
            ("bearing_tower", body6_tower().shape, ROT_NONE, 215, 45, GREY),
            ("head_adapter", head6_adapter().shape, ROT_NONE, 150, 115, GREY),
            ("camera_pod", pod_print(), ROT_FLIP, 215, 115, GREY),
            ("camera_strap", strap_print(), ROT_NONE, 215, 165, GREY),
            ("display_plate", head6_plate().shape, ROT_REAR_DOWN, 55, 170, GREY),
            ("speaker_cup", cup6_print(),ROT_NONE, 140, 190, GREY),
            ("screw_coupon", test6_coupon().shape, ROT_NONE, 215, 215, GREY)],
        "skin_1_grey_body": [
            ("body_shell", body6_shell().shape, ROT_NONE, 128, 128, GREY)],
        "skin_2_grey_head": [
            ("head_front", head6_front().shape, ROT_FACE_DOWN, 65, 128, GREY),
            ("head_cap", head6_cap().shape, ROT_REAR_DOWN, 185, 128, GREY)],
        "skin_3_white": [
            ("ear_1", ear6_local(), ROT_EAR, 30, 60, WHITE),
            ("ear_2", ear6_local(), ROT_EAR, 75, 60, WHITE),
            ("arm_1", arm_local(), ROT_NONE, 40, 150, WHITE),
            ("arm_2", arm_local(), ROT_NONE, 90, 150, WHITE),
            ("foot_L", foot, ROT_NONE, 150, 60, WHITE),
            ("foot_R", v4.mirrored(foot, "f"), ROT_NONE, 190, 60, WHITE),
            ("tail", tail_local(), ROT_NONE, 160, 150, WHITE)],
        "skin_4_pink": [
            ("ear_inlay_1", v4.ear_inner_local(), ROT_EAR, 30, 60, PINK),
            ("ear_inlay_2", v4.ear_inner_local(), ROT_EAR, 60, 60, PINK),
            ("cheek_1", cheek6_local(), ROT_FLIP, 100, 40, PINK),
            ("cheek_2", cheek6_local(), ROT_FLIP, 100, 75, PINK),
            ("collar", body6_collar().shape, ROT_NONE, 170, 70, PINK)],
        "skin_5_dark": [
            ("lens_bezel", bezel_local(), ROT_NONE, 110, 128, BTN_DARK),
            ("button_1", button6_local(), ROT_FLIP, 128, 128, BTN_DARK),
            ("button_2", button6_local(), ROT_FLIP, 146, 128, BTN_DARK)],
    }


PLATE_NAMES6 = ("core_1_grey", "skin_1_grey_body", "skin_2_grey_head", "skin_3_white", "skin_4_pink", "skin_5_dark")


def make_plate6(name):
    return v4.plate(name + "_v6", [pr(sh, rot, x, y, lab, col) for lab, sh, rot, x, y, col in jobs6()[name]])


@model
def v6_core_1_grey():
    return make_plate6("core_1_grey")


@model
def v6_skin_1_grey_body():
    return make_plate6("skin_1_grey_body")


@model
def v6_skin_2_grey_head():
    return make_plate6("skin_2_grey_head")


@model
def v6_skin_3_white():
    return make_plate6("skin_3_white")


@model
def v6_skin_4_pink():
    return make_plate6("skin_4_pink")


@model
def v6_skin_5_dark():
    return make_plate6("skin_5_dark")


PLATES6 = (v6_core_1_grey, v6_skin_1_grey_body, v6_skin_2_grey_head, v6_skin_3_white, v6_skin_4_pink, v6_skin_5_dark)


if __name__ == "__main__":
    import os
    names = [n for n in os.environ.get("ONLY", "").split(",") if n]
    todo = (body6_tray, body6_frame, body6_tower, head6_adapter, body6_shell, body6_pod, body6_strap, head6_front, head6_cap, head6_plate,
            head6_cup, head6_ear, head6_cheek, body6_collar, body6_arm, body6_tail, body6_foot, body6_bezel, body6_button)
    for m in todo:
        if names and m.__name__ not in names:
            continue
        d = m()
        bb = d.shape.bounding_box()
        print(f"   {d.shape.label}: volume {d.shape.volume / 1000:.2f} cm3, solids {len(d.shape.solids())}, "
              f"x {bb.min.X:.1f}..{bb.max.X:.1f} y {bb.min.Y:.1f}..{bb.max.Y:.1f} z {bb.min.Z:.1f}..{bb.max.Z:.1f}  {d.url}", flush=True)
