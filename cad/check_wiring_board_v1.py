"""Fit check for cad/wiring_board_v1.py (light: one printed part, one vendor model).
    ~/.local/bin/cadgen +0.8.2 run cad/check_wiring_board_v1.py
Checks: the Adafruit 4090 (vendor model) sits on its posts without cutting into the board and its two holes are over the
pilots; a 1 x 10 pin-header strip fits each rail channel, cannot be lifted out, and its pins pass between the lips.
"""
from pathlib import Path

import build123d as bd
from cadgen import read_xbf

import wiring_board_v1 as w

HERE = Path(__file__).resolve().parent


def vol(a, b):
    c = a & b
    return 0.0 if c is None else sum(s.volume for s in c.solids())


if __name__ == "__main__":
    board = w.wiring_board().shape
    ok = True

    def report(name, passed, text):
        global ok
        ok = ok and passed
        print(("PASS  " if passed else "FAIL  ") + name + "  - " + text, flush=True)

    # ---- USB-C breakout: same placement rule as head_v6 (local x across the board, local y towards the rear edge)
    usb = bd.Location(bd.Plane(origin=(w.USB_X0 + 13.97, w.USB_YC - 10.16, w.USB_PCB_Z), x_dir=(0, 1, 0), z_dir=(0, 0, 1))) * read_xbf(HERE / "vendor" / "adafruit_4090.xbf")
    bb = usb.bounding_box()
    report("4090 envelope", abs(bb.min.Z - w.USB_PCB_Z) < 0.05 and bb.min.Y > 0.0 and bb.max.Y < 22.0,
           f"x {bb.min.X:.2f}..{bb.max.X:.2f}, y {bb.min.Y:.2f}..{bb.max.Y:.2f}, z {bb.min.Z:.2f}..{bb.max.Z:.2f}")
    v = sum(vol(board, s) for s in usb.solids())
    report("4090 against the board", v < 0.01, f"overlap {v:.3f} mm3")
    for sg in (-1, 1):   # a Ø1.6 pin through each PCB hole must not touch the vendor PCB
        pin = w.cyl(0.8, w.USB_PCB_Z - 0.5, w.USB_PCB_Z + 2.5, w.USB_X0 + w.USB_HOLE_BACK, w.USB_YC + sg * w.USB_HOLE_Y)
        v = sum(vol(pin, s) for s in usb.solids())
        report(f"4090 hole over pilot ({'+' if sg > 0 else '-'}y)", v < 0.01, f"screw path overlap {v:.3f} mm3")

    # ---- rails: a 10-pin strip (body 25.4 x 2.54 x 2.54, tails 3.0, pins 0.64 square and 6.1 long)
    for name, yc in w.RAIL_Y.items():
        x0 = w.RAIL_X0 + 0.5
        for state, zb in (("down", w.SLOT_Z0 + 3.0), ("up", w.LIP_Z0 - 2.54)):          # zb = underside of the plastic body
            body = w.box_w(x0, x0 + 25.4, yc - 1.27, yc + 1.27, zb, zb + 2.54)
            tails = w.box_w(x0, x0 + 25.4, yc - 0.6, yc + 0.6, zb - 3.0, zb)
            pins = w.box_w(x0, x0 + 25.4, yc - 0.32, yc + 0.32, zb + 2.54, zb + 2.54 + 6.1)
            v = vol(board, body) + vol(board, tails) + vol(board, pins)
            report(f"rail {name}: strip {state}", v < 0.01, f"overlap {v:.3f} mm3, pins stand {zb + 2.54 + 6.1 - w.RAIL_TOP:.2f} mm above the rail")
        lifted = w.box_w(x0, x0 + 25.4, yc - 1.27, yc + 1.27, w.LIP_Z0 + 0.3, w.LIP_Z0 + 0.5)   # the body 0.3 mm above its stop
        v = vol(board, lifted)
        report(f"rail {name}: lips hold the strip", v > 1.0, f"lips overlap a lifted body by {v:.2f} mm3 (must be > 0)")

    print("ALL PASS" if ok else "SOME FAILED", flush=True)
