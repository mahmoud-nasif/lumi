#!/usr/bin/env python3
"""Thinking emote, second round (2026-11-25): the first hand looked creepy (stick fingers, half lids, dash mouth). This one stays in Lumi's
look: round open eyes looking up-left, soft brows, a small round 'hmm' mouth, a little blush and a chubby bunny paw with a pink pad.
Three variants to choose from. PC preview only, nothing is flashed.

    .venv/bin/python face_states_cute.py  ->  ../design/face_states/thinking_v2/ (frames, one GIF loop each, an overview sheet)
"""
import math
import pathlib
import sys

import cv2
import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import face_preview_lumi as L  # noqa: E402
import face_states_preview as P  # noqa: E402
import face_visor_style as V  # noqa: E402

OUT = HERE.parent / "design" / "face_states" / "thinking_v2"
WHITE, BLUE, PINK, GOLD = V.COL["white"], V.COL["blue"], V.COL["pink"], V.COL["gold"]


def paw(img, glow, cx, cy, rot_deg, scale=1.0):
    """Chubby bunny paw, front view: one rounded mitten shape, a big pink pad and three small toe beans in an arc (a paw print, so it cannot
    be mistaken for a tiny face). (cx, cy) = centre."""
    a = math.radians(rot_deg)
    dx, dy = (L.X - cx) / scale, (L.Y - cy) / scale
    u = dx * math.cos(a) + dy * math.sin(a)
    v = -dx * math.sin(a) + dy * math.cos(a)
    shape = L.cover(L.sd_rbox(u, v, 38.0, 34.0, 30.0))
    V.paint(img, shape, WHITE, cx, cy, ext=110)
    pad = L.cover(np.hypot(u / 17.0, (v - 12.0) / 13.0) * 13.0 - 13.0)
    V.paint(img, pad * shape, PINK, cx, cy + 12, ext=40, rim=False)
    for tx, ty in ((-19.0, -8.0), (0.0, -17.0), (19.0, -8.0)):                                  # three toe beans in an arc above the pad
        bean = L.cover(np.hypot(u - tx, v - ty) - 5.6)
        V.paint(img, bean * shape, PINK, cx, cy, ext=30, rim=False)
    glow += shape[..., None] * WHITE[0] * 0.10


def sway(t):
    """The whole face moves while it thinks: a slow side-to-side sway with a small bob, and the eyes scan from up-left over to up-right and back
    (one cycle per loop, so the GIF loops cleanly). Returns face offset (ox, oy) and the gaze (gx, gy)."""
    ox = 7.0 * math.sin(2 * math.pi * t + 0.4)
    oy = 3.0 * math.sin(4 * math.pi * t)
    gx = -3.0 - 9.0 * math.cos(2 * math.pi * t)
    gy = -11.0 + 2.5 * math.sin(4 * math.pi * t + 0.8)
    return ox, oy, gx, gy


def face(img, glow, t=0.0, mouth="o"):
    """Round open eyes scanning up and sideways, soft brows, blush, a small mouth; all of it sways together."""
    ox, oy, gx, gy = sway(t)
    P.eyes_at(img, glow, dx=-6 + ox + 0.5 * gx, dy=-10 + oy + 0.4 * gy, gaze=(gx, gy))
    cl, cr = 240 - V.GAP - 8 + ox, 240 + V.GAP - 8 + ox
    V.stroke(img, glow, (cl - 22, V.EY - 86 + oy), (cl - 2, V.EY - 94 + oy), (cl + 20, V.EY - 90 + oy), 5.2, 5.2, BLUE, cl, V.EY - 90 + oy)        # soft low brow
    V.stroke(img, glow, (cr - 22, V.EY - 98 + oy), (cr, V.EY - 112 + oy), (cr + 22, V.EY - 102 + oy), 5.2, 5.2, BLUE, cr, V.EY - 104 + oy)       # raised brow
    V.blush(img, 128 + ox, 270 + oy, 0.30)
    V.blush(img, 352 + ox, 270 + oy, 0.30)
    if mouth == "o":   # small round 'hmm' ring
        mx, my, r = 222 + ox, V.EY + 70 + oy, 9.0
        outer = L.cover(np.hypot(L.X - mx, L.Y - my) - r)
        ins = np.clip(V.dist_px(outer) - 3.6 + 0.5, 0, 1) * outer
        V.paint(img, np.clip(outer - ins, 0, 1), BLUE, mx, my, ext=30, dm=outer)
        L.over(img, V.rgb(20, 12, 34), ins)
        glow += outer[..., None] * BLUE[0] * 0.4


def dots(img, glow):
    for x, y, r in ((322, 104, 5.5), (346, 88, 7.5), (376, 68, 10.0)):
        m = L.cover(np.hypot(L.X - x, L.Y - y) - r)
        V.paint(img, m, GOLD, x, y, ext=40)
        glow += m[..., None] * GOLD[0] * 0.5


def variant_chin(img, glow, t=0.0):
    """A: the paw pats the chin from below."""
    face(img, glow, t)
    s = math.sin(4 * math.pi * t)      # two pats per loop
    ox, oy = sway(t)[:2]
    paw(img, glow, 236 + 0.7 * ox, 368 + 0.7 * oy - 9 * (0.5 * (1 + s)), -8 + 7 * s)


def variant_cheek(img, glow, t=0.0):
    """B: the paw rests on the cheek and wiggles."""
    face(img, glow, t)
    s = math.sin(4 * math.pi * t)
    ox, oy = sway(t)[:2]
    paw(img, glow, 366 + 0.7 * ox + 2 * s, 322 + 0.7 * oy, 22 + 9 * s, 0.92)


def variant_chin_dots(img, glow, t=0.0):
    """C: like A, with thought dots at the upper right that light up one after another."""
    variant_chin(img, glow, t)
    dots(img, glow)


VARIANTS = [("A paw pats the chin", variant_chin), ("B paw on the cheek", variant_cheek), ("C chin + thought dots", variant_chin_dots)]


def render(fn):
    L.setup(2)
    return V.render(fn)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    cell, pad, head, cols = 330, 10, 30, 3
    sheet = np.full((2 * (cell + pad + head) + pad, cols * (cell + pad) + pad, 3), 22, np.uint8)
    for c, (name, fn) in enumerate(VARIANTS):
        key = name.split()[0]
        loop = [render(lambda i, g, t=k / 12: fn(i, g, t)) for k in range(12)]
        (OUT / f"loop_{key}").mkdir(exist_ok=True)
        for k, g in enumerate(loop):
            cv2.imwrite(str(OUT / f"loop_{key}" / f"{k:02d}.png"), g[..., ::-1])
        for r, idx in enumerate((0, 3)):     # paw at one end and at the other end of the tap
            im = cv2.resize(loop[idx], (cell, cell), interpolation=cv2.INTER_AREA)
            x0, y0 = pad + c * (cell + pad), pad + r * (cell + pad + head)
            cv2.putText(sheet, name + (" (1)" if r == 0 else " (2)"), (x0 + 4, y0 + 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (230, 230, 235), 1, cv2.LINE_AA)
            sheet[y0 + head:y0 + head + cell, x0:x0 + cell] = im
            cv2.imwrite(str(OUT / f"thinking_{key}_{r + 1}.png"), loop[idx][..., ::-1])
    cv2.imwrite(str(OUT / "thinking_v2_options.png"), sheet[..., ::-1])
    print("wrote", OUT / "thinking_v2_options.png")


if __name__ == "__main__":
    main()
