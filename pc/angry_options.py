#!/usr/bin/env python3
"""Four angry faces to choose from (PC preview, nothing is flashed): A the current one, B furious, C grumpy, D glowing slits.
    .venv/bin/python angry_options.py  ->  ../design/face_styles/lumi/angry_options.png
Same glass material and red palette as the board's sprites (face_preview_lumi.py).
"""
import math
import pathlib
import sys

import cv2
import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import face_preview_lumi as L  # noqa: E402

OUT = pathlib.Path(__file__).resolve().parent.parent / "design" / "face_styles" / "lumi" / "angry_options.png"
RED = L.PAL["red"]


def canvas():
    return np.zeros((L.S, L.S, 3), np.float32), np.zeros((L.S, L.S, 3), np.float32)


def rot_coords(cx, cy, deg):
    a = math.radians(deg)
    dx, dy = L.X - cx, L.Y - cy
    return dx * math.cos(a) + dy * math.sin(a), -dx * math.sin(a) + dy * math.cos(a)


def pill(img, glow, cx, cy, a, b, inner, lid_in, lid_out, bloom_scale=1.0):
    P = L.pose(lid_in=lid_in, lid_out=lid_out)
    m = L.eye_mask(L.X, L.Y, "pill", cx, cy, a, b, inner, P)
    L.glossy(img, glow, m, RED[0], RED[1], min(a, b) * 0.95, RED[2], RED[3] * bloom_scale)
    return m


def brow(img, glow, cx, y, rot, half=28, th=4.4):
    dx, dy = half * math.cos(math.radians(rot)), half * math.sin(math.radians(rot))
    m = L.cover(L.sd_segment(L.X, L.Y, cx - dx, y - dy, cx + dx, y + dy) - th)
    L.glossy(img, glow, m, RED[0], RED[1], th, RED[2], RED[3], emit=0.2)


def frown_bar(img, glow, cx, cy, half_w, sag, th):
    xc = np.clip(L.X, cx - half_w, cx + half_w)
    u = (xc - cx) / half_w
    f = cy - sag * (1 - u * u)
    m = L.cover(np.hypot(L.X - xc, L.Y - f) - th)
    L.glossy(img, glow, m, RED[0], RED[1], th, RED[2], RED[3], emit=0.3)


def zigzag(img, glow, cx, cy, half_w, amp, n, th):
    xs = np.linspace(cx - half_w, cx + half_w, n + 1)
    pts = [(x, cy + (amp if i % 2 else -amp)) for i, x in enumerate(xs)]
    d = np.full((L.S, L.S), 1e9, np.float32)
    for p0, p1 in zip(pts[:-1], pts[1:]):
        d = np.minimum(d, L.sd_segment(L.X, L.Y, p0[0], p0[1], p1[0], p1[1]))
    m = L.cover(d - th)
    L.glossy(img, glow, m, RED[0], RED[1], th, RED[2], RED[3], emit=0.3)


def puff(img, cx, cy, s, alpha=0.75):
    m = np.zeros((L.S, L.S), np.float32)
    for dx, dy, r in ((0, 0, 17), (-14, 5, 12), (13, 6, 13), (-4, -11, 12), (8, -10, 11)):
        m = np.maximum(m, np.clip((r * s - np.hypot(L.X - cx - dx * s, L.Y - cy - dy * s)) / 6.0, 0, 1))
    m = np.clip(L.blur(m, 2.0) * 1.25, 0, 1) * alpha
    L.over(img, L.rgb(236, 214, 214), m)


def vein(img, glow, cx, cy, s=1.0):
    """The anime anger mark: four arcs around an empty centre."""
    for k in range(4):
        ang = math.radians(45 + 90 * k)
        ox, oy = cx + math.cos(ang) * 11 * s, cy + math.sin(ang) * 11 * s
        a0 = ang - math.radians(70) - math.pi
        a1 = ang + math.radians(70) - math.pi
        d = L.sd_arc(L.X, L.Y, ox + math.cos(ang) * 8 * s, oy + math.sin(ang) * 8 * s, 15 * s, a0 % (2 * math.pi), a0 % (2 * math.pi) + math.radians(140))
        m = L.cover(d - 3.4 * s)
        L.glossy(img, glow, m, RED[0], RED[1], 3.4 * s, RED[2], RED[3], emit=0.3)


def blush(img, cx, cy, strength=0.55):
    al = np.exp(-(np.hypot(L.X - cx, L.Y - cy) / 30.0) ** 2) * strength
    L.over(img, L.rgb(255, 60, 60), al)


def finish(img, glow, gain=1.0):
    occupied = np.clip(img.max(axis=2) * 2.0, 0, 1)
    bl = (L.blur(glow, 16) * 0.55 + L.blur(glow, 5) * 0.28) * gain
    out = np.clip(img + bl * (1 - occupied)[..., None], 0, 1)
    out = cv2.resize(out, (480, 480), interpolation=cv2.INTER_AREA)
    yy, xx = np.mgrid[0:480, 0:480].astype(np.float32)
    mask = np.clip(240 - np.hypot(xx + 0.5 - 240, yy + 0.5 - 240), 0, 1)[..., None]
    return ((out * mask) * 255 + 0.5).astype(np.uint8)


def option_a():   # what is on the board now
    img, glow = canvas()
    for cx, inner in ((140, +1), (340, -1)):
        pill(img, glow, cx, 208, 44, 56, inner, 40, 2, 1.8)
        brow(img, glow, cx, 208 - 64 - 22 + 10, 20 * -inner)
    frown_bar(img, glow, 240, 342, 46, 10, 11)
    for sx in (-1, 1):
        for k in range(2):
            puff(img, 240 + sx * (90 + 14 * k), 70 - 28 * k, 0.8 + 0.4 * k, 0.6)
    return finish(img, glow, 1.0)


def option_b():   # furious: steep lids, heavy brows, jagged mouth, heat glow, anger mark
    img, glow = canvas()
    yy = L.Y / 480.0
    img += (np.exp(-((L.Y - 0) / 130.0) ** 2) * 0.22)[..., None] * L.rgb(255, 50, 20)      # heat at the top of the head
    for cx, inner in ((140, +1), (340, -1)):
        pill(img, glow, cx, 214, 46, 52, inner, 50, 0, 2.0)
        brow(img, glow, cx, 214 - 56 - 20 + 12, 30 * -inner, half=34, th=6.5)
    zigzag(img, glow, 240, 336, 46, 9, 6, 6.5)
    vein(img, glow, 372, 92, 1.1)
    for sx in (-1, 1):
        puff(img, 240 + sx * 96, 66, 0.9, 0.55)
    return finish(img, glow, 1.1)


def option_c():   # grumpy: heavy flat lids, flushed cheeks, pout, steam and the anger mark
    img, glow = canvas()
    for cx, inner in ((140, +1), (340, -1)):
        pill(img, glow, cx, 214, 46, 62, inner, 36, 36, 1.5)
        brow(img, glow, cx, 214 - 62 - 18 + 14, 12 * -inner, half=30, th=5.0)
        blush(img, cx + (-inner) * -4 + (-inner) * 0 + (0 if inner > 0 else 0) + (-inner) * -46, 300)
    frown_bar(img, glow, 240, 338, 26, 7, 12)
    vein(img, glow, 372, 100, 1.0)
    for sx in (-1, 1):
        puff(img, 240 + sx * 150, 120, 0.7, 0.5)
    return finish(img, glow, 1.0)


def option_d():   # glowing slits: modern, minimal, cold
    img, glow = canvas()
    for cx, inner in ((136, +1), (344, -1)):
        px, py = rot_coords(cx, 214, 14 * inner)
        m = L.cover(L.sd_rbox(px, py, 52, 15, 15))
        L.glossy(img, glow, m, RED[0], RED[1], 14, RED[2], RED[3] * 1.6, emit=0.5)
    m = L.cover(L.sd_rbox(L.X - 240, L.Y - 336, 38, 7, 7))
    L.glossy(img, glow, m, RED[0], RED[1], 7, RED[2], RED[3], emit=0.4)
    return finish(img, glow, 1.6)


def main():
    L.setup(2)
    panels = [("A  now", option_a()), ("B  furious", option_b()), ("C  grumpy", option_c()), ("D  glowing slits", option_d())]
    cell, pad = 380, 12
    sheet = np.full((2 * (cell + pad + 28) + pad, 2 * (cell + pad) + pad, 3), 22, np.uint8)
    for i, (name, im) in enumerate(panels):
        r, c = divmod(i, 2)
        x0, y0 = pad + c * (cell + pad), pad + r * (cell + pad + 28)
        sheet[y0 + 28:y0 + 28 + cell, x0:x0 + cell] = cv2.resize(im, (cell, cell), interpolation=cv2.INTER_AREA)
        cv2.putText(sheet, name, (x0 + 8, y0 + 20), cv2.FONT_HERSHEY_SIMPLEX, 0.62, (225, 225, 230), 1, cv2.LINE_AA)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(OUT), sheet[..., ::-1])
    print("wrote", OUT)


if __name__ == "__main__":
    main()
