#!/usr/bin/env python3
"""Lumi face, round 2: only the face on pure black, every shape lit as glossy glass. PC preview, nothing is flashed.

    .venv/bin/python face_preview_lumi.py stills     -> ../design/face_styles/lumi/sheet.png + one PNG per emotion
    .venv/bin/python face_preview_lumi.py idle       -> ../design/face_styles/lumi/idle.gif (spring-driven idle behaviour)

Design rules: black background, nothing but the face; one glossy "glass" material for eyes, brows, mouth and props;
the mood changes the colour of the glass; motion uses springs (overshoot) so reactions snap and settle.
Units are pixels of the 480 x 480 panel.
"""
import math
import pathlib
import subprocess
import sys

import cv2
import numpy as np

N = 480
OUT = pathlib.Path(__file__).resolve().parent.parent / "design" / "face_styles" / "lumi"
SS = 2
S = N * SS
X = Y = None


def setup(ss):
    global SS, S, X, Y
    SS, S = ss, N * ss
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    X, Y = (xx + 0.5) / ss, (yy + 0.5) / ss


# ---------------------------------------------------------------- helpers
def rgb(r, g, b):
    return np.array([r, g, b], np.float32) / 255.0


def sstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def cover(d):
    return np.clip(0.5 - d * SS, 0.0, 1.0)


def over(img, col, alpha):
    a = alpha[..., None]
    img[:] = img * (1.0 - a) + np.asarray(col, np.float32) * a


def blur(a, sigma):
    return cv2.GaussianBlur(a, (0, 0), sigma * SS)


def sd_rbox(px, py, a, b, r):
    qx, qy = np.abs(px) - a + r, np.abs(py) - b + r
    return np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r


def sd_arc(px, py, cx, cy, R, a0, a1):
    dx, dy = px - cx, py - cy
    r = np.hypot(dx, dy)
    th = (np.arctan2(dy, dx) - a0) % (2 * np.pi) + a0
    e0 = (cx + R * np.cos(a0), cy + R * np.sin(a0))
    e1 = (cx + R * np.cos(a1), cy + R * np.sin(a1))
    d_end = np.minimum(np.hypot(px - e0[0], py - e0[1]), np.hypot(px - e1[0], py - e1[1]))
    return np.where(th <= a1, np.abs(r - R), d_end)


def sd_segment(px, py, x0, y0, x1, y1):
    vx, vy = x1 - x0, y1 - y0
    t = np.clip(((px - x0) * vx + (py - y0) * vy) / (vx * vx + vy * vy + 1e-6), 0, 1)
    return np.hypot(px - (x0 + t * vx), py - (y0 + t * vy))


def spiral_d(px, py, cx, cy, pitch, rot):
    r = np.hypot(px - cx, py - cy)
    th = np.arctan2(py - cy, px - cx) + rot
    return np.abs((r - pitch * th / (2 * np.pi) + pitch / 2) % pitch - pitch / 2)


def poly_mask(pts):
    m = np.zeros((S, S), np.uint8)
    cv2.fillPoly(m, [np.round(np.array(pts, np.float32) * SS).astype(np.int32)], 255, lineType=cv2.LINE_AA)
    return m.astype(np.float32) / 255.0


def star_pts(cx, cy, R, rot=-math.pi / 2, inner=0.45, n=5):
    return [[cx + (R if i % 2 == 0 else R * inner) * math.cos(rot + i * math.pi / n),
             cy + (R if i % 2 == 0 else R * inner) * math.sin(rot + i * math.pi / n)] for i in range(2 * n)]


def heart_pts(cx, cy, k):
    t = np.linspace(0, 2 * math.pi, 120)
    x = 16 * np.sin(t) ** 3
    y = -(13 * np.cos(t) - 5 * np.cos(2 * t) - 2 * np.cos(3 * t) - np.cos(4 * t))
    return np.stack([cx + k * x, cy + k * y + k * 1.2], 1)


LIGHT = np.array([-0.45, -0.60, 0.66], np.float32)
LIGHT /= np.linalg.norm(LIGHT)
HALF = LIGHT + np.array([0, 0, 1], np.float32)
HALF /= np.linalg.norm(HALF)


# ---------------------------------------------------------------- the glass material
def glossy(img, glow, m, top, bot, bevel, rim, bloom, emit=0.35, base=None, spec_gain=1.0):
    """Light any mask as a bevelled piece of glass: diffuse, crescent specular, rim, inner glow. Works on a cropped window."""
    rows, cols = np.flatnonzero(m.max(axis=1) > 0.02), np.flatnonzero(m.max(axis=0) > 0.02)
    if len(rows) == 0:
        return None
    pad = 8 * SS
    y0, y1 = max(rows[0] - pad, 0), min(rows[-1] + pad + 1, S)
    x0, x1 = max(cols[0] - pad, 0), min(cols[-1] + pad + 1, S)
    mm = m[y0:y1, x0:x1]
    Yl = Y[y0:y1, x0:x1]
    dist = cv2.distanceTransform((mm > 0.5).astype(np.uint8), cv2.DIST_L2, 3) / SS
    dist = cv2.GaussianBlur(dist, (0, 0), 1.1 * SS)
    gy, gx = np.gradient(dist)
    gl = np.hypot(gx, gy) + 1e-6
    ox, oy = -gx / gl, -gy / gl
    t = np.clip(dist / bevel, 0, 1)
    s = 1 - t
    nx, ny, nz = ox * s, oy * s, np.sqrt(np.clip(1 - s * s, 0.02, 1))
    diff = np.clip(nx * LIGHT[0] + ny * LIGHT[1] + nz * LIGHT[2], 0, 1)
    spec = np.clip(nx * HALF[0] + ny * HALF[1] + nz * HALF[2], 0, 1)
    ytop, ybot = rows[0] / SS, rows[-1] / SS + 1
    v = np.clip((Yl - ytop) / max(ybot - ytop, 1), 0, 1)[..., None]
    col = (top * (1 - v) + bot * v) if base is None else base[y0:y1, x0:x1]
    out = col * (0.50 + 0.70 * diff)[..., None] + col * (emit * t ** 0.6)[..., None]
    out += ((spec ** 70 * 1.0 + spec ** 12 * 0.16) * spec_gain)[..., None]
    out += ((1 - nz) ** 3 * 0.5)[..., None] * rim
    over_slice = img[y0:y1, x0:x1]
    a = mm[..., None]
    over_slice[:] = over_slice * (1 - a) + np.clip(out, 0, 1.3) * a
    glow[y0:y1, x0:x1] += mm[..., None] * bloom
    return (slice(y0, y1), slice(x0, x1))


# ---------------------------------------------------------------- palettes (top, bottom, rim, bloom)
PAL = {
    "cyan":  (rgb(175, 246, 255), rgb(30, 132, 236), rgb(150, 232, 255), rgb(40, 150, 255)),
    "mint":  (rgb(195, 255, 240), rgb(34, 196, 214), rgb(160, 255, 235), rgb(40, 200, 200)),
    "pink":  (rgb(255, 176, 206), rgb(232, 48, 120), rgb(255, 190, 222), rgb(255, 60, 130)),
    "blue":  (rgb(150, 196, 255), rgb(30, 62, 192), rgb(150, 190, 255), rgb(40, 80, 230)),
    "red":   (rgb(255, 128, 104), rgb(206, 14, 22), rgb(255, 110, 92), rgb(255, 30, 24)),
    "white": (rgb(255, 255, 255), rgb(206, 206, 222), rgb(255, 255, 255), rgb(255, 214, 214)),
    "lilac": (rgb(205, 186, 255), rgb(86, 64, 196), rgb(200, 180, 255), rgb(100, 70, 230)),
    "coral": (rgb(255, 176, 186), rgb(244, 84, 120), rgb(255, 190, 205), rgb(255, 80, 120)),
    "gold":  (rgb(255, 238, 150), rgb(255, 170, 40), rgb(255, 230, 160), rgb(255, 180, 40)),
    "ink":   (rgb(70, 74, 92), rgb(4, 4, 8), rgb(130, 150, 190), rgb(30, 40, 70)),
}


# ---------------------------------------------------------------- pose
def pose(**kw):
    p = dict(a=46, b=68, gap=100, dy=0, lid_in=0, lid_out=0, kindL="pill", kindR="pill", pal="cyan",
             mouth_curve=0.35, mouth_open=0.0, mouth_w=34, brow_dy=0, brow_rot=0, brow_a=0.0,
             cheek=0.0, tilt=0.0, gx=0.0, gy=0.0, blink=0.0, sparkle=0.0, sweep=-1.0,
             spiral=False, stars=False, tear=False, zzz=False, tongue=False, shades=False, spin=0.0, bigL=0.0)
    p.update(kw)
    return p


STILLS = {
    "neutral":   pose(brow_a=0.0),
    "happy":     pose(kindL="arch", kindR="arch", pal="mint", mouth_curve=1.0, mouth_w=44, cheek=0.85, sparkle=1.0, dy=-4),
    "love":      pose(kindL="heart", kindR="heart", pal="pink", mouth_curve=0.9, mouth_w=36, cheek=1.0, sparkle=1.0),
    "surprised": pose(a=48, b=76, gap=104, dy=-6, mouth_curve=0.0, mouth_open=0.8, mouth_w=22, brow_dy=-14, brow_a=1.0, cheek=0.2),
    "sad":       pose(pal="blue", lid_out=34, dy=10, mouth_curve=-0.8, mouth_w=30, brow_rot=-16, brow_dy=4, brow_a=1.0, tear=True, gy=0.25),
    "angry":     pose(pal="red", a=44, b=56, lid_in=40, lid_out=2, dy=4, mouth_curve=-0.5, mouth_w=30, brow_rot=20, brow_dy=10, brow_a=1.0),
    "sleepy":    pose(pal="lilac", lid_in=48, lid_out=48, dy=10, mouth_curve=0.1, mouth_w=26, zzz=True, cheek=0.3, gy=0.2),
    "dizzy":     pose(spiral=True, stars=True, tongue=True, mouth_curve=-0.25, mouth_w=40, cheek=0.5),
    "wink":      pose(kindR="arch", pal="mint", mouth_curve=0.9, mouth_w=40, cheek=0.6, sparkle=0.8, tilt=-5.0, brow_dy=-6),
    "cool":      pose(shades=True, mouth_curve=0.6, mouth_w=34),
}


# ---------------------------------------------------------------- shapes
def eye_mask(px, py, kind, cx, cy, a, b, inner, P):
    if kind == "arch":
        return cover(sd_arc(px, py, cx, cy + b * 0.42, a * 0.98, math.pi + 0.30, 2 * math.pi - 0.30) - 9.5)
    d = sd_rbox(px - cx, py - cy, a, b, min(a, b) * 0.97)
    if P["lid_in"] or P["lid_out"]:
        t = np.clip(((px - cx) * inner + a) / (2 * a), 0, 1)
        lid = -b + P["lid_out"] + (P["lid_in"] - P["lid_out"]) * t - (py - cy)
        k = 34.0                                           # rounded corner where the lid meets the eye
        h = np.maximum(k - np.abs(d - lid), 0) / k
        d = np.maximum(d, lid) + h * h * k * 0.25
    return cover(d)


def render(P):
    img = np.zeros((S, S, 3), np.float32)
    glow = np.zeros((S, S, 3), np.float32)
    top, bot, rim, bloom = PAL[P["pal"]]
    ang = math.radians(P["tilt"])
    c, s_ = math.cos(ang), math.sin(ang)
    PX = (X - 240) * c + (Y - 240) * s_ + 240
    PY = -(X - 240) * s_ + (Y - 240) * c + 240
    gx, gy = P["gx"], P["gy"]
    ey = 204 + P["dy"] + gy * 14
    blink = P["blink"]
    # foreshortening: the far eye narrows when the face looks to the side (a depth cue)
    aL = P["a"] * (1 + 0.07 * gx) * (1 + 0.10 * blink) * (1 + 0.16 * P["bigL"])
    aR = P["a"] * (1 - 0.10 * gx) * (1 + 0.10 * blink)
    bL = P["b"] * (1 - 0.93 * blink) * (1 + 0.16 * P["bigL"])
    bR = P["b"] * (1 - 0.93 * blink)
    eyes = [(240 - P["gap"] + gx * 20, aL, bL, +1, P["kindL"]), (240 + P["gap"] + gx * 20, aR, bR, -1, P["kindR"])]

    if P["shades"]:
        return render_shades(P, img, glow)

    # cheeks sit behind everything (parallax: they move less than the eyes)
    if P["cheek"] > 0.02:
        for sx in (-1, 1):
            ccx, ccy = 240 + sx * (P["gap"] + 50) + gx * 8, 300 + gy * 5
            al = np.exp(-(np.hypot(X - ccx, Y - ccy) / 30.0) ** 2) * P["cheek"] * 0.62
            over(img, rgb(255, 118, 158), al)

    # eyes
    eye_masks = []
    for cx, a, b, inner, kind in eyes:
        if kind == "heart":
            m = poly_mask(heart_pts(cx, ey + 2, 3.0 * (1 + 0.10 * (1 - 0.0))))
            glossy(img, glow, m, PAL["pink"][0], PAL["pink"][1], 20, PAL["pink"][2], PAL["pink"][3])
            eye_masks.append(m)
            continue
        m = eye_mask(PX, PY, kind, cx, ey, a, b, inner, P)
        base = None
        if P["spiral"] and kind == "pill":
            sd = spiral_d(PX, PY, cx, ey, 15.0, 0.0 if inner > 0 else 1.2)
            tt = sstep(3.0, 5.5, sd)[..., None]
            base = rgb(10, 36, 120)[None, None, :] * (1 - tt) + top[None, None, :] * tt
        glossy(img, glow, m, top, bot, min(a, b) * 0.95 if kind == "pill" else 9.0, rim, bloom, base=base)
        eye_masks.append(m)

    # glint sweep (polished glass catching light)
    if P["sweep"] >= 0:
        for m, (cx, a, b, inner, kind) in zip(eye_masks, eyes):
            band = sstep(16, 0, np.abs((X + Y * 0.7) - (P["sweep"] * 900 - 200)))
            img += (m * band * 0.55)[..., None]

    # brows: thin glass capsules, parallax x1.4
    if P["brow_a"] > 0.02:
        for cx, a, b, inner, kind in eyes:
            bx = cx + gx * 8
            by = ey - 64 - 22 + P["brow_dy"] - gy * 4
            r = math.radians(P["brow_rot"]) * (-inner)
            dx, dy = 28 * math.cos(r), 28 * math.sin(r)
            m = cover(sd_segment(X, Y, bx - dx, by - dy, bx + dx, by + dy) - 4.2) * P["brow_a"]
            glossy(img, glow, m, top, bot, 4.2, rim, bloom, emit=0.2)

    # mouth: glass tube
    mx, my = 240 + gx * 7, 332 + gy * 6
    mw = P["mouth_w"]
    if P["mouth_open"] > 0.04:
        o = P["mouth_open"]
        rx, ry = mw * (0.55 + 0.2 * (1 - o)) + 4, 7 + o * 34
        cyo = my + ry * 0.45
        d = np.hypot((X - mx) / rx, (Y - cyo) / ry) - 1
        m = np.clip(0.5 - d * min(rx, ry) * SS, 0, 1)
        over(img, rgb(50, 8, 28) * (0.6 + 0.4 * sstep(1, -0.6, (Y - cyo) / ry))[..., None], m)
        td = np.hypot((X - mx) / (rx * 0.62), (Y - cyo - ry * 0.55) / (ry * 0.5)) - 1
        tm = np.clip(0.5 - td * min(rx * 0.62, ry * 0.5) * SS, 0, 1) * m
        glossy(img, glow, np.clip(cover(np.abs(d) * min(rx, ry) - 2.2), 0, 1) * 0.0 + m * 0.0, *PAL["coral"][:2], 3, PAL["coral"][2], PAL["coral"][3]) if False else None
        ring = np.clip(0.5 - (np.abs(d) * min(rx, ry) - 3.4) * SS, 0, 1)
        glossy(img, glow, ring, PAL["coral"][0], PAL["coral"][1], 3.4, PAL["coral"][2], PAL["coral"][3], emit=0.1)
    else:
        xc = np.clip(PX, mx - mw, mx + mw)
        u = (xc - mx) / mw
        if P["tongue"]:
            f = my + 7 * np.sin(u * 7.0)
        else:
            f = my + P["mouth_curve"] * 24 * (1 - u * u)
        m = cover(np.hypot(PX - xc, PY - f) - 3.8)
        if P["tongue"]:
            tm = cover(sd_rbox(PX - (mx + 14), PY - (my + 24), 15, 22, 14))
            glossy(img, glow, tm, PAL["coral"][0], PAL["coral"][1], 12, PAL["coral"][2], PAL["coral"][3], emit=0.2)
        glossy(img, glow, m, PAL["coral"][0], PAL["coral"][1], 3.8, PAL["coral"][2], PAL["coral"][3], emit=0.25)

    # props
    if P["tear"]:
        tx, ty = 240 - P["gap"] - 18, ey + P["b"] + 28
        circ = cover(np.hypot(X - tx, Y - ty) - 11)
        tip = poly_mask([[tx - 9.5, ty - 4], [tx + 9.5, ty - 4], [tx, ty - 26]])
        glossy(img, glow, np.maximum(circ, tip), rgb(210, 235, 255), rgb(70, 140, 255), 9, rgb(200, 230, 255), rgb(60, 130, 255), emit=0.25)
    if P["stars"]:
        for k, (an, R) in enumerate(((0.3, 24), (2.4, 19), (4.5, 22))):
            an = an + P["spin"]
            sx_, sy_ = 240 + 112 * math.cos(an), 94 + 22 * math.sin(an)
            size = R * (1 + 0.25 * math.sin(an))
            glossy(img, glow, poly_mask(star_pts(sx_, sy_, size)), PAL["gold"][0], PAL["gold"][1], size * 0.4, PAL["gold"][2], PAL["gold"][3], emit=0.3)
    if P["zzz"]:
        for k, (zx, zy, zs) in enumerate(((326, 132, 9), (364, 98, 13), (410, 56, 18))):
            pts = [(zx - zs, zy - zs), (zx + zs, zy - zs), (zx - zs, zy + zs), (zx + zs, zy + zs)]
            d = np.minimum(np.minimum(sd_segment(X, Y, *pts[0], *pts[1]), sd_segment(X, Y, *pts[1], *pts[2])), sd_segment(X, Y, *pts[2], *pts[3]))
            glossy(img, glow, cover(d - 3.0), top, bot, 3.0, rim, bloom, emit=0.3)
    if P["sparkle"] > 0.02:
        for cx, a, b, inner, kind in eyes:
            sx_, sy_ = cx + 36, ey - 54
            sz = 15 * P["sparkle"]
            m = poly_mask([[sx_, sy_ - sz], [sx_ + sz * 0.17, sy_ - sz * 0.17], [sx_ + sz, sy_], [sx_ + sz * 0.17, sy_ + sz * 0.17],
                           [sx_, sy_ + sz], [sx_ - sz * 0.17, sy_ + sz * 0.17], [sx_ - sz, sy_], [sx_ - sz * 0.17, sy_ - sz * 0.17]])
            img += (m * 0.95)[..., None]
            glow += (blur(m, 3))[..., None] * rgb(200, 240, 255) * 0.8

    return finish(img, glow)


def render_shades(P, img, glow):
    ey = 204
    for sx in (-1, 1):
        cx = 240 + sx * 100
        m = cover(sd_rbox(X - cx, Y - ey, 64, 44, 24))
        glossy(img, glow, m, PAL["ink"][0], PAL["ink"][1], 16, PAL["ink"][2], PAL["ink"][3], emit=0.0, spec_gain=0.9)
        band = sstep(9, 0, np.abs((X - cx) * 0.8 + (Y - ey) + 40))
        img += (m * band * 0.55)[..., None]
    bridge = cover(sd_segment(X, Y, 240 - 36, ey - 12, 240 + 36, ey - 12) - 5)
    glossy(img, glow, bridge, PAL["ink"][0], PAL["ink"][1], 5, PAL["ink"][2], PAL["ink"][3], emit=0.0)
    mx, my, mw = 240, 330, P["mouth_w"]
    xc = np.clip(X, mx - mw, mx + mw)
    u = (xc - mx) / mw
    f = my + P["mouth_curve"] * 24 * (1 - u * u)
    glossy(img, glow, cover(np.hypot(X - xc, Y - f) - 3.8), PAL["coral"][0], PAL["coral"][1], 3.8, PAL["coral"][2], PAL["coral"][3], emit=0.25)
    return finish(img, glow, bloom_gain=0.5)


def finish(img, glow, bloom_gain=1.0):
    occupied = np.clip(img.max(axis=2) * 2.0, 0, 1)
    bl = (blur(glow, 16) * 0.55 + blur(glow, 5) * 0.28) * bloom_gain
    img = img + bl * (1 - occupied)[..., None]
    out = np.clip(img, 0, 1)
    if SS != 1:
        out = cv2.resize(out, (N, N), interpolation=cv2.INTER_AREA)
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float32)
    mask = np.clip(N / 2 - np.hypot(xx + 0.5 - N / 2, yy + 0.5 - N / 2), 0, 1)[..., None]
    return ((out * mask) * 255 + 0.5).astype(np.uint8)


# ---------------------------------------------------------------- idle animation (springs)
class Spring:
    def __init__(self, x=0.0, w=24.0, z=0.55):
        self.x, self.v, self.t, self.w, self.z = x, 0.0, x, w, z

    def step(self, dt):
        for _ in range(4):
            h = dt / 4
            acc = self.w * self.w * (self.t - self.x) - 2 * self.z * self.w * self.v
            self.v += acc * h
            self.x += self.v * h


NUM = ["a", "b", "gap", "dy", "lid_in", "lid_out", "mouth_curve", "mouth_open", "mouth_w", "brow_dy", "brow_rot", "brow_a", "cheek", "tilt", "bigL", "sparkle"]


def blink_env(t, t0, close=0.055, hold=0.02, opn=0.085):
    u = t - t0
    if u < 0 or u > close + hold + opn:
        return 0.0
    if u < close:
        return u / close
    if u < close + hold:
        return 1.0
    return 1 - (u - close - hold) / opn


def idle_frames(fps=20, seconds=7.2):
    gxs, gys = Spring(0, 36, 0.42), Spring(0, 36, 0.42)         # snappy gaze, overshoots
    sp = {k: Spring(STILLS["neutral"][k], 26 if k not in ("tilt", "cheek", "sparkle") else 18, 0.5) for k in NUM}
    base = dict(STILLS["neutral"])
    # (time, action)
    script = [
        (0.70, ("gaze", 0.65, -0.10)),
        (1.30, ("blink",)),
        (1.75, ("gaze", -0.60, -0.28)),
        (2.40, ("pose", dict(bigL=1.0, brow_a=0.9, brow_dy=-10, brow_rot=-10, tilt=6.0, mouth_curve=0.1, mouth_w=22), "cyan")),
        (2.45, ("gaze", 0.25, 0.0)),
        (3.30, ("pose", dict(bigL=0.0, brow_a=0.0, brow_dy=0, brow_rot=0, tilt=0.0, mouth_curve=0.35, mouth_w=34), "cyan")),
        (3.55, ("blink",)),
        (3.75, ("blink",)),
        (4.15, ("blinkswitch", "arch", "arch", "mint", dict(mouth_curve=1.0, mouth_w=44, cheek=0.85, dy=-4))),
        (4.40, ("sparkle", 1.0)),
        (4.90, ("sweep",)),
        (5.35, ("blinkswitch", "pill", "arch", "mint", dict(mouth_curve=0.9, mouth_w=40, cheek=0.5, dy=0, tilt=-5.0, brow_a=0.8, brow_dy=-6))),
        (6.05, ("blinkswitch", "pill", "pill", "cyan", dict(mouth_curve=0.35, mouth_w=34, cheek=0.0, tilt=0.0, brow_a=0.0, brow_dy=0, sparkle=0.0))),
        (6.20, ("gaze", 0.0, 0.0)),
    ]
    kinds, pal = ["pill", "pill"], "cyan"
    blinks, switches = [-9.0], []
    sweep_t0 = None
    wake = 0.0
    frames = []
    for i in range(int(fps * seconds)):
        t = i / fps
        dt = 1 / fps
        for te, act in script:
            if te <= t < te + dt:
                if act[0] == "gaze":
                    gxs.t, gys.t = act[1], act[2]
                elif act[0] == "blink":
                    blinks.append(t)
                elif act[0] == "pose":
                    for k, v in act[1].items():
                        sp[k].t = v
                elif act[0] == "sparkle":
                    sp["sparkle"].t = 1.0
                elif act[0] == "sweep":
                    sweep_t0 = t
                elif act[0] == "blinkswitch":
                    blinks.append(t)
                    switches.append((t + 0.06, act[1], act[2], act[3]))
                    for k, v in act[4].items():
                        sp[k].t = v
        for sw in switches[:]:
            if t >= sw[0]:
                kinds, pal = [sw[1], sw[2]], sw[3]
                if sw[1] == "pill" and sw[2] == "pill":
                    sp["sparkle"].t = 0.0
                switches.remove(sw)
        gxs.step(dt)
        gys.step(dt)
        for k in NUM:
            sp[k].step(dt)
        P = pose(kindL=kinds[0], kindR=kinds[1], pal=pal, gx=gxs.x, gy=gys.x)
        for k in NUM:
            P[k] = sp[k].x
        P["blink"] = max(blink_env(t, tb) for tb in blinks)
        if t < 0.35:   # wake up: eyes open with overshoot
            P["blink"] = max(P["blink"], 1 - sstep(0.0, 0.35, t))
        if sweep_t0 is not None and 0 <= t - sweep_t0 < 0.55:
            P["sweep"] = (t - sweep_t0) / 0.55
        P["brow_a"] = float(np.clip(P["brow_a"], 0, 1))
        P["sparkle"] = float(np.clip(P["sparkle"], 0, 1.3))
        frames.append(P)
    return frames


# ---------------------------------------------------------------- outputs
def make_sheet(images, names, cols=5, cell=300, pad=12):
    rows = (len(names) + cols - 1) // cols
    W, H = cols * (cell + pad) + pad, rows * (cell + pad + 28) + pad
    sheet = np.zeros((H, W, 3), np.uint8)
    sheet[:] = 22
    for i, n in enumerate(names):
        r, c = divmod(i, cols)
        x0, y0 = pad + c * (cell + pad), pad + r * (cell + pad + 28)
        sheet[y0 + 28:y0 + 28 + cell, x0:x0 + cell] = cv2.resize(images[n], (cell, cell), interpolation=cv2.INTER_AREA)
        cv2.putText(sheet, n, (x0 + 8, y0 + 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (225, 225, 230), 1, cv2.LINE_AA)
    return sheet


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "stills"
    OUT.mkdir(parents=True, exist_ok=True)
    if mode == "stills":
        setup(2)
        imgs = {}
        for n, P in STILLS.items():
            imgs[n] = render(P)
            cv2.imwrite(str(OUT / f"{n}.png"), imgs[n][..., ::-1])
            print("rendered", n, flush=True)
        sh = make_sheet(imgs, list(STILLS))
        cv2.imwrite(str(OUT / "sheet.png"), sh[..., ::-1])
        print("wrote", OUT / "sheet.png")
    else:
        setup(1)
        fps = 20
        frames = idle_frames(fps)
        tmp = OUT / "frames"
        tmp.mkdir(exist_ok=True)
        for old in tmp.glob("*.png"):
            old.unlink()
        for i, P in enumerate(frames):
            im = cv2.resize(render(P), (320, 320), interpolation=cv2.INTER_AREA)
            cv2.imwrite(str(tmp / f"f{i:04d}.png"), im[..., ::-1])
            if i % 20 == 0:
                print("frame", i, "/", len(frames), flush=True)
        gif = OUT / "idle.gif"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", str(tmp / "f%04d.png"), "-vf",
                        "split[a][b];[a]palettegen=max_colors=128:stats_mode=full[p];[b][p]paletteuse=dither=none", "-loop", "0", str(gif)], check=True)
        for old in tmp.glob("*.png"):
            old.unlink()
        tmp.rmdir()
        print("wrote", gif, gif.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
