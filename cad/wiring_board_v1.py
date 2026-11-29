"""Lumi bench wiring board v1 (2026-11-15): a printed plate that holds the loose electronics and two 5 V bus rails.
    ~/.local/bin/cadgen +0.8.2 run cad/wiring_board_v1.py            # build, print the checks and the viewer link
    STL=1 ~/.local/bin/cadgen +0.8.2 run cad/wiring_board_v1.py      # also write exports/wiring_board_v1/STL/wiring_board.stl
    uv run --no-project cad/dfm_check_v6.py --root exports/wiring_board_v1

Stand-alone: imports nothing from the head models (they are heavy). Prints flat as modelled, supports off.
Units mm. x along the plate (USB-C socket at x = 0), y across, z up, bed at z = 0.

What is on it:
  - USB-C breakout seat (Adafruit 4090) at the left edge, same hole pattern as on the v6 tray (2 x M2 x 6 into Ø1.7 pilots).
  - Two bus rails: each a channel for one bridged 1 x 10 male pin-header strip (2.54 mm). The strip slides in from the
    left over the flat runway; lips over the plastic body hold it against the pull of the plugs.
  - A grid of Ø4.4 holes on a 10 mm pitch, joined by grooves underneath: a 2.5 mm cable tie goes down one hole, along
    the groove and up the next, so any board, lever connector or cable is tied down flat anywhere on the grid.
"""
import os
from pathlib import Path

import build123d as bd
from cadgen import model

GREY = "#8c959f"

# ---- plate ---------------------------------------------------------------------------------------------------------------
L, W, T = 100.0, 78.0, 4.0
CORNER_R, TOP_CHAMFER = 4.0, 0.6

# ---- tie grid ------------------------------------------------------------------------------------------------------------
PITCH = 10.0
GRID_X0, GRID_NX = 15.0, 8                            # hole columns at x = 15 .. 85
GRID_Y0, GRID_NY = 30.0, 5                            # hole rows at y = 30 .. 70
TIE_HOLE_D = 4.4                                      # a 2.5 x 1.1 mm cable tie passes; wider than the groove crossing (4.24 across
                                                      # its corners), so every hole
                                                      # cuts the groove roofs apart: each roof is one 3.0 x 6.4 mm bridge
GROOVE_W, GROOVE_D = 3.0, 1.6                         # underside grooves under every row and column
GROOVE_OVER = 0.0                                     # the grooves end in the last hole (no blind stub)

# ---- USB-C breakout seat (Adafruit 4090); numbers as in head_v6.usb_posts / head_v4 (vendor STEP) -----------------------
USB_YC = 11.0                                         # centre line of the breakout
USB_X0 = 2.0                                          # PCB front edge (the receptacle's mouth): 2 mm inside the plate edge, so the
                                                      # posts stand fully on the plate; the plug's overmold passes 1.9 mm above the plate
USB_PCB_Z = T + 3.0                                   # PCB underside: 3 mm of air under the board for the solder joints
USB_HOLE_Y, USB_HOLE_BACK = 7.62, 2.54                # two holes 15.24 apart, 2.54 behind the front edge
USB_POST_R, M2_PILOT = 2.6, 1.7

# ---- bus rails for bridged 1 x 10 male pin headers (pitch 2.54, body 2.54 x 2.54, tail 3.0, pin 6.1) --------------------
RAIL_Y = {"gnd": 5.5, "p5v": 16.5}                    # channel centre lines; 11 mm apart so the two cannot be bridged by a plug
RAIL_X0 = 46.0                                        # open end (the strip slides in from the left)
RAIL_SLOT_L = 26.4                                    # 10 pins = 25.4, plus 1.0
RAIL_END_WALL = 2.4
SLOT_W = 3.0                                          # header body 2.54 + 0.46
WALL = 2.5
SLOT_Z0 = T + 0.2                                     # channel floor, 0.2 above the plate so no face is coplanar with it
TAIL_ROOM = 3.6                                       # tails (3.0) and the bridge wire, 0.6 spare
BODY_H = 2.54
LIP_Z0 = SLOT_Z0 + TAIL_ROOM + BODY_H + 0.06          # underside of the lips: the body stops here when a plug is pulled
LIP_OPEN = 1.5                                        # gap between the lips: the 0.64 mm pins pass, the body does not
LIP_LAND = 0.4                                        # vertical tip of each lip (two layers), so it is not a knife edge
LIP_Z1 = LIP_Z0 + (SLOT_W - LIP_OPEN) / 2             # 45 degree lips, so they print without support
RAIL_TOP = LIP_Z1 + LIP_LAND
RAIL_W = SLOT_W + 2 * WALL

# ---- strap in front of the rails: one tie over the two feed wires keeps the strips from sliding back out ------------------
STRAP_X = 40.0
STRAP_Y = (3.5, 18.5)

MARK_D = 0.6                                          # depth of the + and - marks


def box_w(x0, x1, y0, y1, z0, z1):
    return bd.Pos((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2) * bd.Box(abs(x1 - x0), abs(y1 - y0), abs(z1 - z0))


def cyl(r, z0, z1, x, y):
    return bd.Pos(x, y, (z0 + z1) / 2) * bd.Cylinder(r, abs(z1 - z0))


def fuse(parts):
    out = parts[0]
    for p in parts[1:]:
        out = out + p
    return out


def plate():
    sk = bd.Pos(L / 2, W / 2, 0) * bd.RectangleRounded(L, W, CORNER_R)
    p = bd.extrude(sk, T)
    top = p.edges().group_by(bd.Axis.Z)[-1]
    return bd.chamfer(top, TOP_CHAMFER)


def grid_xy():
    return [(GRID_X0 + PITCH * i, GRID_Y0 + PITCH * j) for i in range(GRID_NX) for j in range(GRID_NY)]


def grid_cuts():
    x1, y1 = GRID_X0 + PITCH * (GRID_NX - 1), GRID_Y0 + PITCH * (GRID_NY - 1)
    h = GROOVE_W / 2
    cuts = [cyl(TIE_HOLE_D / 2, -1.0, T + 1.0, x, y) for x, y in grid_xy()]
    for j in range(GRID_NY):                          # grooves along x under every row
        y = GRID_Y0 + PITCH * j
        cuts.append(box_w(GRID_X0 - GROOVE_OVER, x1 + GROOVE_OVER, y - h, y + h, -1.0, GROOVE_D))
    for i in range(GRID_NX):                          # ... and along y under every column
        x = GRID_X0 + PITCH * i
        cuts.append(box_w(x - h, x + h, GRID_Y0 - GROOVE_OVER, y1 + GROOVE_OVER, -1.0, GROOVE_D))
    return cuts


def strap_cuts():
    h = GROOVE_W / 2
    cuts = [cyl(TIE_HOLE_D / 2, -1.0, T + 1.0, STRAP_X, y) for y in STRAP_Y]
    cuts.append(box_w(STRAP_X - h, STRAP_X + h, STRAP_Y[0], STRAP_Y[1], -1.0, GROOVE_D))
    return cuts


def usb_seat():
    out = [cyl(USB_POST_R, T - 0.1, USB_PCB_Z, USB_X0 + USB_HOLE_BACK, USB_YC + sg * USB_HOLE_Y) for sg in (-1, 1)]
    out.append(box_w(USB_X0 + 11.6, USB_X0 + 13.4, USB_YC - 8.0, USB_YC + 8.0, T - 0.1, USB_PCB_Z))      # rest under the PCB's rear edge
    return fuse(out)


def usb_cuts():
    return [cyl(M2_PILOT / 2, 1.2, USB_PCB_Z + 1.0, USB_X0 + USB_HOLE_BACK, USB_YC + sg * USB_HOLE_Y) for sg in (-1, 1)]


def rail(yc):
    """one channel block: floor on the plate, two walls, 45 degree lips over the header body, closed at the far end"""
    x1 = RAIL_X0 + RAIL_SLOT_L + RAIL_END_WALL
    block = box_w(RAIL_X0, x1, yc - RAIL_W / 2, yc + RAIL_W / 2, T - 0.1, RAIL_TOP)
    hs, ho = SLOT_W / 2, LIP_OPEN / 2
    prof = bd.Polygon((-hs, SLOT_Z0), (hs, SLOT_Z0), (hs, LIP_Z0), (ho, LIP_Z1), (ho, RAIL_TOP + 0.5), (-ho, RAIL_TOP + 0.5), (-ho, LIP_Z1), (-hs, LIP_Z0), align=None)
    # the profile is drawn in (y, z); Plane.YZ has x as its normal, so the extrusion runs along the rail
    slot = bd.extrude(bd.Plane(origin=(RAIL_X0 - 1.0, yc, 0), x_dir=(0, 1, 0), z_dir=(1, 0, 0)) * prof, RAIL_SLOT_L + 1.0)
    return block - slot


def marks():
    """+ beside the 5 V rail, - beside the ground rail, sunk into the plate behind the closed ends"""
    x = RAIL_X0 + RAIL_SLOT_L + RAIL_END_WALL + 8.0
    z0 = T - MARK_D
    yp, yg = RAIL_Y["p5v"], RAIL_Y["gnd"]
    return [box_w(x - 3.5, x + 3.5, yp - 0.8, yp + 0.8, z0, T + 1.0), box_w(x - 0.8, x + 0.8, yp - 3.5, yp + 3.5, z0, T + 1.0),
            box_w(x - 3.5, x + 3.5, yg - 0.8, yg + 0.8, z0, T + 1.0)]


def board_body():
    b = plate() + usb_seat() + fuse([rail(y) for y in RAIL_Y.values()])
    b = b - fuse(grid_cuts() + strap_cuts() + usb_cuts() + marks())
    b.label = "wiring_board"
    b.color = GREY
    return b


@model
def wiring_board():
    b = board_body()
    bb = b.bounding_box()
    assert abs(bb.size.X - L) < 0.01 and abs(bb.size.Y - W) < 0.01, bb.size
    assert abs(bb.max.Z - RAIL_TOP) < 0.01 and abs(bb.min.Z) < 0.01, (bb.min.Z, bb.max.Z)
    assert len(b.solids()) == 1, len(b.solids())
    # analytic estimate: plate minus holes and grooves, plus the rails and the seat (within 6 %: chamfer, marks, overlaps)
    holes = (GRID_NX * GRID_NY + 2) * 3.1416 * (TIE_HOLE_D / 2) ** 2 * T
    gx = GRID_NY * (PITCH * (GRID_NX - 1) + 2 * GROOVE_OVER) * GROOVE_W * GROOVE_D
    gy = GRID_NX * (PITCH * (GRID_NY - 1) + 2 * GROOVE_OVER) * GROOVE_W * GROOVE_D
    rails = 2 * ((RAIL_SLOT_L + RAIL_END_WALL) * RAIL_W * (RAIL_TOP - T) - RAIL_SLOT_L * SLOT_W * (LIP_Z0 - SLOT_Z0))
    est = L * W * T - holes - gx - gy + rails + 2 * 3.1416 * USB_POST_R ** 2 * 3.0 + 1.8 * 16.0 * 3.0
    assert abs(b.volume - est) / est < 0.06, (b.volume, est)
    return b


if __name__ == "__main__":
    doc = wiring_board()
    sh = doc.shape
    print(f"volume {sh.volume / 1000:.2f} cm3 (PLA about {sh.volume / 1000 * 1.24:.0f} g solid), rail top z {RAIL_TOP:.2f}, lips from z {LIP_Z0:.2f}", flush=True)
    if os.environ.get("STL"):
        out = Path(__file__).resolve().parent.parent / "exports" / "wiring_board_v1" / "STL"
        out.mkdir(parents=True, exist_ok=True)
        bd.export_stl(sh, str(out / "wiring_board.stl"), tolerance=0.01, angular_tolerance=0.1)
        print("wrote", out / "wiring_board.stl", flush=True)
