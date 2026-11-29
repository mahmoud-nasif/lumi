#!/usr/bin/env python3
"""Eye rework, comparison only (PC preview, nothing is flashed, nothing in firmware/ or the sprite pipeline changes).

    .venv/bin/python face_eyes_rework.py  ->  ../design/face_styles/lumi/eye_rework_compare.png (+ one PNG per cell in eye_rework/)

Columns: the emoji reference (sad, angry), the face as it is now, then three ways to make the eyes less empty:
  A  iris   glass eye with an iris, a dark pupil and two glints inside it
  B  ring   hollow glass ring with a glossy ball inside (the ball is clipped by the lid, so it can hide under it)
  C  shape  no inner detail: the eye changes shape and size per emotion (rounder and bigger for sad, a flat blade for angry)
Sad and angry brows (A, B, C): curved, tapered, drawn as in the reference emoji. The angry smoke is left out of these candidates.
Same glass material and palettes as the board's sprites (face_preview_lumi.py).
"""
import math
import pathlib
import sys

import cv2
import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import face_preview_lumi as L  # noqa: E402

OUT_DIR = HERE.parent / "design" / "face_styles" / "lumi"
REF_SAD = HERE.parent / "lab" / "inspiration" / "eyes_sad_ref.png"      # private reference images;
REF_ANGRY = HERE.parent / "lab" / "inspiration" / "eyes_angry_ref.png"  # a grey cell when absent
CX = {+1: 140.0, -1: 340.0}   # key = inner direction: +1 left eye (its inner side faces +x), -1 right eye


# ---------------------------------------------------------------- shapes
def eye_d(cx, cy, a, b, rad, rot, inner, lid_in, lid_out):
    """Signed distance of an eye: rounded box, rotated so the inner side goes down by `rot` degrees, cut by a lid line."""
    th = math.radians(rot * inner)
    dx, dy = L.X - cx, L.Y - cy
    u = dx * math.cos(th) + dy * math.sin(th)
    v = -dx * math.sin(th) + dy * math.cos(th)
    d = L.sd_rbox(u, v, a, b, rad)
    if lid_in or lid_out:
        t = np.clip((u * inner + a) / (2 * a), 0, 1)
        lid = -b + lid_out + (lid_in - lid_out) * t - v
        k = 30.0
        h = np.maximum(k - np.abs(d - lid), 0) / k
        d = np.maximum(d, lid) + h * h * k * 0.25
    return d


def window(pts, pad):
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    s = L.SS
    return (slice(max(int((min(ys) - pad) * s), 0), min(int((max(ys) + pad) * s), L.S)),
            slice(max(int((min(xs) - pad) * s), 0), min(int((max(xs) + pad) * s), L.S)))


def tapered_curve(p0, c, p2, r0, r1, n=26):
    """Mask of a quadratic Bezier stroke whose half width goes from r0 (at p0) to r1 (at p2)."""
    t = np.linspace(0, 1, n)
    pts = [((1 - u) ** 2 * p0[0] + 2 * (1 - u) * u * c[0] + u * u * p2[0],
            (1 - u) ** 2 * p0[1] + 2 * (1 - u) * u * c[1] + u * u * p2[1]) for u in t]
    rad = r0 + (r1 - r0) * t
    ws = window(pts, max(r0, r1) + 3)
    px, py = L.X[ws], L.Y[ws]
    d = np.full(px.shape, 1e9, np.float32)
    for i in range(n - 1):
        (x0, y0), (x1, y1) = pts[i], pts[i + 1]
        vx, vy = x1 - x0, y1 - y0
        tt = np.clip(((px - x0) * vx + (py - y0) * vy) / (vx * vx + vy * vy + 1e-6), 0, 1)
        r = rad[i] + tt * (rad[i + 1] - rad[i])
        d = np.minimum(d, np.hypot(px - (x0 + tt * vx), py - (y0 + tt * vy)) - r)
    m = np.zeros((L.S, L.S), np.float32)
    m[ws] = L.cover(d)
    return m


def canvas():
    return np.zeros((L.S, L.S, 3), np.float32), np.zeros((L.S, L.S, 3), np.float32)


def finish(img, glow, gain=1.0):
    return L.finish(img, glow, gain)


# ---------------------------------------------------------------- pieces
def glossy_clipped(img, glow, disc, clip, pal, bevel, emit=0.35, bloom_scale=0.6):
    top, bot, rim, bloom = L.PAL[pal]
    tmp = img.copy()
    g2 = np.zeros_like(glow)
    L.glossy(tmp, g2, disc, top, bot, bevel, rim, bloom * bloom_scale, emit=emit)
    w = clip[..., None]
    img[:] = img * (1 - w) + tmp * w
    glow += g2 * w


def eye_iris(img, glow, pal, d, spec, cx, cy, inner):
    """A: glass eye (shape d) with an iris, a dark pupil and two glints."""
    top, bot, rim, bloom = L.PAL[pal]
    m = L.cover(d)
    L.glossy(img, glow, m, top, bot, min(spec["a"], spec["b"]) * 0.95, rim, bloom)
    R, pr = spec["iris"], spec["pupil"]
    ix, iy = cx + spec["ox"] * inner, cy + spec["oy"]
    r = np.hypot(L.X - ix, L.Y - iy)
    tt = np.clip(r / R, 0, 1)[..., None] ** 1.6
    col = (bot * 0.62)[None, None, :] * (1 - tt) + (bot * 0.16)[None, None, :] * tt
    disc = L.cover(r - R) * m
    L.over(img, col, disc)
    L.over(img, L.rgb(5, 7, 16), L.cover(r - pr) * m)
    k = spec.get("glint", 1.0)
    g1 = L.cover(np.hypot(L.X - (ix - 0.36 * R), L.Y - (iy - 0.40 * R)) - 0.27 * R * k) * m
    g2 = L.cover(np.hypot(L.X - (ix + 0.40 * R), L.Y - (iy + 0.38 * R)) - 0.12 * R * k) * m
    L.over(img, L.rgb(255, 255, 255), np.maximum(g1, g2) * 0.96)
    if spec.get("wet"):                                   # sad: a thin bright crescent at the bottom of the iris
        cres = L.cover(np.abs(np.hypot(L.X - ix, L.Y - iy) - 0.80 * R)) * L.sstep(0.25 * R, 0.75 * R, L.Y - iy) * m
        L.over(img, L.rgb(190, 215, 255), cres * 0.45)
    return m


def eye_ring(img, glow, pal, d, spec, cx, cy, inner):
    """B: hollow glass ring, dark inside, a glossy ball inside that the lid can cover."""
    top, bot, rim, bloom = L.PAL[pal]
    t = spec["ring"]
    outer = L.cover(d)
    inside = L.cover(d + t)
    L.over(img, bot * 0.10, inside)
    ring = np.clip(outer - inside, 0, 1)
    L.glossy(img, glow, ring, top, bot, t * 0.9, rim, bloom, emit=0.3)
    R = spec["ball"]
    bx, by = cx + spec["ox"] * inner, cy + spec["oy"]
    disc = L.cover(np.hypot(L.X - bx, L.Y - by) - R)
    glossy_clipped(img, glow, disc, inside, pal, R * 0.95, bloom_scale=0.5)
    return outer


def eye_shape(img, glow, pal, d, spec):
    """C: glass eye, nothing inside (shape and size carry the emotion)."""
    top, bot, rim, bloom = L.PAL[pal]
    L.glossy(img, glow, L.cover(d), top, bot, min(spec["a"], spec["b"]) * 0.95, rim, bloom)


def brow(img, glow, pal, p0, c, p2, r0, r1):
    top, bot, rim, bloom = L.PAL[pal]
    m = tapered_curve(p0, c, p2, r0, r1)
    L.glossy(img, glow, m, top, bot, max(r0, r1), rim, bloom, emit=0.2)


def mouth(img, glow, mx, my, hw, curve, th_mid, th_end, pal="coral"):
    top, bot, rim, bloom = L.PAL[pal]
    xc = np.clip(L.X, mx - hw, mx + hw)
    u = (xc - mx) / hw
    f = my + curve * 24 * (1 - u * u)
    th = th_end + (th_mid - th_end) * (1 - u * u)
    m = L.cover(np.hypot(L.X - xc, L.Y - f) - th)
    L.glossy(img, glow, m, top, bot, th_mid, rim, bloom, emit=0.25)


def tear(img, glow, x, y):
    circ = L.cover(np.hypot(L.X - x, L.Y - y) - 11)
    tip = L.poly_mask([[x - 9.5, y - 4], [x + 9.5, y - 4], [x, y - 26]])
    L.glossy(img, glow, np.maximum(circ, tip), L.rgb(210, 235, 255), L.rgb(70, 140, 255), 9,
             L.rgb(200, 230, 255), L.rgb(60, 130, 255), emit=0.25)


# ---------------------------------------------------------------- emotions: eye specs per variant
# a, b half size of the eye; rad corner radius; rot tilt (inner side down); lid_in/lid_out lid depth at the inner/outer end;
# dy shift down; A: iris, pupil, ox (towards the inner side), oy, glint, wet; B: ring, ball, ox, oy.
EYES = {
    "neutral": {
        "A": dict(a=46, b=68, rad=44, rot=0, lid_in=0, lid_out=0, dy=0, iris=33, pupil=16, ox=0, oy=6),
        "B": dict(a=46, b=68, rad=44, rot=0, lid_in=0, lid_out=0, dy=0, ring=9, ball=29, ox=0, oy=8),
        "C": dict(a=46, b=68, rad=44, rot=0, lid_in=0, lid_out=0, dy=0),
    },
    "sad": {
        "A": dict(a=48, b=66, rad=46, rot=-4, lid_in=0, lid_out=26, dy=12, iris=38, pupil=15, ox=2, oy=12, glint=1.25, wet=True),
        "B": dict(a=48, b=66, rad=46, rot=-4, lid_in=0, lid_out=26, dy=12, ring=8, ball=32, ox=2, oy=16),
        "C": dict(a=54, b=60, rad=54, rot=-8, lid_in=0, lid_out=34, dy=14),
    },
    "angry": {
        "A": dict(a=46, b=56, rad=40, rot=0, lid_in=46, lid_out=0, dy=8, iris=29, pupil=13, ox=6, oy=8, glint=0.8),
        "B": dict(a=46, b=56, rad=40, rot=0, lid_in=46, lid_out=0, dy=8, ring=9, ball=26, ox=8, oy=10),
        "C": dict(a=52, b=42, rad=16, rot=12, lid_in=34, lid_out=-4, dy=14),
    },
}
PALS = {"neutral": "cyan", "sad": "blue", "angry": "red"}


def face(emo, var):
    img, glow = canvas()
    pal = PALS[emo]
    spec_all = EYES[emo][var]
    top, bot, rim, bloom = L.PAL[pal]
    ey = 204 + spec_all["dy"]
    for inner in (+1, -1):
        cx = CX[inner]
        s = dict(spec_all)
        d = eye_d(cx, ey, s["a"], s["b"], s["rad"], s["rot"], inner, s["lid_in"], s["lid_out"])
        if var == "A":
            eye_iris(img, glow, pal, d, s, cx, ey, inner)
        elif var == "B":
            eye_ring(img, glow, pal, d, s, cx, ey, inner)
        else:
            eye_shape(img, glow, pal, d, s)

        a, b = s["a"], s["b"]
        if emo == "sad":
            # inner end high, outer end low, bowed upwards (from the sad emoji)
            ytop = ey - b - 24
            p0 = (cx + inner * 50, ytop - 14)
            p2 = (cx - inner * 46, ytop + 20)
            c = (cx + inner * 16, ytop - 24)
            brow(img, glow, pal, p0, c, p2, 4.4, 4.0)
        elif emo == "angry":
            # thick, outer end high, inner end low, lying right on the lid line
            y_out = ey - b + s["lid_out"] - 18
            y_in = ey - b + s["lid_in"] - 12
            p0 = (cx - inner * (a + 8), y_out)
            p2 = (cx + inner * (a * 0.95), y_in)
            c = ((p0[0] + p2[0]) / 2 - inner * 4, (p0[1] + p2[1]) / 2 - 7)
            brow(img, glow, pal, p0, c, p2, 6.0, 9.5)

    if emo == "neutral":
        mouth(img, glow, 240, 332, 34, 0.35, 3.8, 3.8)
    elif emo == "sad":
        mouth(img, glow, 240, 356, 40, -0.95, 6.0, 3.6)
        tear(img, glow, CX[+1] - 20, ey + spec_all["b"] + 26)
    else:
        mouth(img, glow, 240, 362, 42, -1.0, 9.0, 6.0)
    return finish(img, glow, 1.15 if emo == "angry" else 1.0)


# ---------------------------------------------------------------- sheet
def ref_cell(path, crop, size):
    if not pathlib.Path(path).is_file():
        return np.full((size, size, 3), 30, np.uint8)
    im = cv2.imread(str(path))
    y0, y1, x0, x1 = crop
    im = im[y0:y1, x0:x1]
    h, w = im.shape[:2]
    s = size / max(h, w)
    im = cv2.resize(im, (int(w * s), int(h * s)), interpolation=cv2.INTER_CUBIC)
    cell = np.full((size, size, 3), 235, np.uint8)
    oy, ox = (size - im.shape[0]) // 2, (size - im.shape[1]) // 2
    cell[oy:oy + im.shape[0], ox:ox + im.shape[1]] = im
    return cell[..., ::-1].copy()   # to RGB like the rendered faces


def main():
    L.setup(2)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cells_dir = OUT_DIR / "eye_rework"
    cells_dir.mkdir(exist_ok=True)
    rows = ["neutral", "sad", "angry"]
    cols = ["reference", "now", "A  iris", "B  hollow + ball", "C  shape + size"]
    cell, pad, head = 320, 10, 30
    sheet = np.full((len(rows) * (cell + pad + head) + pad + 34, len(cols) * (cell + pad) + pad + 70, 3), 22, np.uint8)
    for j, name in enumerate(cols):
        cv2.putText(sheet, name, (70 + pad + j * (cell + pad) + 6, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.62, (230, 230, 235), 1, cv2.LINE_AA)
    for i, emo in enumerate(rows):
        y0 = 34 + pad + i * (cell + pad + head)
        cv2.putText(sheet, emo, (8, y0 + head + cell // 2), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (230, 230, 235), 1, cv2.LINE_AA)
        imgs = []
        if emo == "sad":
            imgs.append(ref_cell(REF_SAD, (18, 152, 38, 174), cell))
        elif emo == "angry":
            imgs.append(ref_cell(REF_ANGRY, (0, 245, 0, 248), cell))
        else:
            imgs.append(np.full((cell, cell, 3), 30, np.uint8))
        now = L.STILLS[emo]
        imgs.append(cv2.resize(L.render(now), (cell, cell), interpolation=cv2.INTER_AREA))
        for var in "ABC":
            print("render", emo, var, flush=True)
            full = face(emo, var)
            cv2.imwrite(str(cells_dir / f"{emo}_{var}.png"), full[..., ::-1])
            imgs.append(cv2.resize(full, (cell, cell), interpolation=cv2.INTER_AREA))
        for j, im in enumerate(imgs):
            x0 = 70 + pad + j * (cell + pad)
            sheet[y0 + head:y0 + head + cell, x0:x0 + cell] = im
    out = OUT_DIR / "eye_rework_compare.png"
    cv2.imwrite(str(out), sheet[..., ::-1])
    print("wrote", out)


if __name__ == "__main__":
    main()
