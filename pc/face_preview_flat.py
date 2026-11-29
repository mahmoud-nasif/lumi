#!/usr/bin/env python3
"""Lumi face, round 3: flat 2D, only the face on pure black. Three candidates, eleven faces each. PC preview, nothing is flashed.

    .venv/bin/python face_preview_flat.py stills   -> ../design/face_styles/flat/compare.png, cand{1,2,3}_sheet.png, PNG per face
    .venv/bin/python face_preview_flat.py laugh    -> ../design/face_styles/flat/laugh.gif (the three candidates laughing)

Candidates:  1 "Dots"   solid round eyes
             2 "Cartoon" white eyes with a coloured iris, pupil and one highlight dot
             3 "Line"   rounded line icons, no fills
Flat means: no gradients, no highlights, no glow. The mood only changes the colour.
Blush circles appear only on the emotional faces (love, wink).
"""
import math
import pathlib
import subprocess
import sys

import cv2
import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import face_preview_lumi as L  # noqa: E402  (shared helpers: setup, cover, sd_*, poly_mask, heart_pts, star_pts)

N = 480
OUT = pathlib.Path(__file__).resolve().parent.parent / "design" / "face_styles" / "flat"


def c(r, g, b):
    return np.array([r, g, b], np.float32) / 255.0


FLAT = {
    "cyan": c(64, 208, 255), "mint": c(84, 236, 196), "pink": c(255, 92, 148), "blue": c(92, 132, 255),
    "red": c(255, 98, 66), "lilac": c(168, 142, 255), "gold": c(255, 208, 72), "coral": c(255, 124, 152),
    "tongue": c(226, 72, 112), "tear": c(122, 202, 255), "blush": c(255, 140, 168), "ink": c(46, 50, 64),
    "ink2": c(88, 94, 116), "white": c(244, 247, 255), "black": c(6, 6, 10),
}


def pose(**kw):
    p = dict(R=28, gap=92, ey=208, lid_in=0, lid_out=0, kindL="dot", kindR="dot", pal="cyan", mouth="smile", curve=0.5, mw=30, my=292,
             brow_a=0, brow_dy=0, brow_rot=0, blush=False, tears=False, zzz=False, stars=False, tongue=False, shades=False, burst=False,
             gx=0.0, gy=0.0, ox=0.0, oy=0.0, mo=1.0, tph=0.0, sparkle=False)
    p.update(kw)
    return p


FACES = {
    "neutral": pose(),
    "happy":   pose(kindL="arch", kindR="arch", pal="mint", curve=1.0, mw=40, sparkle=True),
    "love":    pose(kindL="heart", kindR="heart", pal="pink", curve=0.9, mw=34, blush=True),
    "wow":     pose(R=38, kindL="wow", kindR="wow", mouth="o", my=312, brow_a=1, brow_dy=-12, burst=True, ey=206),
    "sad":     pose(pal="blue", lid_out=22, curve=-0.8, mw=28, brow_a=1, brow_rot=-16, brow_dy=2, tears=True, ey=214, my=300),
    "angry":   pose(pal="red", lid_in=24, lid_out=2, curve=-0.5, mw=28, brow_a=1, brow_rot=20, brow_dy=6, ey=210),
    "sleepy":  pose(pal="lilac", lid_in=28, lid_out=28, curve=0.1, mw=20, zzz=True, ey=214, my=300),
    "dizzy":   pose(R=32, kindL="spiral", kindR="spiral", mouth="wavy", mw=40, tongue=True, stars=True),
    "wink":    pose(kindR="arch", pal="mint", curve=0.9, mw=38, blush=True),
    "cool":    pose(shades=True, curve=0.6, mw=32, my=300),
    "laugh":   pose(kindL="chev", kindR="chev", pal="gold", mouth="D", my=290, tears=True, tph=0.35),
}
ORDER = list(FACES)


# ---------------------------------------------------------------- drawing helpers (flat)
def fill(img, mask, col, a=1.0):
    L.over(img, col, np.clip(mask * a, 0, 1))


def stroke_seg(pts, th, closed=False):
    """Mask of a rounded polyline."""
    m = np.zeros((L.S, L.S), np.uint8)
    arr = np.round(np.array(pts, np.float32) * L.SS).astype(np.int32)
    cv2.polylines(m, [arr], closed, 255, max(1, int(th * L.SS)), lineType=cv2.LINE_AA)
    for p in (arr[0], arr[-1]) if not closed else []:
        cv2.circle(m, tuple(int(v) for v in p), max(1, int(th * L.SS / 2)), 255, -1, lineType=cv2.LINE_AA)
    return m.astype(np.float32) / 255.0


def disc(cx, cy, r):
    return L.cover(np.hypot(L.X - cx, L.Y - cy) - r)


def ring(cx, cy, r, th):
    return L.cover(np.abs(np.hypot(L.X - cx, L.Y - cy) - r) - th / 2)


def lid_keep(cx, cy, R, inner, lid_in, lid_out):
    """1 where the eye shows, 0 above the (slanted) lid line."""
    if not (lid_in or lid_out):
        return 1.0
    t = np.clip(((L.X - cx) * inner + R) / (2 * R), 0, 1)
    y_lid = cy - R + lid_out + (lid_in - lid_out) * t
    return np.clip((L.Y - y_lid) * L.SS + 0.5, 0, 1)


def lid_edge(cx, cy, R, inner, lid_in, lid_out, th):
    """Stroke along the lid line, inside the eye circle (line style)."""
    if not (lid_in or lid_out):
        return 0.0
    xa, xb = cx - R, cx + R
    ya = cy - R + (lid_out if inner > 0 else lid_in)
    yb = cy - R + (lid_in if inner > 0 else lid_out)
    seg = L.cover(L.sd_segment(L.X, L.Y, xa, ya, xb, yb) - th / 2)
    return seg * np.clip((R + th / 2 - np.hypot(L.X - cx, L.Y - cy)) * L.SS, 0, 1)


def sparkle_pts(cx, cy, s):
    k = 0.2
    return [[cx, cy - s], [cx + s * k, cy - s * k], [cx + s, cy], [cx + s * k, cy + s * k], [cx, cy + s], [cx - s * k, cy + s * k], [cx - s, cy],
            [cx - s * k, cy - s * k]]


# ---------------------------------------------------------------- one face
def render(style, P):
    img = np.zeros((L.S, L.S, 3), np.float32)
    col = FLAT[P["pal"]]
    th = 9.0 if style == 3 else 0.0     # line weight for style 3
    ox, oy = P["ox"], P["oy"]
    R = P["R"]
    ey = P["ey"] + P["gy"] * 10 + oy
    gxo = P["gx"] * 14
    eyes = [(240 - P["gap"] + gxo + ox, +1, P["kindL"]), (240 + P["gap"] + gxo + ox, -1, P["kindR"])]

    # blush circles, only on the emotional faces
    if P["blush"]:
        for sx in (-1, 1):
            bx, by = 240 + sx * (P["gap"] + 38) + ox, ey + 64
            if style == 3:
                for k in range(3):
                    x0 = bx + (k - 1) * 13
                    fill(img, stroke_seg([[x0 - 4, by + 9], [x0 + 5, by - 9]], 5.0), FLAT["blush"])
            else:
                fill(img, disc(bx, by, 19), FLAT["blush"])

    for cx, inner, kind in eyes:
        if kind == "dot":
            keep = lid_keep(cx, ey, R, inner, P["lid_in"], P["lid_out"])
            if style == 1:
                fill(img, disc(cx, ey, R) * keep, col)
            elif style == 2:
                gxp, gyp = P["gx"] * 6, P["gy"] * 5
                fill(img, disc(cx, ey, R + 2) * keep, FLAT["white"])
                fill(img, disc(cx + gxp, ey + gyp, R - 8) * keep, col)
                fill(img, disc(cx + gxp, ey + gyp, R - 17) * keep, FLAT["black"])
                fill(img, disc(cx + gxp - 6, ey + gyp - 7, 4.4) * keep, FLAT["white"])
            else:
                fill(img, ring(cx, ey, R - 2, th) * keep, col)
                fill(img, lid_edge(cx, ey, R - 2, inner, P["lid_in"], P["lid_out"], th), col)
                if not (P["lid_in"] >= R):
                    fill(img, disc(cx + P["gx"] * 6, ey + P["gy"] * 5, 7.5) * keep, col)
        elif kind == "arch":
            m = L.cover(L.sd_arc(L.X, L.Y, cx, ey + 14, R * 0.95, math.pi + 0.30, 2 * math.pi - 0.30) - (th if style == 3 else 11) / 2 * (1.0 if style == 3 else 1.0))
            fill(img, m, col)
        elif kind == "heart":
            pts = L.heart_pts(cx, ey - 2, 2.35)
            if style == 3:
                fill(img, stroke_seg(pts, th, closed=True), col)
            else:
                fill(img, L.poly_mask(pts), col)
                if style == 2:
                    fill(img, disc(cx - 14, ey - 10, 4.4), FLAT["white"])
        elif kind == "wow":
            if style == 1:
                fill(img, disc(cx, ey, R), col)
                fill(img, L.poly_mask(sparkle_pts(cx, ey, R * 0.62)), FLAT["white"])
            elif style == 2:
                fill(img, disc(cx, ey, R + 2), FLAT["white"])
                fill(img, disc(cx, ey, R - 8), col)
                fill(img, L.poly_mask(sparkle_pts(cx, ey, R * 0.52)), FLAT["white"])
            else:
                fill(img, ring(cx, ey, R - 2, th), col)
                fill(img, stroke_seg(sparkle_pts(cx, ey, R * 0.55), th * 0.55, closed=True), col)
        elif kind == "spiral":
            sd = L.spiral_d(L.X, L.Y, cx, ey, 11.0, 0.0 if inner > 0 else 1.2)
            inside = disc(cx, ey, R)
            line = L.cover(sd - 2.6) * inside
            if style == 1:
                fill(img, inside, col)
                fill(img, line, FLAT["black"])
            elif style == 2:
                fill(img, disc(cx, ey, R + 2), FLAT["white"])
                fill(img, L.cover(sd - 2.6) * disc(cx, ey, R), FLAT["black"])
            else:
                fill(img, L.cover(sd - 2.4) * disc(cx, ey, R + 3), col)
        elif kind == "chev":
            s_ = inner   # left eye ">", right eye "<"
            pts = [[cx - 15 * s_, ey - 18], [cx + 13 * s_, ey], [cx - 15 * s_, ey + 18]]
            fill(img, stroke_seg(pts, 11.0 if style != 3 else 9.0), col)

    # brows
    if P["brow_a"] > 0:
        for cx, inner, kind in eyes:
            r_ = math.radians(P["brow_rot"]) * (-inner)
            bx, by = cx, ey - R - 20 + P["brow_dy"]
            dx, dy = 20 * math.cos(r_), 20 * math.sin(r_)
            fill(img, stroke_seg([[bx - dx, by - dy], [bx + dx, by + dy]], 8.0 if style != 3 else 7.0), col)

    # sunglasses replace the eyes
    if P["shades"]:
        img[:] = 0
        for sx in (-1, 1):
            cx = 240 + sx * 92 + ox
            lens = L.cover(L.sd_rbox(L.X - cx, L.Y - ey, 52, 34, 20))
            if style == 3:
                fill(img, np.clip(L.cover(np.abs(L.sd_rbox(L.X - cx, L.Y - ey, 52, 34, 20)) - th / 2), 0, 1), col)
                fill(img, stroke_seg([[cx - 20, ey + 12], [cx + 4, ey - 12]], 5.0), col)
            else:
                fill(img, lens, FLAT["ink"] if style == 1 else FLAT["black"] * 0 + c(24, 26, 34))
                if style == 2:
                    fill(img, np.clip(L.cover(np.abs(L.sd_rbox(L.X - cx, L.Y - ey, 52, 34, 20)) - 2.5), 0, 1), FLAT["white"])
                fill(img, stroke_seg([[cx - 30, ey + 10], [cx - 6, ey - 14]], 7.0) * lens, FLAT["ink2"])
                fill(img, stroke_seg([[cx - 12, ey + 14], [cx + 12, ey - 10]], 4.0) * lens, FLAT["ink2"])
        fill(img, stroke_seg([[240 - 40 + ox, ey - 12], [240 + 40 + ox, ey - 12]], 6.0 if style != 3 else th * 0.8), col if style == 3 else FLAT["ink2"])

    # props: tears, stars, zzz, burst
    if P["tears"]:
        def drop(tx, ty, sz, al=1.0):
            circ = L.cover(np.hypot(L.X - tx, L.Y - ty) - sz)
            tip = L.poly_mask([[tx - sz * 0.9, ty - sz * 0.35], [tx + sz * 0.9, ty - sz * 0.35], [tx, ty - sz * 2.5]])
            m = np.maximum(circ, tip)
            if style == 3:
                k = np.ones((3, 3), np.uint8)
                n = max(1, int(1.2 * L.SS))
                edge = np.clip(cv2.dilate(m, k, iterations=n) - cv2.erode(m, k, iterations=n), 0, 1)
                fill(img, edge, FLAT["tear"], al)
            else:
                fill(img, m, FLAT["tear"], al)
        if P["tph"] == 0.0:                                   # sad: one tear under the left eye
            drop(240 - P["gap"] - 16 + ox, ey + R + 22, 9)
        else:                                                 # joy tears fly outwards
            ph = P["tph"]
            for sx in (-1, 1):
                for k, (dx, dy, sz) in enumerate(((0.0, 0.0, 12), (16.0, -20.0, 9))):
                    q = (ph + 0.5 * k) % 1.0
                    tx = 240 + sx * (P["gap"] + R + 2 + dx + 26 * q) + ox
                    ty = ey + 6 + dy + 46 * q * q - 18 * q
                    drop(tx, ty, sz, al=1 - q ** 3)
    if P["stars"]:
        for an, Rr in ((0.3, 22), (2.4, 18), (4.5, 20)):
            sx_, sy_ = 240 + 112 * math.cos(an) + ox, 100 + 20 * math.sin(an) + oy
            pts = L.star_pts(sx_, sy_, Rr * (1 + 0.2 * math.sin(an)))
            if style == 3:
                fill(img, stroke_seg(pts, 5.0, closed=True), FLAT["gold"])
            else:
                fill(img, L.poly_mask(pts), FLAT["gold"])
    if P["zzz"]:
        for zx, zy, zs in ((330, 140, 10), (366, 104, 14), (410, 62, 19)):
            pts = [[zx - zs, zy - zs], [zx + zs, zy - zs], [zx - zs, zy + zs], [zx + zs, zy + zs]]
            fill(img, stroke_seg(pts, 5.0), col)
    if P["burst"]:
        for an in (-146, -124, -102, -78, -56, -34):
            a_ = math.radians(an)
            p0 = [240 + 150 * math.cos(a_) + ox, 214 + 150 * math.sin(a_)]
            p1 = [240 + 182 * math.cos(a_) + ox, 214 + 182 * math.sin(a_)]
            fill(img, stroke_seg([p0, p1], 6.0), FLAT["gold"])
    if P["sparkle"]:
        for cx, inner, kind in eyes:
            fill(img, L.poly_mask(sparkle_pts(cx + 34, ey - 44, 13)), FLAT["white"])

    # mouth
    mx, my = 240 + P["gx"] * 6 + ox, P["my"] + P["gy"] * 6 + oy
    mw = P["mw"]
    mth = 8.0 if style == 3 else 7.5
    kind = P["mouth"]
    if kind == "o":
        rx, ry = 19, 27
        d = (np.hypot((L.X - mx) / rx, (L.Y - my) / ry) - 1) * min(rx, ry)
        if style == 3:
            fill(img, L.cover(np.abs(d) - mth / 2), FLAT["coral"])
        else:
            fill(img, L.cover(d), FLAT["coral"])
    elif kind == "D":
        rx, ry = 36 * P["mo"], 40 * (0.55 + 0.45 * P["mo"])
        cy_ = my - 8
        d_e = (np.hypot((L.X - mx) / rx, (L.Y - cy_) / ry) - 1) * min(rx, ry)
        d_d = np.maximum(d_e, cy_ - L.Y)
        if style == 3:
            fill(img, L.cover(np.abs(d_d) - mth / 2), FLAT["coral"])
            tg = (np.hypot((L.X - mx) / (rx * 0.55), (L.Y - cy_ - ry * 0.78) / (ry * 0.38)) - 1) * min(rx * 0.55, ry * 0.38)
            fill(img, L.cover(np.abs(tg) - 2.2) * L.cover(d_d + 3), FLAT["coral"])
        else:
            fill(img, L.cover(d_d), FLAT["coral"])
            tg = (np.hypot((L.X - mx) / (rx * 0.62), (L.Y - cy_ - ry * 0.80) / (ry * 0.42)) - 1) * min(rx * 0.62, ry * 0.42)
            fill(img, L.cover(tg) * L.cover(d_d + 1.5), FLAT["tongue"])
    else:
        xc = np.clip(L.X, mx - mw, mx + mw)
        u = (xc - mx) / mw
        if kind == "wavy":
            f = my + 7 * np.sin(u * 7.0)
        else:
            f = my + P["curve"] * 24 * (1 - u * u)
        if P["tongue"]:
            fill(img, L.cover(L.sd_rbox(L.X - (mx + 13), L.Y - (my + 22), 14, 20, 13)) if style != 3 else
                 L.cover(np.abs(L.sd_rbox(L.X - (mx + 13), L.Y - (my + 22), 14, 20, 13)) - 2.0), FLAT["tongue"] if style != 3 else FLAT["coral"])
        fill(img, L.cover(np.hypot(L.X - xc, L.Y - f) - mth / 2), FLAT["coral"])

    out = np.clip(img, 0, 1)
    out = cv2.resize(out, (N, N), interpolation=cv2.INTER_AREA) if L.SS != 1 else out
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float32)
    mask = np.clip(N / 2 - np.hypot(xx + 0.5 - N / 2, yy + 0.5 - N / 2), 0, 1)[..., None]
    return ((out * mask) * 255 + 0.5).astype(np.uint8)


# ---------------------------------------------------------------- sheets
def label(canvas, text, x, y, scale=0.6):
    cv2.putText(canvas, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, scale, (225, 225, 230), 1, cv2.LINE_AA)


def sheet(images, cols, cell, pad=10):
    rows = (len(ORDER) + cols - 1) // cols
    W, H = cols * (cell + pad) + pad, rows * (cell + pad + 26) + pad
    cv = np.full((H, W, 3), 22, np.uint8)
    for i, n in enumerate(ORDER):
        r, cc = divmod(i, cols)
        x0, y0 = pad + cc * (cell + pad), pad + r * (cell + pad + 26)
        cv[y0 + 26:y0 + 26 + cell, x0:x0 + cell] = cv2.resize(images[n], (cell, cell), interpolation=cv2.INTER_AREA)
        label(cv, n, x0 + 6, y0 + 19)
    return cv


def compare(all_images, cell=184, pad=8, side=120):
    W = side + len(ORDER) * (cell + pad) + pad
    H = 30 + 3 * (cell + pad) + pad
    cv = np.full((H, W, 3), 22, np.uint8)
    for j, n in enumerate(ORDER):
        label(cv, n, side + j * (cell + pad) + 50, 20, 0.5)
    names = {1: "1 Dots", 2: "2 Cartoon", 3: "3 Line"}
    for s in (1, 2, 3):
        y0 = 30 + (s - 1) * (cell + pad) + pad
        label(cv, names[s], 8, y0 + cell // 2, 0.6)
        for j, n in enumerate(ORDER):
            x0 = side + j * (cell + pad)
            cv[y0:y0 + cell, x0:x0 + cell] = cv2.resize(all_images[s][n], (cell, cell), interpolation=cv2.INTER_AREA)
    return cv


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "stills"
    OUT.mkdir(parents=True, exist_ok=True)
    L.setup(2)
    if mode == "stills":
        allimg = {}
        for s in (1, 2, 3):
            allimg[s] = {}
            for n in ORDER:
                allimg[s][n] = render(s, FACES[n])
                cv2.imwrite(str(OUT / f"c{s}_{n}.png"), allimg[s][n][..., ::-1])
            cv2.imwrite(str(OUT / f"cand{s}_sheet.png"), sheet(allimg[s], 6, 250)[..., ::-1])
            print("candidate", s, "done", flush=True)
        cv2.imwrite(str(OUT / "compare.png"), compare(allimg)[..., ::-1])
        print("wrote", OUT / "compare.png")
    else:
        fps, frames = 24, 36
        tmp = OUT / "frames"
        tmp.mkdir(exist_ok=True)
        for old in tmp.glob("*.png"):
            old.unlink()
        for i in range(frames):
            t = i / fps
            P = dict(FACES["laugh"])
            P["oy"] = 5.0 * math.sin(2 * math.pi * 6 * t)
            P["ox"] = 3.0 * math.sin(2 * math.pi * 3 * t + 1.0)
            P["mo"] = 0.78 + 0.22 * math.sin(2 * math.pi * 6 * t + 0.6)
            P["tph"] = (t * 1.5) % 1.0 or 0.01
            row = [cv2.resize(render(s, P), (240, 240), interpolation=cv2.INTER_AREA) for s in (1, 2, 3)]
            cv2.imwrite(str(tmp / f"f{i:03d}.png"), np.concatenate(row, axis=1)[..., ::-1])
        gif = OUT / "laugh.gif"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", str(tmp / "f%03d.png"), "-vf",
                        "split[a][b];[a]palettegen=max_colors=64[p];[b][p]paletteuse=dither=none", "-loop", "0", str(gif)], check=True)
        for old in tmp.glob("*.png"):
            old.unlink()
        tmp.rmdir()
        print("wrote", gif, gif.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
