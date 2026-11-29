#!/usr/bin/env python3
"""Visor style: all emotions in the look of the inspiration image (round ring eyes with a dark interior and one glint, a small solid
crescent mouth in the ring colour, dark glossy visor behind). PC preview only, nothing is flashed, firmware and sprites are untouched.

    .venv/bin/python face_visor_style.py  ->  ../design/face_styles/lumi/visor_all.png (+ one PNG per emotion in visor/)

Reuses the helpers of face_preview_lumi.py (coordinates, signed distances, masks) and the curve brush of face_eyes_rework.py.
"""
import math
import pathlib
import sys

import cv2
import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import face_preview_lumi as L  # noqa: E402
import face_eyes_rework as R  # noqa: E402

OUT_DIR = HERE.parent / "design" / "face_styles" / "lumi"
REF = HERE.parent / "lab" / "inspiration" / "visor_ref.png"  # private reference image; a grey cell when absent
BG_STREAKS = False       # the two soft reflections in the top corners of the visor (set False for a flat dark background)

# colour pairs (body, light edge), measured by eye from the inspiration image for blue
rgb = L.rgb
COL = {
    "blue":   (rgb(108, 182, 244), rgb(214, 236, 255)),
    "aqua":   (rgb(104, 220, 228), rgb(206, 255, 250)),
    "pink":   (rgb(255, 120, 168), rgb(255, 214, 232)),
    "peri":   (rgb(118, 146, 238), rgb(204, 214, 255)),
    "red":    (rgb(255, 96, 82), rgb(255, 196, 176)),
    "lilac":  (rgb(168, 140, 255), rgb(224, 212, 255)),
    "gold":   (rgb(255, 204, 86), rgb(255, 240, 190)),
    "white":  (rgb(236, 242, 255), rgb(255, 255, 255)),
}
INNER = rgb(11, 17, 31)          # inside of the eyes
EY = 222.0
GAP = 96.0


# ---------------------------------------------------------------- brushes
def dist_px(m):
    return cv2.distanceTransform((m > 0.5).astype(np.uint8), cv2.DIST_L2, 3) / L.SS


def paint(img, m, col, cx, cy, ext=70.0, dm=None, rim=True):
    """Fill a mask with the soft two-tone look: body colour, lighter to the lower right, a thin white rim on the lower-right edge."""
    dist = dist_px(m if dm is None else dm)
    f = np.clip(0.5 + ((L.X - cx) * 0.45 + (L.Y - cy) * 0.9) / ext, 0, 1)
    mid, light = col
    c = mid[None, None, :] + (light - mid)[None, None, :] * (f ** 1.4 * 0.55)[..., None]
    if rim:
        w = (L.sstep(3.4, 0.6, dist) * f ** 1.2 * 0.85)[..., None]
        c = c * (1 - w) + w
    L.over(img, c, m)


def eye_sd(cx, cy, a, b, rot, inner, lid_in, lid_out):
    """Ellipse with an optional lid line (inner/outer depth) and a tilt (inner side down)."""
    th = math.radians(rot * inner)
    dx, dy = L.X - cx, L.Y - cy
    u = dx * math.cos(th) + dy * math.sin(th)
    v = -dx * math.sin(th) + dy * math.cos(th)
    d = (np.hypot(u / a, v / b) - 1.0) * min(a, b)
    if lid_in or lid_out:
        t = np.clip((u * inner + a) / (2 * a), 0, 1)
        lid = -b + lid_out + (lid_in - lid_out) * t - v
        k = 26.0
        h = np.maximum(k - np.abs(d - lid), 0) / k
        d = np.maximum(d, lid) + h * h * k * 0.25
    return d


def ring_eye(img, glow, d, cx, cy, a, b, col, w=19.0, gaze=(0.0, 0.0), glint=1.0, interior=None, inner_col=INNER):
    """The look of the inspiration: coloured ring, dark inside, one round glint upper left."""
    outer = L.cover(d)
    inside = np.clip(dist_px(outer) - w + 0.5, 0, 1) * outer
    ring = np.clip(outer - inside, 0, 1)
    paint(img, ring, col, cx, cy, ext=b * 1.6, dm=outer)
    base = np.broadcast_to(inner_col[None, None, :], img.shape).copy()
    low = L.sstep(cy - b * 0.2, cy + b * 0.9, L.Y)[..., None]
    base += (rgb(26, 42, 78) - inner_col)[None, None, :] * low * 0.35          # faint lift at the bottom
    if interior is not None:
        base = interior(base)
    L.over(img, base, inside)
    if glint > 0:
        ai, bi = a - w, b - w
        gx, gy = cx + gaze[0] - 0.30 * ai, cy + gaze[1] - 0.32 * bi
        g = L.cover(np.hypot(L.X - gx, L.Y - gy) - 0.30 * ai * glint) * inside
        L.over(img, np.array([1, 1, 1], np.float32), g * 0.98)
    glow += outer[..., None] * col[0] * 0.5
    return outer, inside


def crescent(img, glow, mx, my, hw, K, th_end, col):
    """Solid mouth like the inspiration: flat edge on one side, curved on the other. K > 0 smile, K < 0 frown."""
    xc = np.clip(L.X, mx - hw, mx + hw)
    u = (xc - mx) / hw
    f = my + K * (1 - u * u)
    th = th_end + abs(K) * 0.5 * (1 - u * u)
    m = L.cover(np.hypot(L.X - xc, L.Y - f) - th)
    paint(img, m, col, mx, my, ext=40)
    glow += m[..., None] * col[0] * 0.5
    return m


def stroke(img, glow, p0, c, p2, r0, r1, col, cx=None, cy=None):
    m = R.tapered_curve(p0, c, p2, r0, r1)
    paint(img, m, col, cx if cx is not None else (p0[0] + p2[0]) / 2, cy if cy is not None else (p0[1] + p2[1]) / 2, ext=50)
    glow += m[..., None] * col[0] * 0.5
    return m


def polyline_mask(pts, th):
    d = np.full((L.S, L.S), 1e9, np.float32)
    for p0, p1 in zip(pts[:-1], pts[1:]):
        d = np.minimum(d, L.sd_segment(L.X, L.Y, p0[0], p0[1], p1[0], p1[1]))
    return L.cover(d - th)


def droplet(img, x, y, s=1.0):
    circ = L.cover(np.hypot(L.X - x, L.Y - y) - 11 * s)
    tip = L.poly_mask([[x - 9.5 * s, y - 4 * s], [x + 9.5 * s, y - 4 * s], [x, y - 26 * s]])
    m = np.maximum(circ, tip)
    paint(img, m, (rgb(150, 205, 255), rgb(225, 242, 255)), x, y, ext=30)
    L.over(img, np.array([1, 1, 1], np.float32), L.cover(np.hypot(L.X - (x - 3.5 * s), L.Y - (y - 2 * s)) - 3.0 * s) * 0.9)


def sparkle(img, glow, x, y, sz):
    m = L.poly_mask([[x, y - sz], [x + sz * 0.17, y - sz * 0.17], [x + sz, y], [x + sz * 0.17, y + sz * 0.17],
                     [x, y + sz], [x - sz * 0.17, y + sz * 0.17], [x - sz, y], [x - sz * 0.17, y - sz * 0.17]])
    L.over(img, np.array([1, 1, 1], np.float32), m * 0.95)
    glow += m[..., None] * rgb(200, 235, 255) * 0.5


def blush(img, cx, cy, k=0.30):
    L.over(img, rgb(255, 120, 168), np.exp(-(np.hypot(L.X - cx, L.Y - cy) / 28.0) ** 2) * k)


def background():
    img = np.zeros((L.S, L.S, 3), np.float32)
    r = np.hypot(L.X - 240, L.Y - 250) / 260.0
    img[:] = (rgb(8, 12, 24)[None, None, :] + (rgb(20, 29, 50) - rgb(8, 12, 24))[None, None, :] * np.clip(1 - r, 0, 1)[..., None] ** 1.3)
    if BG_STREAKS:
        for a0, a1, th in ((math.radians(208), math.radians(246), 5.5), (math.radians(292), math.radians(326), 5.5)):
            d = L.sd_arc(L.X, L.Y, 240, 240, 206, a0, a1)
            m = L.blur(L.cover(d - th), 2.0)
            L.over(img, rgb(88, 108, 150), m * 0.30)
    return img


def finish(img, glow):
    bl = L.blur(glow, 12) * 0.22 + L.blur(glow, 4) * 0.12
    out = np.clip(img + bl, 0, 1)
    out = cv2.resize(out, (L.N, L.N), interpolation=cv2.INTER_AREA)
    yy, xx = np.mgrid[0:L.N, 0:L.N].astype(np.float32)
    mask = np.clip(L.N / 2 - np.hypot(xx + 0.5 - L.N / 2, yy + 0.5 - L.N / 2), 0, 1)[..., None]
    return ((out * mask) * 255 + 0.5).astype(np.uint8)


# ---------------------------------------------------------------- emotions
def eyes_round(img, glow, col, a=54, b=64, dy=0, rot=0, lid_in=0, lid_out=0, w=19, glint=1.0, gaze=(0, 0), interior=None, inner_col=INNER, gap=GAP):
    out = []
    for inner in (+1, -1):
        cx = 240 - inner * gap
        cy = EY + dy
        d = eye_sd(cx, cy, a, b, rot, inner, lid_in, lid_out)
        ring_eye(img, glow, d, cx, cy, a, b, col, w, (gaze[0] * inner, gaze[1]), glint, interior, inner_col)
        out.append((cx, cy, inner))
    return out


def e_neutral(img, glow):
    eyes_round(img, glow, COL["blue"])
    crescent(img, glow, 240, EY + 56, 24, 7, 5, COL["blue"])


def e_happy(img, glow):
    for inner in (+1, -1):
        cx = 240 - inner * GAP
        stroke(img, glow, (cx - 48, EY + 18), (cx, EY - 52), (cx + 48, EY + 18), 8.5, 8.5, COL["aqua"], cx, EY)
        sparkle(img, glow, cx + inner * -0 + 46, EY - 52, 13)
        blush(img, 240 - inner * (GAP + 52), EY + 70)
    crescent(img, glow, 240, EY + 62, 38, 18, 6.5, COL["aqua"])


def e_love(img, glow):
    for inner in (+1, -1):
        cx = 240 - inner * GAP
        outer = L.poly_mask(R_heart(cx, EY))
        ins = np.clip(dist_px(outer) - 11 + 0.5, 0, 1) * outer
        paint(img, np.clip(outer - ins, 0, 1), COL["pink"], cx, EY, ext=90, dm=outer)
        L.over(img, rgb(34, 10, 30), ins)
        g = L.cover(np.hypot(L.X - (cx - 17), L.Y - (EY - 12)) - 8) * ins
        L.over(img, np.array([1, 1, 1], np.float32), g * 0.98)
        glow += outer[..., None] * COL["pink"][0] * 0.5
        blush(img, 240 - inner * (GAP + 52), EY + 74, 0.34)
        sparkle(img, glow, cx + 52, EY - 50, 12)
    crescent(img, glow, 240, EY + 64, 30, 13, 5.5, COL["pink"])


def R_heart(cx, cy):
    return L.heart_pts(cx, cy + 2, 3.2)


def e_surprised(img, glow):
    eyes_round(img, glow, COL["blue"], a=58, b=68, dy=-4, w=18, gap=102)
    for inner in (+1, -1):
        cx = 240 - inner * 100
        stroke(img, glow, (cx - 30, EY - 96), (cx, EY - 110), (cx + 30, EY - 96), 4.4, 4.4, COL["blue"], cx, EY - 100)
    # round open mouth: ring with a dark inside
    outer = L.cover(np.hypot((L.X - 240) / 17.0, (L.Y - (EY + 62)) / 23.0) * 17.0 - 17.0)
    ins = np.clip(dist_px(outer) - 6.5 + 0.5, 0, 1) * outer
    paint(img, np.clip(outer - ins, 0, 1), COL["blue"], 240, EY + 62, ext=50, dm=outer)
    L.over(img, rgb(20, 12, 34), ins)
    glow += outer[..., None] * COL["blue"][0] * 0.5


def e_sad(img, glow):
    cs = eyes_round(img, glow, COL["peri"], a=54, b=62, dy=12, rot=-4, lid_out=26, w=18, glint=1.25, gaze=(0, 8))
    for cx, cy, inner in cs:
        ytop = cy - 60 - 22
        stroke(img, glow, (cx + inner * 50, ytop - 14), (cx + inner * 16, ytop - 26), (cx - inner * 46, ytop + 20), 4.6, 4.2, COL["peri"], cx, ytop)
    droplet(img, 240 - GAP - 22, EY + 12 + 60 + 20)
    crescent(img, glow, 240, EY + 82, 32, -10, 5, COL["peri"])


def e_angry(img, glow):
    cs = eyes_round(img, glow, COL["red"], a=52, b=58, dy=10, lid_in=46, lid_out=0, w=18, glint=0.8, gaze=(8, 6), inner_col=rgb(26, 8, 14))
    for cx, cy, inner in cs:
        y_out = cy - 56 + 0 - 20
        y_in = cy - 56 + 44 - 14
        p0 = (cx - inner * 58, y_out)
        p2 = (cx + inner * 48, y_in)
        c = ((p0[0] + p2[0]) / 2 - inner * 4, (p0[1] + p2[1]) / 2 - 8)
        stroke(img, glow, p0, c, p2, 6.0, 10.0, COL["red"], cx, cy)
    crescent(img, glow, 240, EY + 86, 36, -12, 5.5, COL["red"])


def e_sleepy(img, glow):
    for inner in (+1, -1):
        cx = 240 - inner * GAP
        stroke(img, glow, (cx - 46, EY - 6), (cx, EY + 36), (cx + 46, EY - 6), 8.0, 8.0, COL["lilac"], cx, EY)
    m = L.cover(np.hypot((L.X - 240) / 15.0, (L.Y - (EY + 66)) / 11.0) * 11.0 - 11.0)
    paint(img, m, COL["lilac"], 240, EY + 66, ext=30)
    for zx, zy, zs in ((330, 150, 9), (366, 118, 13), (408, 78, 18)):
        pts = [(zx - zs, zy - zs), (zx + zs, zy - zs), (zx - zs, zy + zs), (zx + zs, zy + zs)]
        zm = polyline_mask(pts, 3.2)
        paint(img, zm, COL["lilac"], zx, zy, ext=40)
        glow += zm[..., None] * COL["lilac"][0] * 0.5


def e_dizzy(img, glow):
    def spiral(rot):
        def f(base):
            sd = L.spiral_d(L.X, L.Y, 0, 0, 1, 0)   # placeholder, replaced below
            return base
        return f

    for inner in (+1, -1):
        cx = 240 - inner * GAP

        def inter(base, cx=cx, inner=inner):
            sd = L.spiral_d(L.X, L.Y, cx, EY, 13.0, 0.0 if inner > 0 else 1.2)
            t = (1 - L.sstep(2.0, 3.4, sd))[..., None]
            return base * (1 - t) + COL["blue"][0][None, None, :] * t

        d = eye_sd(cx, EY, 54, 64, 0, inner, 0, 0)
        ring_eye(img, glow, d, cx, EY, 54, 64, COL["blue"], 15, glint=0.0, interior=inter)
    for an, Rr in ((0.3, 24), (2.4, 19), (4.5, 22)):
        sx, sy = 240 + 120 * math.cos(an), 88 + 20 * math.sin(an)
        sm = L.poly_mask(L.star_pts(sx, sy, Rr * (1 + 0.25 * math.sin(an))))
        paint(img, sm, COL["gold"], sx, sy, ext=40)
        glow += sm[..., None] * COL["gold"][0] * 0.5
    # wavy mouth with a tongue
    mx, my, hw = 240, EY + 78, 38
    xc = np.clip(L.X, mx - hw, mx + hw)
    u = (xc - mx) / hw
    f = my + 6 * np.sin(u * 7.0)
    tm = L.cover(L.sd_rbox(L.X - (mx + 14), L.Y - (my + 22), 14, 20, 13))
    paint(img, tm, COL["pink"], mx, my + 20, ext=40)
    m = L.cover(np.hypot(L.X - xc, L.Y - f) - 4.6)
    paint(img, m, COL["blue"], mx, my, ext=40)
    glow += m[..., None] * COL["blue"][0] * 0.5


def e_wink(img, glow):
    cx = 240 - GAP
    d = eye_sd(cx, EY, 54, 64, 0, +1, 0, 0)
    ring_eye(img, glow, d, cx, EY, 54, 64, COL["aqua"])
    cx2 = 240 + GAP
    stroke(img, glow, (cx2 - 48, EY + 18), (cx2, EY - 52), (cx2 + 48, EY + 18), 8.5, 8.5, COL["aqua"], cx2, EY)
    sparkle(img, glow, cx2 + 46, EY - 52, 12)
    for inner in (+1, -1):
        blush(img, 240 - inner * (GAP + 52), EY + 70)
    crescent(img, glow, 240, EY + 62, 34, 15, 6, COL["aqua"])


def e_cool(img, glow):
    for inner in (+1, -1):
        cx = 240 - inner * 100
        outer = L.cover(L.sd_rbox(L.X - cx, L.Y - EY, 66, 46, 26))
        ins = np.clip(dist_px(outer) - 7 + 0.5, 0, 1) * outer
        paint(img, np.clip(outer - ins, 0, 1), COL["blue"], cx, EY, ext=80, dm=outer)
        shade = (rgb(8, 12, 22)[None, None, :] + (rgb(30, 44, 78) - rgb(8, 12, 22))[None, None, :] * L.sstep(EY - 46, EY + 46, L.Y)[..., None] * 0.7)
        L.over(img, shade, ins)
        band = L.sstep(9, 0, np.abs((L.X - cx) * 0.8 + (L.Y - EY) + 34)) * ins
        L.over(img, np.array([1, 1, 1], np.float32), band * 0.55)
        glow += outer[..., None] * COL["blue"][0] * 0.4
    bridge = L.cover(L.sd_segment(L.X, L.Y, 240 - 34, EY - 12, 240 + 34, EY - 12) - 5)
    paint(img, bridge, COL["blue"], 240, EY, ext=40)
    crescent(img, glow, 240, EY + 74, 28, 11, 5.5, COL["blue"])


def e_laugh(img, glow):
    # no tears (they read as crying): gold squeezed-shut chevrons, pink cheeks, a big open laughing mouth with a tongue
    for inner in (+1, -1):
        cx = 240 - inner * GAP
        tip = cx + inner * 32       # chevrons point to the middle: left eye '>' right eye '<'
        pts = [(cx - inner * 36, EY - 40), (tip, EY + 2), (cx - inner * 36, EY + 44)]
        m = polyline_mask(pts, 10.0)
        paint(img, m, COL["gold"], cx, EY, ext=60)
        glow += m[..., None] * COL["gold"][0] * 0.5
        blush(img, 240 - inner * (GAP + 58), EY + 78, 0.36)
    mx, my = 240, EY + 46
    rx, ry = 58.0, 58.0
    half = L.sstep(my - 0.5, my + 0.5, L.Y)                       # flat top edge, round bottom (a "D" laid on its side)
    outer = L.cover((np.hypot((L.X - mx) / rx, (L.Y - my) / ry) - 1.0) * min(rx, ry)) * half
    ins = np.clip(dist_px(outer) - 7 + 0.5, 0, 1) * outer
    paint(img, np.clip(outer - ins, 0, 1), COL["gold"], mx, my, ext=70, dm=outer)
    L.over(img, rgb(58, 10, 34), ins)
    tg = L.cover((np.hypot((L.X - mx) / 36.0, (L.Y - (my + 52)) / 26.0) - 1.0) * 26.0) * ins
    paint(img, tg, (rgb(255, 112, 160), rgb(255, 196, 218)), mx, my + 50, ext=40, rim=False)
    glow += outer[..., None] * COL["gold"][0] * 0.5


EMOS = [("neutral", e_neutral), ("happy", e_happy), ("love", e_love), ("surprised", e_surprised), ("sad", e_sad), ("angry", e_angry),
        ("sleepy", e_sleepy), ("dizzy", e_dizzy), ("wink", e_wink), ("cool", e_cool), ("laugh", e_laugh)]


def render(fn):
    img = background()
    glow = np.zeros_like(img)
    fn(img, glow)
    return finish(img, glow)


def ref_cell(size):
    if not REF.is_file():
        return np.full((size, size, 3), 238, np.uint8)
    im = cv2.imread(str(REF))[110:235, 175:315]
    s = size / max(im.shape[:2])
    im = cv2.resize(im, (int(im.shape[1] * s), int(im.shape[0] * s)), interpolation=cv2.INTER_CUBIC)
    cell = np.full((size, size, 3), 238, np.uint8)
    oy, ox = (size - im.shape[0]) // 2, (size - im.shape[1]) // 2
    cell[oy:oy + im.shape[0], ox:ox + im.shape[1]] = im
    return cell[..., ::-1].copy()


def main():
    L.setup(2)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cells = OUT_DIR / "visor"
    cells.mkdir(exist_ok=True)
    cell, pad, head, cols = 330, 10, 28, 4
    names = ["inspiration"] + [n for n, _ in EMOS]
    imgs = {"inspiration": ref_cell(cell)}
    for n, fn in EMOS:
        print("render", n, flush=True)
        im = render(fn)
        cv2.imwrite(str(cells / f"{n}.png"), im[..., ::-1])
        imgs[n] = cv2.resize(im, (cell, cell), interpolation=cv2.INTER_AREA)
    rows = (len(names) + cols - 1) // cols
    sheet = np.full((rows * (cell + pad + head) + pad, cols * (cell + pad) + pad, 3), 22, np.uint8)
    for i, n in enumerate(names):
        r, c = divmod(i, cols)
        x0, y0 = pad + c * (cell + pad), pad + r * (cell + pad + head)
        cv2.putText(sheet, n, (x0 + 6, y0 + 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (230, 230, 235), 1, cv2.LINE_AA)
        sheet[y0 + head:y0 + head + cell, x0:x0 + cell] = imgs[n]
    out = OUT_DIR / "visor_all.png"
    cv2.imwrite(str(out), sheet[..., ::-1])
    print("wrote", out)


if __name__ == "__main__":
    main()
