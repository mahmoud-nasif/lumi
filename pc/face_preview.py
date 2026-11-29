#!/usr/bin/env python3
"""Stills of three face styles for the round 480 x 480 display, rendered on the PC (nothing is flashed).

    .venv/bin/python face_preview.py              -> ../design/face_styles/*.png and a contact sheet
    .venv/bin/python face_preview.py --styles a   -> only style A

A  glossy gem eyes on a dark vignette (lit domes, specular, bloom, tube mouth)
B  fur-mask bunny face (fur sphere, muzzle, nose, sockets, lids with thickness, brows, glass reflection)
C  neon line art on a perspective grid (glow, scanlines)
All rendering is vectorised numpy at 2x supersampling. Units are pixels of the 480 x 480 panel.
"""
import argparse
import pathlib

import cv2
import numpy as np

N = 480
SS = 2
S = N * SS
OUT = pathlib.Path(__file__).resolve().parent.parent / "design" / "face_styles"
EMOS = ["neutral", "happy", "surprised", "sad", "dizzy"]

Y, X = np.mgrid[0:S, 0:S].astype(np.float32)
X = (X + 0.5) / SS
Y = (Y + 0.5) / SS


# ---------------------------------------------------------------- helpers
def rgb(r, g, b):
    return np.array([r, g, b], np.float32) / 255.0


def sstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def cover(d):
    """Anti-aliased coverage from a signed distance in panel pixels."""
    return np.clip(0.5 - d * SS, 0.0, 1.0)


def over(img, col, alpha):
    a = alpha[..., None]
    img[:] = img * (1.0 - a) + np.asarray(col, np.float32) * a


def blur(a, sigma):
    return cv2.GaussianBlur(a, (0, 0), sigma * SS)


def sd_rbox(px, py, a, b, r):
    qx = np.abs(px) - a + r
    qy = np.abs(py) - b + r
    return np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r


def sd_ellipse(px, py, a, b):
    return (np.hypot(px / a, py / b) - 1.0) * min(a, b)


def sd_arc(px, py, cx, cy, R, a0, a1):
    dx, dy = px - cx, py - cy
    r = np.hypot(dx, dy)
    th = (np.arctan2(dy, dx) - a0) % (2 * np.pi) + a0
    d_ring = np.abs(r - R)
    e0 = (cx + R * np.cos(a0), cy + R * np.sin(a0))
    e1 = (cx + R * np.cos(a1), cy + R * np.sin(a1))
    d_end = np.minimum(np.hypot(px - e0[0], py - e0[1]), np.hypot(px - e1[0], py - e1[1]))
    return np.where(th <= a1, d_ring, d_end)


def sd_segment(px, py, x0, y0, x1, y1):
    vx, vy = x1 - x0, y1 - y0
    t = np.clip(((px - x0) * vx + (py - y0) * vy) / (vx * vx + vy * vy), 0, 1)
    return np.hypot(px - (x0 + t * vx), py - (y0 + t * vy))


def spiral_d(px, py, cx, cy, pitch, rot):
    dx, dy = px - cx, py - cy
    r = np.hypot(dx, dy)
    th = np.arctan2(dy, dx) + rot
    ph = r - pitch * th / (2 * np.pi)
    return np.abs((ph + pitch / 2) % pitch - pitch / 2)


def norm3(nx, ny, nz):
    l = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-6
    return nx / l, ny / l, nz / l


LIGHT = np.array([-0.45, -0.60, 0.66], np.float32)
LIGHT /= np.linalg.norm(LIGHT)
HALF = LIGHT + np.array([0, 0, 1], np.float32)
HALF /= np.linalg.norm(HALF)


def lit(nx, ny, nz):
    nx, ny, nz = norm3(nx, ny, nz)
    diff = np.clip(nx * LIGHT[0] + ny * LIGHT[1] + nz * LIGHT[2], 0, 1)
    spec = np.clip(nx * HALF[0] + ny * HALF[1] + nz * HALF[2], 0, 1)
    return diff, spec, nz


def star_mask(cx, cy, R, rot=-np.pi / 2):
    pts = []
    for i in range(10):
        rr = R if i % 2 == 0 else R * 0.45
        ang = rot + i * np.pi / 5
        pts.append([(cx + rr * np.cos(ang)) * SS, (cy + rr * np.sin(ang)) * SS])
    m = np.zeros((S, S), np.uint8)
    cv2.fillPoly(m, [np.round(np.array(pts)).astype(np.int32)], 255, lineType=cv2.LINE_AA)
    return m.astype(np.float32) / 255.0


def star_outline(cx, cy, R, th, rot=-np.pi / 2):
    pts = []
    for i in range(10):
        rr = R if i % 2 == 0 else R * 0.45
        ang = rot + i * np.pi / 5
        pts.append([(cx + rr * np.cos(ang)) * SS, (cy + rr * np.sin(ang)) * SS])
    m = np.zeros((S, S), np.uint8)
    cv2.polylines(m, [np.round(np.array(pts)).astype(np.int32)], True, 255, int(th * SS), lineType=cv2.LINE_AA)
    return m.astype(np.float32) / 255.0


def finish(img, glass=True):
    """Downsample, clip to the round glass."""
    out = np.clip(img, 0, 1)
    out = cv2.resize(out, (N, N), interpolation=cv2.INTER_AREA)
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float32)
    r = np.hypot(xx + 0.5 - N / 2, yy + 0.5 - N / 2)
    mask = np.clip(N / 2 - r, 0, 1)[..., None]
    out = out * mask
    return (out * 255 + 0.5).astype(np.uint8)


# ---------------------------------------------------------------- eye shape shared by A and C
def eye_sdf(cx, cy, a, b, inner, lid_in, lid_out, low, rf=0.86):
    px, py = X - cx, Y - cy
    d = sd_rbox(px, py, a, b, min(a, b) * rf)
    if lid_in or lid_out:
        t = np.clip((px * inner + a) / (2 * a), 0, 1)
        yl = -b + lid_out + (lid_in - lid_out) * t
        d = np.maximum(d, yl - py)
    if low > 0:
        u = np.clip(px / a, -1, 1)
        yw = b - low * 2 * b * np.sqrt(np.maximum(0, 1 - u * u))
        d = np.maximum(d, py - yw)
    return d


# ================================================================ STYLE A: glossy gems on dark
A = {
    #            a   b  gap  dy  lidIn lidOut low  mw curve open cheek
    "neutral":   (52, 70, 100, 0,  0,    0,   0.0, 38, 0.45, 0.0, 0.50),
    "happy":     (52, 64, 100, 2,  0,    0,   0.55, 46, 1.00, 0.0, 0.95),
    "surprised": (58, 84, 104, -6, 0,    0,   0.0, 30, 0.0, 0.75, 0.30),
    "sad":       (50, 66, 100, 12, 0,    40,  0.0, 34, -0.70, 0.0, 0.15),
    "dizzy":     (56, 66, 104, 0,  0,    0,   0.0, 40, -0.25, 0.30, 0.60),
}


def render_a(emo):
    a, b, gap, dy, lid_in, lid_out, low, mw, curve, opn, cheek = A[emo]
    dizzy = emo == "dizzy"
    r0 = np.hypot(X - 240, Y - 262)
    img = np.zeros((S, S, 3), np.float32)
    img[:] = rgb(20, 26, 48) * (1 - sstep(30, 330, r0))[..., None] + rgb(3, 4, 10) * sstep(30, 330, r0)[..., None]

    ey = 205 + dy
    eyes = [(240 - gap, ey, +1, 0.0 if not dizzy else -6), (240 + gap, ey, -1, 0.0 if not dizzy else 8)]
    gem_dark, gem_light = rgb(24, 96, 214), rgb(150, 236, 255)

    # bloom first, gems on top
    emit = np.zeros((S, S, 3), np.float32)
    masks = []
    for cx, cy, inner, off in eyes:
        d = eye_sdf(cx, cy + off, a, b, inner, lid_in, lid_out, low)
        m = cover(d)
        masks.append(m)
        emit += m[..., None] * rgb(60, 170, 255)
    # mouth emit later; cheeks
    img += blur(emit, 18) * 0.55 + blur(emit, 6) * 0.30

    # cheeks: soft rubber blobs
    for sx in (-1, 1):
        ccx, ccy = 240 + sx * (gap + 52), 300
        rr = np.hypot(X - ccx, Y - ccy)
        al = np.exp(-(rr / 38.0) ** 2) * cheek * 0.75
        over(img, rgb(255, 110, 160), al)
        gl = np.exp(-(np.hypot(X - ccx + 10, Y - ccy + 12) / 6.0) ** 2) * cheek * 0.5
        over(img, rgb(255, 235, 245), gl)

    # gems
    for (cx, cy, inner, off), m in zip(eyes, masks):
        cy = cy + off
        px, py = X - cx, Y - cy
        u, v = px / a, py / b
        nz = np.sqrt(np.clip(1 - 0.72 * (u * u + v * v), 0.05, 1))
        diff, spec, nzn = lit(u * 0.88, v * 0.88, nz)
        if dizzy:
            s = spiral_d(X, Y, cx, cy, 15.0, 0.0 if inner > 0 else 1.2)
            t = sstep(3.0, 5.5, s)
            base = rgb(8, 30, 110)[None, None, :] * (1 - t[..., None]) + gem_light[None, None, :] * t[..., None]
        else:
            base = gem_dark[None, None, :] * (1 - sstep(-0.9, 0.9, v)[..., None] * 0.0) + 0
            base = np.broadcast_to(base, (S, S, 3))
        col = base * (0.40 + 0.85 * diff)[..., None] if dizzy else (gem_dark + (gem_light - gem_dark) * (diff ** 0.8)[..., None])
        col = col + rgb(25, 40, 50)[None, None, :] * sstep(-0.2, 1.0, v)[..., None] * 0.5
        col = col + (spec ** 80 * 0.9)[..., None]
        col = col + ((1 - nzn) ** 3)[..., None] * rgb(140, 215, 255) * 0.6
        # window reflection + small glint (in eye uv space)
        wd = sd_rbox(u + 0.36, v + 0.45, 0.27, 0.13, 0.10)
        col = col + (sstep(0.06, -0.03, wd) * 0.80)[..., None]
        gd = np.hypot(u - 0.40, v - 0.52) - 0.10
        col = col + (sstep(0.03, -0.03, gd) * 0.80)[..., None]
        # lid shadow
        if lid_in or lid_out:
            t = np.clip((px * inner + a) / (2 * a), 0, 1)
            yl = -b + lid_out + (lid_in - lid_out) * t
            col = col * (0.50 + 0.50 * sstep(0, 26, py - yl))[..., None]
        over(img, np.clip(col, 0, 1.4), m)

    # mouth
    mx, my = 240, 335
    uu = (X - mx) / mw
    amp = curve * 26.0
    f = my + amp * (1 - uu * uu)
    slope = -2 * amp * uu / mw
    if dizzy:
        mw = 46
        uu = (X - mx) / mw
        f = my + 7.0 * np.sin(uu * 7.0)
        slope = 7.0 * 7.0 * np.cos(uu * 7.0) / mw
        opn = 0.0
        tx, tyc = mx + 14, my + 26
        td = sd_rbox(X - tx, Y - tyc, 17, 24, 15)
        tm = cover(td)
        diff, spec, _ = lit((X - tx) / 17 * 0.8, (Y - tyc) / 24 * 0.8, np.full_like(X, 0.6))
        over(img, rgb(255, 120, 150) * (0.55 + 0.7 * diff)[..., None] + (spec ** 30 * 0.5)[..., None], tm)
        over(img, rgb(190, 60, 100), cover(np.abs(X - tx) - 1.3) * tm * 0.8 * (Y > tyc - 4))
    invs = 1 / np.sqrt(1 + slope * slope)
    th = 9.0
    if opn < 0.04:
        sg = (Y - f) * invs / (th / 2)
        inside = (np.abs(sg) < 1) & (np.abs(uu) <= 1.0)
        nzm = np.sqrt(np.clip(1 - sg * sg, 0, 1))
        diff, spec, nzn = lit(np.zeros_like(sg), sg, nzm)
        col = rgb(255, 100, 150) * (0.45 + 0.85 * diff)[..., None] + (spec ** 60 * 0.7)[..., None]
        mm = cover((np.abs(Y - f) * invs - th / 2)) * (np.abs(uu) <= 1.0)
        over(img, np.clip(col, 0, 1.3), mm.astype(np.float32))
    else:
        rx, ry = mw * (0.55 + 0.2 * (1 - opn)), 6 + opn * 34
        cyo = my + ry * 0.5
        d = sd_ellipse(X - mx, Y - cyo, rx, ry)
        m = cover(d)
        px, py = (X - mx) / rx, (Y - cyo) / ry
        shade = 0.55 + 0.45 * sstep(1.0, -0.6, py)
        col = rgb(70, 10, 38) * shade[..., None]
        over(img, col, m)
        td = sd_ellipse(X - mx, Y - (cyo + ry * 0.55), rx * 0.62, ry * 0.55)
        tm = cover(td) * m
        diff, spec, _ = lit((X - mx) / rx * 0.6, (Y - cyo) / ry * 0.6, np.full_like(X, 0.8))
        over(img, rgb(255, 120, 150) * (0.6 + 0.6 * diff)[..., None] + (spec ** 40 * 0.4)[..., None], tm)
        rimm = cover(np.abs(d) - 2.0) * 0.6
        over(img, rgb(255, 150, 185), rimm)

    if dizzy:
        # orbiting stars (golden, glossy)
        for ang, R in ((0.3, 24), (2.4, 20), (4.5, 22)):
            sx = 240 + 112 * np.cos(ang)
            sy = 98 + 22 * np.sin(ang)
            size = R * (1.0 + 0.25 * np.sin(ang))
            sm = star_mask(sx, sy, size)
            glow = blur(sm, 8) * 0.8
            img += glow[..., None] * rgb(255, 190, 60) * 0.7
            g = (1 - sstep(-size, size, (Y - sy))) * 0.5 + 0.5
            over(img, rgb(255, 214, 90) * g[..., None] + rgb(60, 30, 0) * (1 - g)[..., None], sm)
            hl = np.hypot(X - sx + size * 0.2, Y - sy + size * 0.25) - size * 0.22
            over(img, rgb(255, 250, 220), cover(hl) * sm * 0.9)
    return finish(img)


# ================================================================ STYLE B: fur-mask bunny face
B = {
    # ball a, b, lidIn, lidOut, low, brow dy, brow rot (deg, + = inner down), iris scale, gaze x, gaze y, mouth curve, open, teeth, cheek
    "neutral":   (44, 58, 0,  0,  0.0, 0,   0,  1.0, 0.25, 0.05, 0.50, 0.0, 0, 0.45),
    "happy":     (44, 56, 0,  0,  0.50, -8, -6,  1.0, 0.0, 0.0, 1.00, 0.45, 1, 1.00),
    "surprised": (50, 68, 0,  0,  0.0, -16, -4, 0.80, 0.0, -0.1, 0.0, 0.80, 0, 0.30),
    "sad":       (44, 58, 0,  34, 0.0, 6,   -14, 1.0, 0.0, 0.40, -0.70, 0.0, 0, 0.10),
    "dizzy":     (46, 60, 0,  0,  0.0, -6,  0,   1.0, 0.0, 0.0, -0.20, 0.35, 0, 0.60),
}
FUR = rgb(150, 152, 163)


def fur_base():
    r = np.hypot(X - 240, Y - 240)
    t = np.clip(r / 240.0, 0, 1.2) * 0.92
    nz = np.sqrt(np.clip(1 - t * t, 0.02, 1))
    nx, ny = (X - 240) / 240 * 0.92, (Y - 240) / 240 * 0.92
    diff, _, _ = lit(nx, ny, nz)
    img = FUR[None, None, :] * (0.50 + 0.62 * diff)[..., None]
    rng = np.random.default_rng(7)
    fine = cv2.GaussianBlur(rng.standard_normal((S, S)).astype(np.float32), (0, 0), 0.9 * SS)
    fine /= fine.std()
    coarse = cv2.GaussianBlur(rng.standard_normal((S, S)).astype(np.float32), (0, 0), 5 * SS)
    coarse /= coarse.std()
    img *= (1 + 0.028 * fine + 0.030 * coarse)[..., None]
    return img


def dome(img, cx, cy, a, b, col, spec=0.6, rot=0.0, soft=0.0):
    c, s = np.cos(rot), np.sin(rot)
    px, py = X - cx, Y - cy
    qx, qy = c * px + s * py, -s * px + c * py
    d = sd_ellipse(qx, qy, a, b)
    m = cover(d) if soft == 0 else sstep(soft, -soft, d)
    u, v = qx / a, qy / b
    nz = np.sqrt(np.clip(1 - 0.7 * (u * u + v * v), 0.05, 1))
    diff, sp, _ = lit(u * 0.9, v * 0.9, nz)
    over(img, np.clip(np.asarray(col) * (0.55 + 0.65 * diff)[..., None] + (sp ** 50 * spec)[..., None], 0, 1.2), m)
    return m


def eye_b(img, img0, cx, cy, a, b, inner, lid_in, lid_out, low, gaze, iris_scale, dizzy, rot):
    px, py = X - cx, Y - cy
    # socket ambient occlusion
    e = np.hypot(px / (a * 1.55), py / (b * 1.40))
    img *= (1 - 0.34 * sstep(1.0, 0.15, e))[..., None]
    skin = img.copy()
    d = sd_ellipse(px, py, a, b)
    m = cover(d)
    u, v = px / a, py / b
    nz = np.sqrt(np.clip(1 - 0.8 * (u * u + v * v), 0.05, 1))
    diff, spec, nzn = lit(u * 0.9, v * 0.9, nz)
    # eyeball colour
    if dizzy:
        sc = rgb(238, 238, 244)[None, None, :] * np.ones((S, S, 1), np.float32)
        s = spiral_d(X, Y, cx, cy, 13.0, rot)
        t = 1 - sstep(1.6, 3.2, s)
        base = sc * (1 - t[..., None]) + rgb(20, 16, 30) * t[..., None]
        col = base * (0.62 + 0.55 * diff)[..., None]
    else:
        gx, gy = gaze
        ix, iy = cx + gx * a * 0.34, cy + gy * b * 0.30
        ri = min(a, b) * 0.80 * iris_scale
        dr = np.hypot(X - ix, Y - iy)
        base = np.broadcast_to(rgb(20, 14, 20), (S, S, 3)).copy()
        iris_t = sstep(ri, ri - 2, dr)
        ring = sstep(0.0, 1.0, dr / ri)
        iris_col = rgb(120, 70, 44)[None, None, :] * (1 - ring[..., None]) * 0.6 + rgb(60, 34, 26)[None, None, :] * ring[..., None] * 0.2
        iris_col = iris_col + rgb(150, 100, 60) * (sstep(0.3, 0.9, ring) * (1 - sstep(0.9, 1.0, ring)) * 0.55)[..., None]
        base = base * (1 - iris_t[..., None]) + iris_col * iris_t[..., None]
        pupil = sstep(ri * 0.42, ri * 0.42 - 1.5, dr)
        base = base * (1 - pupil[..., None]) + rgb(4, 3, 6) * pupil[..., None]
        col = base * (0.55 + 0.85 * diff)[..., None]
    col = col + (spec ** 70 * 0.75)[..., None]
    col = col + ((1 - nzn) ** 3)[..., None] * rgb(80, 80, 100) * 0.35
    # big window highlight + small glint (these sell the glossy depth)
    wd = np.hypot((u + 0.34) / 0.26, (v + 0.40) / 0.30) - 1.0
    col = col + (sstep(0.15, -0.1, wd) * 0.92)[..., None]
    gd = np.hypot((u - 0.34) / 0.10, (v - 0.50) / 0.10) - 1.0
    col = col + (sstep(0.15, -0.1, gd) * 0.85)[..., None]
    # lids: upper line, lower cut
    t = np.clip((px * inner + a) / (2 * a), 0, 1)
    yl = -b * 0.97 + lid_out + (lid_in - lid_out) * t
    uu = np.clip(px / a, -1, 1)
    yw = b - low * 2 * b * np.sqrt(np.maximum(0, 1 - uu * uu)) if low > 0 else np.full_like(px, 1e5)
    vis = sstep(-0.8, 0.8, py - yl) * sstep(-0.8, 0.8, yw - py)
    col = col * (0.42 + 0.58 * sstep(0, 20, py - yl))[..., None]   # shadow the lid casts on the eyeball
    if low > 0:
        col = col * (0.55 + 0.45 * sstep(0, 14, yw - py))[..., None]
    over(img, np.clip(col, 0, 1.3), m * vis)
    # skin of the lids over the rest of the opening
    lidzone = sstep(2.0, -4.0, sd_ellipse(px, py, a + 3, b + 3)) * (1 - m * vis)
    lid_col = skin * 1.02
    edge_up = cover(np.abs(py - yl) - 1.3) * cover(sd_ellipse(px, py, a + 1, b + 1)) * (px * 0 + 1)
    over(img, np.clip(lid_col, 0, 1), lidzone * (1 - 0.0))
    over(img, rgb(210, 212, 222), edge_up * 0.55 * ((lid_in > 0) | (lid_out > 0)))
    if low > 0:
        edge_lo = cover(np.abs(py - yw) - 1.3) * cover(sd_ellipse(px, py, a + 1, b + 1)) * (yw < b - 1)
        over(img, rgb(210, 212, 222), edge_lo * 0.5)


def render_b(emo):
    (a, b, lid_in, lid_out, low, brow_dy, brow_rot, iris_scale, gx, gy, curve, opn, teeth, cheek) = B[emo]
    dizzy = emo == "dizzy"
    img = fur_base()

    # muzzle
    mz = sd_ellipse(X - 240, Y - 335, 104, 74)
    mzm = sstep(14, -14, mz)
    over(img, rgb(238, 238, 243) * (0.78 + 0.28 * sstep(80, -40, Y - 335))[..., None], mzm)
    ao = sstep(-4, 26, mz) * (1 - sstep(26, 60, mz)) * 0.20            # soft shadow around the muzzle
    img *= (1 - ao)[..., None]

    # cheeks
    for sx in (-1, 1):
        ccx, ccy = 240 + sx * 124, 322
        rr = np.hypot(X - ccx, Y - ccy)
        over(img, rgb(255, 120, 155), np.exp(-(rr / 32.0) ** 2) * cheek * 0.65)

    img0 = img.copy()
    # eyes
    ey = 205
    for sx, inner, rot in ((-1, +1, 0.0), (1, -1, 1.5)):
        cx = 240 + sx * 100
        eye_b(img, img0, cx, ey, a, b, inner, lid_in, lid_out, low, (gx, gy), iris_scale, dizzy, rot)
        # brow: soft darker fur arc
        bx, by = cx, ey - b - 26 + brow_dy
        ang = np.deg2rad(brow_rot) * (-inner)
        dome(img, bx, by, 30, 7, FUR * 0.80, spec=0.0, rot=ang, soft=6)

    # nose
    nx_, ny_ = 240, 290
    nose = np.minimum(sd_ellipse(X - nx_ - 8, Y - ny_, 12, 9), sd_ellipse(X - nx_ + 8, Y - ny_, 12, 9))
    nose = np.minimum(nose, sd_ellipse(X - nx_, Y - ny_ + 9, 14, 13))
    nm = cover(nose)
    u, v = (X - nx_) / 24, (Y - ny_) / 18
    diff, spec, _ = lit(u * 0.9, v * 0.9, np.sqrt(np.clip(1 - 0.5 * (u * u + v * v), 0.05, 1)))
    over(img, np.clip(rgb(235, 118, 150) * (0.5 + 0.7 * diff)[..., None] + (spec ** 40 * 0.6)[..., None], 0, 1), nm)

    # mouth: philtrum + w
    th = 4.2
    mcol = rgb(104, 70, 84)
    over(img, mcol, cover(np.abs(X - 240) - th / 2) * (Y > 300) * (Y < 314))
    for sx in (-1, 1):
        x0 = 240
        t = np.clip(np.abs(X - 240) / 38.0, 0, 1)
        f = 314 + curve * 12.0 * np.sin(np.pi * t) - 0.0
        inside = ((X - 240) * sx > 0) & (np.abs(X - 240) < 38)
        dline = np.abs(Y - f)
        over(img, mcol, cover(dline - th / 2) * inside * (1 - 0.0))
    if opn > 0.04:
        rx, ry = 24 + 6 * opn, 5 + opn * 30
        cyo = 322 + ry * 0.55
        d = sd_ellipse(X - 240, Y - cyo, rx, ry)
        mm = cover(d)
        shade = 0.5 + 0.5 * sstep(1.0, -0.5, (Y - cyo) / ry)
        over(img, rgb(58, 14, 30) * shade[..., None], mm)
        td = sd_ellipse(X - 240, Y - (cyo + ry * 0.55), rx * 0.65, ry * 0.55)
        over(img, rgb(230, 110, 135), cover(td) * mm)
        over(img, rgb(104, 70, 84), cover(np.abs(d) - 1.6) * 0.9)
    if teeth:
        for sx in (-1, 1):
            tx = 240 + sx * 7.5
            td = sd_rbox(X - tx, Y - 330, 7, 14, 5)
            tm = cover(td)
            u, v = (X - tx) / 7, (Y - 330) / 14
            diff, spec, _ = lit(u * 0.6, v * 0.6, np.full_like(X, 0.8))
            over(img, np.clip(rgb(250, 250, 250) * (0.72 + 0.35 * diff)[..., None] + (spec ** 30 * 0.3)[..., None], 0, 1), tm)
            over(img, rgb(150, 140, 150), cover(np.abs(td) - 0.9) * 0.8)
    if dizzy:
        tx, tyc = 252, 352
        td = sd_rbox(X - tx, Y - tyc, 15, 24, 13)
        tm = cover(td)
        u, v = (X - tx) / 15, (Y - tyc) / 24
        diff, spec, _ = lit(u * 0.8, v * 0.8, np.full_like(X, 0.6))
        over(img, rgb(240, 110, 140) * (0.55 + 0.7 * diff)[..., None] + (spec ** 30 * 0.4)[..., None], tm)
        over(img, rgb(170, 60, 90), cover(np.abs(X - tx) - 1.2) * tm * 0.8 * (Y > tyc - 6))
        for ang, R in ((0.3, 24), (2.4, 20), (4.5, 22)):
            sx = 240 + 112 * np.cos(ang)
            sy = 92 + 20 * np.sin(ang)
            size = R * (1.0 + 0.25 * np.sin(ang))
            sm = star_mask(sx, sy, size)
            img += blur(sm, 7)[..., None] * rgb(255, 210, 80) * 0.45
            g = (1 - sstep(-size, size, (Y - sy))) * 0.45 + 0.55
            over(img, rgb(255, 222, 96) * g[..., None], sm)

    # whisker dots on the muzzle
    for sx in (-1, 1):
        for k, (dx, dy_) in enumerate(((56, 325), (68, 337), (50, 343))):
            over(img, rgb(96, 96, 110), cover(np.hypot(X - 240 - sx * dx, Y - dy_) - 2.4) * 0.9)

    # glass: vignette, edge darkening, reflection arc and blob
    r = np.hypot(X - 240, Y - 240)
    img *= (1 - 0.55 * sstep(150, 244, r))[..., None]
    ang = np.arctan2(Y - 240, X - 240)
    arc = sstep(206, 214, r) * (1 - sstep(222, 232, r)) * sstep(-2.6, -2.2, ang) * (1 - sstep(-1.7, -1.3, ang))
    img += (arc * 0.22)[..., None]
    blob = np.exp(-(np.hypot(X - 150, Y - 112) / 52.0) ** 2) * 0.10
    img += blob[..., None]
    return finish(img)


# ================================================================ STYLE C: neon line art on a grid
NEON_C, NEON_M, NEON_Y = rgb(40, 235, 255), rgb(255, 60, 190), rgb(255, 225, 70)


def neon(img, d, col, th=7.0, strength=1.0):
    """Add a neon stroke of signed-distance field d (distance to the centre line)."""
    e = np.maximum(np.abs(d) - th / 2, 0)
    core = cover(np.abs(d) - th / 2)
    halo = (np.exp(-e / 5.0) * 0.55 + np.exp(-e / 16.0) * 0.28) * strength
    img += halo[..., None] * col
    over(img, col * 0.55 + 0.45, core * strength)


def render_c(emo):
    img = np.zeros((S, S, 3), np.float32)
    r0 = np.hypot(X - 240, Y - 240)
    img[:] = rgb(10, 6, 24) * (1 - sstep(60, 300, r0))[..., None] + rgb(2, 1, 6) * sstep(60, 300, r0)[..., None]
    # perspective grid on the "floor"
    hy = 318.0
    fl = Y > hy + 2
    zd = np.where(fl, 70.0 / np.maximum(Y - hy, 1.0), 0.0)             # depth: large near the horizon
    wx = (X - 240) * zd / 46.0
    dv = np.abs(((wx + 0.5) % 1.0) - 0.5) * 46.0 / np.maximum(zd, 1e-3)   # px distance to the nearest "vertical" line
    wz = zd
    dh = np.abs(((wz + 0.5) % 1.0) - 0.5) * 70.0 / np.maximum(zd * zd, 1e-3)  # px distance to the nearest "horizontal" line
    gl = np.exp(-np.minimum(dv, dh) / 1.1)
    fade = np.where(fl, 0.20 + 0.55 * (1 - np.exp(-(Y - hy) / 40.0)), 0)
    img += (gl * fade)[..., None] * NEON_M * 0.65
    img += (np.exp(-np.abs(Y - hy) / 7.0) * 0.55)[..., None] * NEON_M * 0.55   # horizon glow

    ey = 200
    if emo == "neutral":
        for sx, inner in ((-1, 1), (1, -1)):
            cx = 240 + sx * 98
            d = sd_rbox(X - cx, Y - ey, 46, 66, 38)
            neon(img, d, NEON_C)
            sc = (np.sin(Y * SS * 0.5 * np.pi / 3.0) * 0.5 + 0.5)
            over(img, NEON_C * 0.5, cover(d) * 0.30 * sc)
        d = sd_arc(X, Y, 240, 318, 52, 0.15 * np.pi, 0.85 * np.pi)
        neon(img, d, NEON_M, th=6)
    elif emo == "happy":
        for sx in (-1, 1):
            cx = 240 + sx * 98
            d = sd_arc(X, Y, cx, ey + 24, 52, np.pi, 2 * np.pi)
            neon(img, d, NEON_C, th=9)
        d = sd_arc(X, Y, 240, 296, 74, 0.10 * np.pi, 0.90 * np.pi)
        neon(img, d, NEON_M, th=7)
        for sx in (-1, 1):
            for k in range(3):
                x0 = 240 + sx * 150 + (k - 1) * 15
                d = sd_segment(X, Y, x0 - 5, 300, x0 + 5, 284)
                neon(img, d, NEON_M, th=3.6, strength=0.95)
    elif emo == "surprised":
        for sx in (-1, 1):
            cx = 240 + sx * 98
            neon(img, np.abs(np.hypot(X - cx, Y - ey) - 60), NEON_C, th=7)
            neon(img, np.abs(np.hypot(X - cx, Y - ey) - 26), NEON_C, th=6, strength=0.9)
        neon(img, np.abs(np.hypot((X - 240) / 0.8, Y - 330) - 26), NEON_M, th=7)
    elif emo == "sad":
        for sx in (-1, 1):
            cx = 240 + sx * 98
            d = sd_arc(X, Y, cx, ey - 10, 52, 0.05 * np.pi, 0.95 * np.pi)
            neon(img, d, NEON_C, th=8)
        # tear
        td = np.hypot(X - 150, Y - 262) - 9
        neon(img, np.abs(td) * 1.0 - 4, NEON_C, th=4, strength=0.9)
        d = sd_arc(X, Y, 240, 372, 56, 1.15 * np.pi, 1.85 * np.pi)
        neon(img, d, NEON_M, th=6)
    else:  # dizzy
        for sx, rot in ((-1, 0.0), (1, 1.4)):
            cx = 240 + sx * 98
            s = spiral_d(X, Y, cx, ey, 16.0, rot)
            inside = np.hypot(X - cx, Y - ey) < 62
            neon(img, np.where(inside, s, 99), NEON_C, th=5.5)
        xc = np.clip(X, 240 - 52, 240 + 52)
        d = np.hypot(X - xc, Y - (330 + 7 * np.sin((xc - 240) / 11.0)))
        neon(img, d, NEON_M, th=6)
        td = sd_rbox(X - 262, Y - 354, 13, 20, 12)
        neon(img, np.abs(td) , NEON_M, th=4, strength=0.9)
        for ang, R in ((0.3, 24), (2.4, 19), (4.5, 22)):
            sx = 240 + 112 * np.cos(ang)
            sy = 96 + 20 * np.sin(ang)
            sm = star_outline(sx, sy, R * (1 + 0.25 * np.sin(ang)), 3.2)
            img += blur(sm, 6)[..., None] * NEON_Y * 0.8
            over(img, NEON_Y * 0.7 + 0.3, sm)
    # scanlines and vignette
    yy = (Y * SS).astype(np.int32)
    img *= (0.88 + 0.12 * ((yy // 3) % 2))[..., None]
    img *= (1 - 0.35 * sstep(170, 244, r0))[..., None]
    return finish(img)


# ================================================================ contact sheet
RENDER = {"a": render_a, "b": render_b, "c": render_c}
LABEL = {"a": "A  glossy gems", "b": "B  fur-mask bunny", "c": "C  neon grid"}


def sheet(images, styles):
    cell, pad, head, side = 360, 14, 46, 270
    W = side + len(EMOS) * (cell + pad) + pad
    H = head + len(styles) * (cell + pad) + pad
    canvas = np.full((H, W, 3), 28, np.uint8)
    for j, e in enumerate(EMOS):
        cv2.putText(canvas, e, (side + j * (cell + pad) + 110, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (220, 220, 225), 2, cv2.LINE_AA)
    for i, st in enumerate(styles):
        y0 = head + i * (cell + pad) + pad
        cv2.putText(canvas, LABEL[st], (14, y0 + cell // 2), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (220, 220, 225), 2, cv2.LINE_AA)
        for j, e in enumerate(EMOS):
            im = cv2.resize(images[(st, e)], (cell, cell), interpolation=cv2.INTER_AREA)
            x0 = side + j * (cell + pad)
            canvas[y0:y0 + cell, x0:x0 + cell] = im[..., ::-1] if False else im
    return canvas


def main():
    global EMOS
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--styles", default="abc")
    ap.add_argument("--emos", default=",".join(EMOS))
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    styles = list(args.styles)
    EMOS = args.emos.split(",")
    images = {}
    for st in styles:
        for e in EMOS:
            im = RENDER[st](e)                      # RGB uint8
            images[(st, e)] = im
            cv2.imwrite(str(OUT / f"style_{st}_{e}.png"), im[..., ::-1])
            print("rendered", st, e, flush=True)
    sh = sheet(images, styles)
    cv2.imwrite(str(OUT / "contact_sheet.png"), sh[..., ::-1])
    print("wrote", OUT / "contact_sheet.png")


if __name__ == "__main__":
    main()
