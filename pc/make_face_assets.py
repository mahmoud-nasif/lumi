#!/usr/bin/env python3
"""Bake the VISOR look face elements into sprites for the face board (the glass look is kept in make_face_assets_glass.py).

    .venv/bin/python -I make_face_assets.py
      -> ../firmware/face_board/assets/lumi.bin       sprite data (embedded into the firmware image)
         ../firmware/face_board/src/lumi_assets.h     sprite table (size, anchor offset, data offset) and the glint table
         ../design/face_styles/lumi/sprites.png       contact sheet of the baked sprites (for checking)

Every sprite is rendered with the same code as the PC preview (face_visor_style.py, the look of design/face_styles/lumi/visor_all.png)
on black, bloom included, at the element's real position in that preview, and cropped:
 - colour plane: premultiplied RGB565 (ordered-dither quantised), alpha plane: shape coverage, 8 bit.
 - Blend on the board:  out = dst * (256 - alpha) / 256 + colour   (the glow has alpha 0, so it adds light).
Offsets (ox, oy) are the sprite's top-left relative to the element's anchor point, in panel pixels.

The glint of a ring eye is a separate small sprite (so it can move a little inside the eye with the gaze): GLINT_TABLE in the header
gives, per eye sprite, the glint sprite, its centre relative to the eye anchor, and how far it may move without leaving the dark inside.
Mouths, blush and the open mouths are drawn per pixel by the firmware (same formulas as face_visor_style.py), not baked.
"""
import math
import pathlib
import sys

import cv2
import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import face_preview_lumi as L  # noqa: E402
import face_visor_style as V   # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
ASSET_BIN = ROOT / "firmware" / "face_board" / "assets" / "lumi.bin"
ASSET_H = ROOT / "firmware" / "face_board" / "src" / "lumi_assets.h"
SHEET = ROOT / "design" / "face_styles" / "lumi" / "sprites.png"

EY, GAP, COL, rgb = V.EY, V.GAP, V.COL, L.rgb
WHITE = np.array([1, 1, 1], np.float32)
BAYER = (np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], np.float32) + 0.5) / 16.0


def blank():
    return np.zeros((L.S, L.S, 3), np.float32), np.zeros((L.S, L.S, 3), np.float32)


def bake(img, glow, alpha, anchor):
    """premultiplied colour (with the visor's bloom) and alpha, downsampled and cropped around the visible pixels."""
    bl = L.blur(glow, 12) * 0.22 + L.blur(glow, 4) * 0.12            # same bloom as V.finish
    col = np.clip(img + bl, 0, 1)
    col = cv2.resize(col, (L.N, L.N), interpolation=cv2.INTER_AREA)
    a = cv2.resize(np.clip(alpha, 0, 1), (L.N, L.N), interpolation=cv2.INTER_AREA)
    vis = (col.max(axis=2) > 5.0 / 255) | (a > 0.004)   # faint glow edges are cut: smaller sprites draw faster
    ys, xs = np.nonzero(vis)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    col, a = col[y0:y1, x0:x1], a[y0:y1, x0:x1]
    h, w = a.shape
    thr = np.tile(BAYER, (h // 4 + 1, w // 4 + 1))[:h, :w]
    r5 = np.clip(np.floor(col[..., 0] * 31 + thr), 0, 31).astype(np.uint16)
    g6 = np.clip(np.floor(col[..., 1] * 63 + thr), 0, 63).astype(np.uint16)
    b5 = np.clip(np.floor(col[..., 2] * 31 + thr), 0, 31).astype(np.uint16)
    return dict(w=w, h=h, ox=int(x0 - round(anchor[0])), oy=int(y0 - round(anchor[1])), rgb=(r5 << 11) | (g6 << 5) | b5,
                a=np.round(a * 255).astype(np.uint8))


# ---------------------------------------------------------------- ring eyes (glint is a separate sprite)
def ring(col, a, b, w, inner=+1, rot=0, lid_in=0, lid_out=0, glint=1.0, gaze=(0, 0), inner_col=V.INNER, interior=None, gap=GAP):
    img, glow = blank()
    cx, cy = 240 - inner * gap, EY
    d = V.eye_sd(cx, cy, a, b, rot, inner, lid_in, lid_out)
    gz = (gaze[0] * inner, gaze[1])
    outer, inside = V.ring_eye(img, glow, d, cx, cy, a, b, col, w, gz, 0.0, interior, inner_col)
    s = bake(img, glow, outer, (cx, cy))
    if glint > 0:
        ai, bi = a - w, b - w
        gdx, gdy, r = gz[0] - 0.30 * ai, gz[1] - 0.32 * bi, 0.30 * ai * glint
        # how far may the glint move (gaze parallax) and stay fully inside the dark interior?
        edge = V.dist_px(inside)
        par = 0.0
        for sft in np.arange(0.5, 5.01, 0.5):
            ok = all(edge[int(round((cy + gdy + sy * sft) * L.SS)), int(round((cx + gdx + sx * sft) * L.SS))] >= r + 1.0
                     for sx in (-1, 0, 1) for sy in (-1, 0, 1))
            if not ok:
                break
            par = float(sft)
        s["glint"] = dict(dx=gdx, dy=gdy, r=r, par=par)
    return s


def glint_sprite(r):
    img, glow = blank()
    m = L.cover(np.hypot(L.X - 240, L.Y - 240) - r)
    L.over(img, WHITE, m * 0.98)
    return bake(img, glow, m * 0.98, (240, 240))


def spiral_eye(k, inner=+1, frames=6):
    cx = 240 - inner * GAP

    def inter(base):
        sd = L.spiral_d(L.X, L.Y, cx, EY, 13.0, 2 * math.pi * k / frames)
        t = (1 - L.sstep(2.0, 3.4, sd))[..., None]
        return base * (1 - t) + COL["blue"][0][None, None, :] * t
    return ring(COL["blue"], 54, 64, 15, inner, glint=0.0, interior=inter)


# ---------------------------------------------------------------- other elements (same code as the preview's emotions)
def heart():
    img, glow = blank()
    cx = 240 - GAP
    outer = L.poly_mask(V.R_heart(cx, EY))
    ins = np.clip(V.dist_px(outer) - 11 + 0.5, 0, 1) * outer
    V.paint(img, np.clip(outer - ins, 0, 1), COL["pink"], cx, EY, ext=90, dm=outer)
    L.over(img, rgb(34, 10, 30), ins)
    g = L.cover(np.hypot(L.X - (cx - 17), L.Y - (EY - 12)) - 8) * ins
    L.over(img, WHITE, g * 0.98)
    glow += outer[..., None] * COL["pink"][0] * 0.5
    return bake(img, glow, outer, (cx, EY))


def stroke_sprite(p0, c, p2, r0, r1, col, anchor, cxy=None):
    img, glow = blank()
    cx, cy = cxy if cxy else ((p0[0] + p2[0]) / 2, (p0[1] + p2[1]) / 2)
    m = V.stroke(img, glow, p0, c, p2, r0, r1, col, cx, cy)
    return bake(img, glow, m, anchor)


def arch(col):
    cx = 240 - GAP
    return stroke_sprite((cx - 48, EY + 18), (cx, EY - 52), (cx + 48, EY + 18), 8.5, 8.5, col, (cx, EY), (cx, EY))


def arch_down(col):
    cx = 240 - GAP
    return stroke_sprite((cx - 46, EY - 6), (cx, EY + 36), (cx + 46, EY - 6), 8.0, 8.0, col, (cx, EY), (cx, EY))


def brow_surprised():
    cx = 240 - 100
    return stroke_sprite((cx - 30, EY - 96), (cx, EY - 110), (cx + 30, EY - 96), 4.4, 4.4, COL["blue"], (cx, EY - 4), (cx, EY - 100))


def brow_think(side):
    """Thinking brows (+1: the left one, lowered; -1: the right one, raised); the firmware swaps them up and down by a few px."""
    cx = 240 - side * GAP
    if side > 0:
        pts = ((cx - 24, EY - 96), (cx, EY - 108), (cx + 24, EY - 95.6))
    else:
        pts = ((cx - 24, EY - 95.6), (cx, EY - 112), (cx + 24, EY - 98))
    return stroke_sprite(pts[0], pts[1], pts[2], 6.2, 6.2, COL["blue"], (cx, EY), (cx, EY - 100))


def hand_chin():
    """The thinking hand (pc/face_states_ref.py): the index finger on the chin. Anchor (240, 340) = where the firmware puts it."""
    import face_states_ref as FS
    img, glow = blank()
    alpha = FS.hand(img, glow, 0.0)
    return bake(img, glow, alpha, (240, 340))


def brow_sad(inner):
    cx, cy = 240 - inner * GAP, EY + 12
    ytop = cy - 60 - 22
    return stroke_sprite((cx + inner * 50, ytop - 14), (cx + inner * 16, ytop - 26), (cx - inner * 46, ytop + 20), 4.6, 4.2, COL["peri"], (cx, cy), (cx, ytop))


def brow_angry(inner):
    cx, cy = 240 - inner * GAP, EY + 10
    y_out, y_in = cy - 56 - 20, cy - 56 + 44 - 14
    p0, p2 = (cx - inner * 58, y_out), (cx + inner * 48, y_in)
    c = ((p0[0] + p2[0]) / 2 - inner * 4, (p0[1] + p2[1]) / 2 - 8)
    return stroke_sprite(p0, c, p2, 6.0, 10.0, COL["red"], (cx, cy), (cx, cy))


def chevron(inner):
    img, glow = blank()
    cx = 240 - inner * GAP
    tip = cx + inner * 32
    m = V.polyline_mask([(cx - inner * 36, EY - 40), (tip, EY + 2), (cx - inner * 36, EY + 44)], 10.0)
    V.paint(img, m, COL["gold"], cx, EY, ext=60)
    glow += m[..., None] * COL["gold"][0] * 0.5
    return bake(img, glow, m, (cx, EY))


def shades():
    img, glow = blank()
    alpha = np.zeros((L.S, L.S), np.float32)
    for inner in (+1, -1):
        cx = 240 - inner * 100
        outer = L.cover(L.sd_rbox(L.X - cx, L.Y - EY, 66, 46, 26))
        ins = np.clip(V.dist_px(outer) - 7 + 0.5, 0, 1) * outer
        V.paint(img, np.clip(outer - ins, 0, 1), COL["blue"], cx, EY, ext=80, dm=outer)
        shade = (rgb(8, 12, 22)[None, None, :] + (rgb(30, 44, 78) - rgb(8, 12, 22))[None, None, :] * L.sstep(EY - 46, EY + 46, L.Y)[..., None] * 0.7)
        L.over(img, shade, ins)
        band = L.sstep(9, 0, np.abs((L.X - cx) * 0.8 + (L.Y - EY) + 34)) * ins
        L.over(img, WHITE, band * 0.55)
        glow += outer[..., None] * COL["blue"][0] * 0.4
        alpha = np.maximum(alpha, outer)
    bridge = L.cover(L.sd_segment(L.X, L.Y, 240 - 34, EY - 12, 240 + 34, EY - 12) - 5)
    V.paint(img, bridge, COL["blue"], 240, EY, ext=40)
    alpha = np.maximum(alpha, bridge)
    return bake(img, glow, alpha, (240, EY))


def star(R):
    img, glow = blank()
    m = L.poly_mask(L.star_pts(240, 240, R))
    V.paint(img, m, COL["gold"], 240, 240, ext=40)
    glow += m[..., None] * COL["gold"][0] * 0.5
    return bake(img, glow, m, (240, 240))


def sparkle():
    img, glow = blank()
    sz, x, y = 15.0, 240.0, 240.0
    m = L.poly_mask([[x, y - sz], [x + sz * 0.17, y - sz * 0.17], [x + sz, y], [x + sz * 0.17, y + sz * 0.17],
                     [x, y + sz], [x - sz * 0.17, y + sz * 0.17], [x - sz, y], [x - sz * 0.17, y - sz * 0.17]])
    L.over(img, WHITE, m * 0.95)
    glow += m[..., None] * rgb(200, 235, 255) * 0.5
    return bake(img, glow, m * 0.95, (x, y))


def tear():
    img, glow = blank()
    x = y = 240.0
    circ = L.cover(np.hypot(L.X - x, L.Y - y) - 11)
    tip = L.poly_mask([[x - 9.5, y - 4], [x + 9.5, y - 4], [x, y - 26]])
    m = np.maximum(circ, tip)
    V.paint(img, m, (rgb(150, 205, 255), rgb(225, 242, 255)), x, y, ext=30)
    L.over(img, WHITE, L.cover(np.hypot(L.X - (x - 3.5), L.Y - (y - 2)) - 3.0) * 0.9)
    return bake(img, glow, m, (x, y))


def tongue():
    img, glow = blank()
    cx, cy = 240 + 14.0, 240 + 2.0           # the preview paints it with its gradient centre 14 left and 2 up of the shape
    m = L.cover(L.sd_rbox(L.X - cx, L.Y - cy, 14, 20, 13))
    V.paint(img, m, (rgb(255, 120, 168), rgb(255, 214, 232)), cx - 14, cy - 2, ext=40)
    return bake(img, glow, m, (cx, cy))


def zed():
    """One Z, drawn at zs = 13; the firmware floats and scales it."""
    img, glow = blank()
    zx = zy = 240.0
    zs = 13
    m = V.polyline_mask([(zx - zs, zy - zs), (zx + zs, zy - zs), (zx - zs, zy + zs), (zx + zs, zy + zs)], 3.2)
    V.paint(img, m, COL["lilac"], zx, zy, ext=40)
    glow += m[..., None] * COL["lilac"][0] * 0.5
    return bake(img, glow, m, (zx, zy))


SPRITES = [
    ("RING_BLUE",    lambda: ring(COL["blue"], 54, 64, 19)),
    ("RING_WOW",     lambda: ring(COL["blue"], 58, 68, 18, gap=102)),
    ("RING_AQUA",    lambda: ring(COL["aqua"], 54, 64, 19)),
    ("RING_PERI_L",  lambda: ring(COL["peri"], 54, 62, 18, +1, rot=-4, lid_out=26, glint=1.25, gaze=(0, 8))),
    ("RING_PERI_R",  lambda: ring(COL["peri"], 54, 62, 18, -1, rot=-4, lid_out=26, glint=1.25, gaze=(0, 8))),
    ("RING_RED_L",   lambda: ring(COL["red"], 52, 58, 18, +1, lid_in=46, glint=0.8, gaze=(8, 6), inner_col=rgb(26, 8, 14))),
    ("RING_RED_R",   lambda: ring(COL["red"], 52, 58, 18, -1, lid_in=46, glint=0.8, gaze=(8, 6), inner_col=rgb(26, 8, 14))),
] + [(f"SPIRAL_{k}", (lambda k=k: spiral_eye(k))) for k in range(6)] + [
    ("HEART_PINK",   heart),
    ("ARCH_AQUA",    lambda: arch(COL["aqua"])),
    ("ARCH_DOWN_LILAC", lambda: arch_down(COL["lilac"])),
    ("BROW_SURP",    brow_surprised),
    ("BROW_SAD_L",   lambda: brow_sad(+1)),
    ("BROW_SAD_R",   lambda: brow_sad(-1)),
    ("BROW_THINK_L", lambda: brow_think(+1)),
    ("BROW_THINK_R", lambda: brow_think(-1)),
    ("HAND_CHIN",    hand_chin),
    ("BROW_ANGRY_L", lambda: brow_angry(+1)),
    ("BROW_ANGRY_R", lambda: brow_angry(-1)),
    ("CHEV_L",       lambda: chevron(+1)),
    ("CHEV_R",       lambda: chevron(-1)),
    ("SHADES",       shades),
    ("STAR_A",       lambda: star(24)),
    ("STAR_B",       lambda: star(19)),
    ("STAR_C",       lambda: star(22)),
    ("SPARKLE",      sparkle),
    ("TEAR",         tear),
    ("TONGUE",       tongue),
    ("Z",            zed),
]


def main():
    L.setup(2)
    baked = []
    glints = {}
    for name, fn in SPRITES:
        s = fn()
        baked.append((name, s))
        extra = ""
        if "glint" in s:
            g = s["glint"]
            key = f"GLINT_{int(round(g['r'] * 10))}"
            glints.setdefault(key, g["r"])
            g["name"] = key
            extra = f"  glint {key} at ({g['dx']:.1f},{g['dy']:.1f}) par {g['par']:.1f}"
        print(f"{name:16s} {s['w']:3d} x {s['h']:3d}  anchor offset ({s['ox']:4d},{s['oy']:4d}){extra}", flush=True)
    for key, r in glints.items():
        s = glint_sprite(r)
        baked.append((key, s))
        print(f"{key:16s} {s['w']:3d} x {s['h']:3d}", flush=True)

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

    lines = ["// Generated by pc/make_face_assets.py (visor look). Do not edit.", "#pragma once", "#include <stdint.h>", "",
             "struct SpriteInfo { uint16_t w, h; int16_t ox, oy; uint32_t off; };",
             "struct GlintInfo { int16_t spr; float dx, dy, par; };   // glint sprite (-1: none), centre relative to the eye anchor, free movement in px", "",
             "enum SpriteId {"]
    lines += [f"  SPR_{n}," for n, _, _ in table] + ["  SPR_COUNT", "};", "", "static const SpriteInfo SPRITE_TABLE[SPR_COUNT] = {"]
    lines += [f"  {{{s['w']}, {s['h']}, {s['ox']}, {s['oy']}, {off}}},  // {n}" for n, s, off in table] + ["};", ""]
    lines += ["static const GlintInfo GLINT_TABLE[SPR_COUNT] = {"]
    for n, s, off in table:
        g = s.get("glint")
        lines.append(f"  {{SPR_{g['name']}, {g['dx']:.2f}f, {g['dy']:.2f}f, {g['par']:.1f}f}},  // {n}" if g else f"  {{-1, 0, 0, 0}},  // {n}")
    lines += ["};", ""]
    ASSET_H.write_text("\n".join(lines))
    print(f"blob {len(blob) / 1024:.0f} KB, {len(table)} sprites")

    # contact sheet to check them by eye (alpha composite on the visor's dark navy, as on the board)
    cell = 190
    cols = 8
    rows = (len(baked) + cols - 1) // cols
    sheet = np.full((rows * (cell + 20), cols * cell, 3), 40, np.uint8)
    navy = np.array([14, 20, 38], np.float32) / 255
    for i, (name, s) in enumerate(baked):
        col = np.stack([((s["rgb"] >> 11) & 31).astype(np.float32) / 31, ((s["rgb"] >> 5) & 63).astype(np.float32) / 63,
                        (s["rgb"] & 31).astype(np.float32) / 31], -1)
        a = s["a"].astype(np.float32)[..., None] / 255
        out = navy * (1 - a) + col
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
