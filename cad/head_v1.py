"""Lumi head v1 (draft): a ball shell around the head electronics.

Units mm, Z up, +X forward (display and camera face +X), pan axis = Z through the ball centre.
All electronics are ENVELOPES (plain solids), not vendor CAD. Numbers marked VERIFY are guesses
to be replaced by caliper measurements of the real boards (see PLAN.md section 6).

Layout (head frame, origin = ball centre):
  front flat  : Waveshare 2.1" round board behind a Ø54 window, camera hole above it
  top flat    : WS2812 16-LED ring facing up (translucent diffuser goes in the Ø40 hole later)
  rear flat   : Ø40 speaker facing backwards, grille holes
  bottom flat : pan-servo interface (horn pattern + cable hole), in the bottom cap
  split       : vertical seam at x = SPLIT_X (front shell / rear shell), behind the display
"""
import build123d as bd
from cadgen import model

# ---- ball ---------------------------------------------------------------------------------
BALL_D = 130.0
WALL = 2.4
R = BALL_D / 2
RI = R - WALL
FRONT_X, REAR_X = 40.0, -46.0      # flat planes (distance from centre, outer face)
TOP_Z, BOT_Z = 52.0, -52.0
SPLIT_X = 14.0
BIG = 400.0

# ---- electronics envelopes (VERIFY all against the real boards) --------------------------
DISP_PCB_D = 70.0      # Waveshare ESP32-S3-Touch-LCD-2.1 PCB diameter - NOT published as text, guess
DISP_T = 12.0          # PCB + LCD + parts behind it - guess
DISP_WIN_D = 54.0      # visible round window (2.1" active area is about 53 mm)
DISP_Z = -13.0         # display centre height
XIAO = (22.0, 17.8, 21.0)   # X depth (Sense + OV5640 + heat sink, guess), Y width, Z height
XIAO_Z = 36.0         # XIAO stack centre height, lens hole sits on this height
LENS_D = 7.0
AMP = (7.5, 19.2, 17.8)     # MAX98357A breakout (X, Y, Z)
SPK_D, SPK_T = 40.0, 6.5
RING_D, RING_T = 44.5, 6.0  # 16-LED WS2812 ring, outer diameter varies by seller (VERIFY)

# ---- pan servo interface (STS3215 horn pattern from the archived arm project) ------------
HORN_PCD = 13.86
HORN_HOLE_D = 3.2
CABLE_HOLE_D = 10.0

FRONT_IN = FRONT_X - WALL      # inner face of the front plate


def box(x0, x1, y0, y1, z0, z1):
    return bd.Pos((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2) * bd.Box(x1 - x0, y1 - y0, z1 - z0)


def cyl_x(r, x0, x1, y, z):
    return bd.Pos((x0 + x1) / 2, y, z) * bd.Rot(0, 90, 0) * bd.Cylinder(r, x1 - x0)


def cyl_z(r, z0, z1, x, y):
    return bd.Pos(x, y, (z0 + z1) / 2) * bd.Cylinder(r, z1 - z0)


def cavity():
    """The free interior volume (used by the fit check too)."""
    return bd.Sphere(RI) & box(REAR_X + WALL, FRONT_IN, -BIG, BIG, BOT_Z + WALL, TOP_Z - WALL)


def shell_body():
    outer = bd.Sphere(R) & box(REAR_X, FRONT_X, -BIG, BIG, BOT_Z, TOP_Z)
    body = outer - cavity()
    # display seat: a ring that locates the PCB behind the front plate
    seat = cyl_x(DISP_PCB_D / 2 + 3.0, FRONT_IN - DISP_T, FRONT_IN, 0, DISP_Z) \
        - cyl_x(DISP_PCB_D / 2 + 0.4, FRONT_IN - DISP_T, FRONT_IN, 0, DISP_Z)
    # XIAO cradle: U-shaped sleeve (open at the bottom for the USB-C plug)
    w, h = XIAO[1] + 3.2, XIAO[2] + 1.6
    cradle = box(FRONT_IN - 12, FRONT_IN, -w / 2, w / 2, XIAO_Z - XIAO[2] / 2, XIAO_Z - XIAO[2] / 2 + h) \
        - box(FRONT_IN - 12, FRONT_IN, -XIAO[1] / 2 - 0.2, XIAO[1] / 2 + 0.2, XIAO_Z - XIAO[2] / 2 - 1, XIAO_Z + XIAO[2] / 2)
    return body + ((seat + cradle) & bd.Sphere(RI + 0.5))


def front_cut():
    c = cyl_x(DISP_WIN_D / 2, FRONT_IN - 1, FRONT_X + 1, 0, DISP_Z)          # display window
    return c + cyl_x(LENS_D / 2, FRONT_IN - 1, FRONT_X + 1, 0, XIAO_Z)       # camera lens


def rear_cut():
    c = cyl_z(20.0, TOP_Z - WALL - 1, TOP_Z + 1, -12.0, 0)                   # LED ring window
    holes = [(0.0, 0.0)] + [(7 * bd.cos(a), 7 * bd.sin(a)) for a in range(0, 360, 60)] \
        + [(13 * bd.cos(a), 13 * bd.sin(a)) for a in range(15, 360, 30)]       # speaker grille
    for y, z in holes:
        c += cyl_x(1.5, REAR_X - 1, REAR_X + WALL + 1, y, z)
    return c + floor_cut()


def floor_cut():
    c = cyl_z(3.0, BOT_Z - 1, BOT_Z + WALL + 1, 0, 0)                        # horn centre screw
    for a in (45, 135, 225, 315):
        c += cyl_z(HORN_HOLE_D / 2, BOT_Z - 1, BOT_Z + WALL + 1,
                   HORN_PCD / 2 * bd.cos(a), HORN_PCD / 2 * bd.sin(a))
    c += cyl_z(CABLE_HOLE_D / 2, BOT_Z - 1, BOT_Z + WALL + 1, 0, 16.0)       # 5 V cable
    return c


def finish(shape, label, color):
    shape.label = label
    shape.color = color
    return shape


@model
def head_front():
    body = (shell_body() - front_cut()) & box(SPLIT_X, BIG, -BIG, BIG, -BIG, BIG)
    return finish(body, "head_front", "#e6e6ea")


@model
def head_rear():
    body = (shell_body() - rear_cut()) & box(-BIG, SPLIT_X, -BIG, BIG, -BIG, BIG)
    return finish(body, "head_rear", "#c9c9d1")


def envelopes():
    d = [
        ("env_display", cyl_x(DISP_PCB_D / 2, FRONT_IN - DISP_T, FRONT_IN, 0, DISP_Z), "#1f6feb"),
        ("env_xiao_stack", box(FRONT_IN - XIAO[0], FRONT_IN, -XIAO[1] / 2, XIAO[1] / 2,
                               XIAO_Z - XIAO[2] / 2, XIAO_Z + XIAO[2] / 2), "#2da44e"),
        ("env_amp", box(10.0, 10.0 + AMP[0], -AMP[1] / 2, AMP[1] / 2, -20 - AMP[2] / 2, -20 + AMP[2] / 2), "#bf8700"),
        ("env_speaker", cyl_x(SPK_D / 2, REAR_X + WALL, REAR_X + WALL + SPK_T, 0, 0), "#8250df"),
        ("env_led_ring", cyl_z(RING_D / 2, TOP_Z - WALL - RING_T, TOP_Z - WALL, -12.0, 0), "#d1242f"),
    ]
    return [finish(s, n, c) for n, s, c in d]


@model
def head_v1():
    return bd.Compound(children=[head_front().shape, head_rear().shape, *envelopes()], label="head_v1")


if __name__ == "__main__":
    head_v1()
