#!/usr/bin/env python3
"""GLASS LOOK (kept as the way back; the visor look is pc/make_face_assets.py). Writes into firmware/face_board_glass_v1/.

Bake the glass face elements into sprites for the face board.

    .venv/bin/python make_face_assets.py
      -> ../firmware/face_board/assets/lumi.bin       sprite data (embedded into the firmware image)
         ../firmware/face_board/src/lumi_assets.h     sprite table (size, anchor offset, data offset)
         ../design/face_styles/lumi/sprites.png       contact sheet of the baked sprites (for checking)

Each sprite is rendered with the same code as the PC preview (face_preview_lumi.py) on black, bloom included:
 - colour plane: premultiplied RGB565 (ordered-dither quantised), alpha plane: shape coverage, 8 bit.
 - Blend on the board:  out = dst * (256 - alpha) / 256 + colour   (the glow has alpha 0, so it adds light).
Offsets (ox, oy) are the sprite's top-left relative to the element's anchor point, in panel pixels.
"""
import math
import pathlib
import sys

import cv2
import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import face_preview_lumi as L  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
ASSET_BIN = ROOT / "firmware" / "face_board_glass_v1" / "assets" / "lumi.bin"
ASSET_H = ROOT / "firmware" / "face_board_glass_v1" / "src" / "lumi_assets.h"
SHEET = ROOT / "design" / "face_styles" / "lumi" / "sprites_glass.png"

CX = CY = 240.0

# Design tokens shared by every baked element (the firmware uses the same numbers for the drawn parts)
STROKE_L = 9.0        # half width of the thick strokes: arches and chevrons
BAYER = (np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], np.float32) + 0.5) / 16.0


def blank():
    return np.zeros((L.S, L.S, 3), np.float32), np.zeros((L.S, L.S, 3), np.float32)


def bake(img, glow, alpha, anchor, bloom_gain=1.0):
    """premultiplied colour (with bloom) and alpha, downsampled and cropped around the visible pixels."""
    occupied = np.clip(img.max(axis=2) * 2.0, 0, 1)
    bl = (L.blur(glow, 16) * 0.55 + L.blur(glow, 5) * 0.28) * bloom_gain
    col = np.clip(img + bl * (1 - occupied)[..., None], 0, 1)
    col = cv2.resize(col, (L.N, L.N), interpolation=cv2.INTER_AREA)
    a = cv2.resize(np.clip(alpha, 0, 1), (L.N, L.N), interpolation=cv2.INTER_AREA)
    vis = (col.max(axis=2) > 5.0 / 255) | (a > 0.004)   # faint glow edges are cut: smaller sprites draw faster
    ys, xs = np.nonzero(vis)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    col, a = col[y0:y1, x0:x1], a[y0:y1, x0:x1]
    h, w = a.shape
    thr = np.tile(BAYER, (h // 4 + 1, w // 4 + 1))[:h, :w][..., None]
    r5 = np.clip(np.floor(col[..., 0] * 31 + thr[..., 0]), 0, 31).astype(np.uint16)
    g6 = np.clip(np.floor(col[..., 1] * 63 + thr[..., 0]), 0, 63).astype(np.uint16)
    b5 = np.clip(np.floor(col[..., 2] * 31 + thr[..., 0]), 0, 31).astype(np.uint16)
    rgb565 = (r5 << 11) | (g6 << 5) | b5
    return dict(w=w, h=h, ox=int(x0 - anchor[0]), oy=int(y0 - anchor[1]), rgb=rgb565, a=np.round(a * 255).astype(np.uint8))


# ---------------------------------------------------------------- element renderers (same parameters as the preview)
def pill(pal, a, b, inner=+1, lid_in=0, lid_out=0, base=None, bloom_gain=1.0):
    img, glow = blank()
    top, bot, rim, bloom = L.PAL[pal]
    P = L.pose(lid_in=lid_in, lid_out=lid_out)
    m = L.eye_mask(L.X, L.Y, "pill", CX, CY, a, b, inner, P)
    L.glossy(img, glow, m, top, bot, min(a, b) * 0.95, rim, bloom, base=base)
    return bake(img, glow, m, (CX, CY), bloom_gain=bloom_gain)


def arch(pal, a=46, b=68):
    img, glow = blank()
    top, bot, rim, bloom = L.PAL[pal]
    m = L.eye_mask(L.X, L.Y, "arch", CX, CY, a, b, +1, L.pose())
    L.glossy(img, glow, m, top, bot, 9.0, rim, bloom)
    return bake(img, glow, m, (CX, CY))


def heart(k=3.3):
    img, glow = blank()
    top, bot, rim, bloom = L.PAL["pink"]
    m = L.poly_mask(L.heart_pts(CX, CY + 2, k))
    L.glossy(img, glow, m, top, bot, 20, rim, bloom)
    return bake(img, glow, m, (CX, CY))


def spiral(k, frames=6, a=46, b=68):
    img, glow = blank()
    top, bot, rim, bloom = L.PAL["cyan"]
    P = L.pose()
    m = L.eye_mask(L.X, L.Y, "pill", CX, CY, a, b, +1, P)
    sd = L.spiral_d(L.X, L.Y, CX, CY, 15.0, 2 * math.pi * k / frames)
    t = L.sstep(3.0, 5.5, sd)[..., None]
    base = L.rgb(10, 36, 120)[None, None, :] * (1 - t) + top[None, None, :] * t
    L.glossy(img, glow, m, top, bot, min(a, b) * 0.95, rim, bloom, base=base)
    return bake(img, glow, m, (CX, CY))


def shades():
    img, glow = blank()
    ink = L.PAL["ink"]
    alpha = np.zeros((L.S, L.S), np.float32)
    ey = CY
    for sx in (-1, 1):
        cx = CX + sx * 100
        m = L.cover(L.sd_rbox(L.X - cx, L.Y - ey, 64, 44, 24))
        L.glossy(img, glow, m, ink[0], ink[1], 16, ink[2], ink[3], emit=0.0, spec_gain=0.9)
        band = L.sstep(9, 0, np.abs((L.X - cx) * 0.8 + (L.Y - ey) + 40))
        img += (m * band * 0.55)[..., None]
        alpha = np.maximum(alpha, m)
    bridge = L.cover(L.sd_segment(L.X, L.Y, CX - 36, ey - 12, CX + 36, ey - 12) - 5)
    L.glossy(img, glow, bridge, ink[0], ink[1], 5, ink[2], ink[3], emit=0.0)
    alpha = np.maximum(alpha, bridge)
    return bake(img, glow, alpha, (CX, CY), bloom_gain=0.5)


def chevron(side):
    """side +1: '>' (left eye), -1: '<' (right eye)."""
    img, glow = blank()
    top, bot, rim, bloom = L.PAL["gold"]
    pts = [(CX - 24 * side, CY - 32), (CX + 22 * side, CY), (CX - 24 * side, CY + 32)]
    d = np.minimum(L.sd_segment(L.X, L.Y, *pts[0], *pts[1]), L.sd_segment(L.X, L.Y, *pts[1], *pts[2]))
    m = L.cover(d - STROKE_L)
    L.glossy(img, glow, m, top, bot, STROKE_L, rim, bloom)
    return bake(img, glow, m, (CX, CY))


def star(R):
    img, glow = blank()
    top, bot, rim, bloom = L.PAL["gold"]
    m = L.poly_mask(L.star_pts(CX, CY, R))
    L.glossy(img, glow, m, top, bot, R * 0.4, rim, bloom, emit=0.3)
    return bake(img, glow, m, (CX, CY))


def sparkle():
    img, glow = blank()
    sz = 15.0
    m = L.poly_mask([[CX, CY - sz], [CX + sz * 0.17, CY - sz * 0.17], [CX + sz, CY], [CX + sz * 0.17, CY + sz * 0.17], [CX, CY + sz],
                     [CX - sz * 0.17, CY + sz * 0.17], [CX - sz, CY], [CX - sz * 0.17, CY - sz * 0.17]])
    img += (m * 0.95)[..., None]
    glow += L.blur(m, 3)[..., None] * L.rgb(200, 240, 255) * 0.8
    return bake(img, glow, m, (CX, CY))


def tear():
    img, glow = blank()
    circ = L.cover(np.hypot(L.X - CX, L.Y - CY) - 11)
    tip = L.poly_mask([[CX - 9.5, CY - 4], [CX + 9.5, CY - 4], [CX, CY - 26]])
    m = np.maximum(circ, tip)
    L.glossy(img, glow, m, L.rgb(210, 235, 255), L.rgb(70, 140, 255), 9, L.rgb(200, 230, 255), L.rgb(60, 130, 255), emit=0.25)
    return bake(img, glow, m, (CX, CY))


def tongue():
    img, glow = blank()
    top, bot, rim, bloom = L.PAL["coral"]
    m = L.cover(L.sd_rbox(L.X - CX, L.Y - CY, 15, 22, 14))
    L.glossy(img, glow, m, top, bot, 12, rim, bloom, emit=0.2)
    return bake(img, glow, m, (CX, CY))


def zed():
    """One Z; the firmware floats and scales it."""
    img, glow = blank()
    top, bot, rim, bloom = L.PAL["lilac"]
    zs = 13
    pts = [(CX - zs, CY - zs), (CX + zs, CY - zs), (CX - zs, CY + zs), (CX + zs, CY + zs)]
    d = np.minimum(np.minimum(L.sd_segment(L.X, L.Y, *pts[0], *pts[1]), L.sd_segment(L.X, L.Y, *pts[1], *pts[2])), L.sd_segment(L.X, L.Y, *pts[2], *pts[3]))
    m = L.cover(d - 3.4)
    L.glossy(img, glow, m, top, bot, 3.4, rim, bloom, emit=0.3)
    return bake(img, glow, m, (CX, CY))


def smoke():
    """A soft grey puff (premultiplied), warm tinted."""
    img, glow = blank()
    blobs = ((0, 0, 17), (-14, 5, 12), (13, 6, 13), (-4, -11, 12), (8, -10, 11))
    m = np.zeros((L.S, L.S), np.float32)
    for dx, dy, r in blobs:
        m = np.maximum(m, np.clip((r - np.hypot(L.X - CX - dx, L.Y - CY - dy)) / 6.0, 0, 1))
    m = np.clip(L.blur(m, 2.0) * 1.25, 0, 1) * 0.9
    shade = np.clip(0.80 + 0.20 * (-(L.X - CX) * 0.5 - (L.Y - CY) * 0.6) / 24.0, 0.55, 1.0)[..., None]
    col = L.rgb(236, 214, 214)[None, None, :] * shade
    img[:] = col * m[..., None]
    return bake(img, glow, m, (CX, CY))


def grump():
    """The angry mouth: one thick, solid red glass bar bent into a frown."""
    img, glow = blank()
    red = L.PAL["red"]
    xc = np.clip(L.X, CX - 46, CX + 46)
    u = (xc - CX) / 46.0
    f = CY - 10.0 * (1 - u * u)
    m = L.cover(np.hypot(L.X - xc, L.Y - f) - 11.0)
    L.glossy(img, glow, m, red[0], red[1], 11.0, red[2], red[3], emit=0.3)
    return bake(img, glow, m, (CX, CY), bloom_gain=1.4)


def arch_down(pal, a=46, b=68):
    """Closed eye, curved like a smile turned over: a sleeping eye."""
    img, glow = blank()
    top, bot, rim, bloom = L.PAL[pal]
    d = L.sd_arc(L.X, L.Y, CX, CY - b * 0.30, a * 0.98, 0.30, math.pi - 0.30)
    m = L.cover(d - STROKE_L + 0.5)
    L.glossy(img, glow, m, top, bot, 9.0, rim, bloom)
    return bake(img, glow, m, (CX, CY))


SPRITES = [
    ("PILL_CYAN",   lambda: pill("cyan", 46, 68)),
    ("PILL_WOW",    lambda: pill("cyan", 48, 76)),
    ("PILL_MINT",   lambda: pill("mint", 46, 68)),
    ("PILL_BLUE_L", lambda: pill("blue", 46, 68, +1, 0, 34)),
    ("PILL_BLUE_R", lambda: pill("blue", 46, 68, -1, 0, 34)),
    ("PILL_RED_L",  lambda: pill("red", 44, 56, +1, 40, 2, bloom_gain=1.8)),
    ("PILL_RED_R",  lambda: pill("red", 44, 56, -1, 40, 2, bloom_gain=1.8)),
    ("PILL_LILAC",  lambda: pill("lilac", 46, 68, +1, 48, 48)),
    ("ARCH_MINT",   lambda: arch("mint")),
    ("HEART_PINK",  lambda: heart()),
] + [(f"SPIRAL_{k}", (lambda k=k: spiral(k))) for k in range(6)] + [
    ("SHADES",      shades),
    ("CHEV_L",      lambda: chevron(+1)),
    ("CHEV_R",      lambda: chevron(-1)),
    ("STAR_20",     lambda: star(20)),
    ("STAR_24",     lambda: star(24)),
    ("STAR_28",     lambda: star(28)),
    ("SPARKLE",     sparkle),
    ("TEAR",        tear),
    ("TONGUE",      tongue),
    ("Z",           zed),
    ("SMOKE",       smoke),
    ("MOUTH_RED",   grump),
    ("ARCH_DOWN_LILAC", lambda: arch_down("lilac")),
]


def main():
    L.setup(2)
    baked = []
    for name, fn in SPRITES:
        s = fn()
        baked.append((name, s))
        print(f"{name:12s} {s['w']:3d} x {s['h']:3d}  anchor offset ({s['ox']:4d},{s['oy']:4d})", flush=True)

    blob = bytearray()
    table = []
    for name, s in baked:
        if len(blob) % 4:
            blob += b"\0" * (4 - len(blob) % 4)
        off = len(blob)
        blob += s["rgb"].astype("<u2").tobytes()
        blob += s["a"].tobytes()
        table.append((name, s, off))
    ASSET_BIN.parent.mkdir(parents=True, exist_ok=True)
    ASSET_BIN.write_bytes(bytes(blob))

    lines = ["// Generated by pc/make_face_assets.py. Do not edit.", "#pragma once", "#include <stdint.h>", "",
             "struct SpriteInfo { uint16_t w, h; int16_t ox, oy; uint32_t off; };", "", "enum SpriteId {"]
    lines += [f"  SPR_{n}," for n, _, _ in table] + ["  SPR_COUNT", "};", "", "static const SpriteInfo SPRITE_TABLE[SPR_COUNT] = {"]
    lines += [f"  {{{s['w']}, {s['h']}, {s['ox']}, {s['oy']}, {off}}},  // {n}" for n, s, off in table] + ["};", ""]
    ASSET_H.write_text("\n".join(lines))
    print(f"blob {len(blob) / 1024:.0f} KB, {len(table)} sprites")

    # contact sheet to check them by eye (alpha composite on a dark grey so the glow is visible)
    cell = 190
    cols = 8
    rows = (len(baked) + cols - 1) // cols
    sheet = np.full((rows * (cell + 20), cols * cell, 3), 40, np.uint8)
    for i, (name, s) in enumerate(baked):
        r5 = ((s["rgb"] >> 11) & 31).astype(np.float32) / 31
        g6 = ((s["rgb"] >> 5) & 63).astype(np.float32) / 63
        b5 = (s["rgb"] & 31).astype(np.float32) / 31
        col = np.stack([r5, g6, b5], -1)
        a = s["a"].astype(np.float32)[..., None] / 255
        out = np.full(col.shape, 0.0, np.float32) * (1 - a) + col      # over black, as on the board
        sc = min(1.0, (cell - 6) / max(s["w"], s["h"]))
        out = cv2.resize(out, None, fx=sc, fy=sc, interpolation=cv2.INTER_AREA)
        h, w = out.shape[:2]
        y0, x0 = (i // cols) * (cell + 20) + 20, (i % cols) * cell + (cell - w) // 2
        sheet[y0:y0 + h, x0:x0 + w] = (np.clip(out, 0, 1) * 255).astype(np.uint8)
        cv2.putText(sheet, name, ((i % cols) * cell + 4, (i // cols) * (cell + 20) + 14), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (230, 230, 235), 1, cv2.LINE_AA)
    SHEET.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(SHEET), sheet[..., ::-1])
    print("wrote", SHEET)


if __name__ == "__main__":
    main()
