#!/usr/bin/env python3
"""Lumi face, round 4: different face anatomies, flat 2D on black, all eleven faces each. PC preview, nothing is flashed.

    .venv/bin/python face_preview_rigs.py   -> ../design/face_styles/flat2/compare.png, <rig>_sheet.png, PNG per face

Rigs:  dots     reference from round 3 (two solid round eyes, line mouth)
       bunny    round eyes + nose + "w" mouth + whiskers + buck teeth
       eyes     eyes only, no mouth: lids and brows carry the emotion
       emoji    tiny eyes + a big bold mouth with teeth and tongue
       cyclops  one big eye with a goggle ring, small mouth
Blush circles appear only on love and wink.
"""
import math
import pathlib
import sys

import cv2
import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import face_preview_flat as F  # noqa: E402

L = F.L
FL = F.FLAT
N = 480
OUT = pathlib.Path(__file__).resolve().parent.parent / "design" / "face_styles" / "flat2"
ORDER = F.ORDER

# abstract faces: what each emotion means, independent of the rig
EM = {
    "neutral": dict(pal="cyan", eyes="dot", mouth="smile", curve=0.45),
    "happy":   dict(pal="mint", eyes="arch", mouth="smile", curve=1.0, teeth=True, sparkle=True),
    "love":    dict(pal="pink", eyes="heart", mouth="smile", curve=0.9, blush=True),
    "wow":     dict(pal="cyan", eyes="wow", mouth="o", brow=(1, -12, 0), burst=True),
    "sad":     dict(pal="blue", eyes="dot", lid_out=0.8, mouth="smile", curve=-0.8, brow=(1, 3, -16), tear=True),
    "angry":   dict(pal="red", eyes="dot", lid_in=0.85, lid_out=0.05, mouth="smile", curve=-0.5, brow=(1, 6, 20)),
    "sleepy":  dict(pal="lilac", eyes="dot", lid_in=1.0, lid_out=1.0, mouth="smile", curve=0.1, small=True, zzz=True),
    "dizzy":   dict(pal="cyan", eyes="spiral", mouth="wavy", tongue=True, stars=True),
    "wink":    dict(pal="mint", eyes="dot", eyeR="arch", mouth="smile", curve=0.9, blush=True),
    "cool":    dict(pal="cyan", eyes="shades", mouth="smile", curve=0.6),
    "laugh":   dict(pal="gold", eyes="chev", mouth="D", tears=True),
}

RIGS = {
    #            R   gap  ey   brow_len brow_th highlight
    "bunny":   dict(R=26, gap=92, ey=178, bl=19, bt=7, hl=False, bl_dx=128, bl_dy=48, bl_r=14),
    "eyes":    dict(R=32, gap=102, ey=236, bl=28, bt=10, hl=True, bl_dx=130, bl_dy=52, bl_r=15),
    "emoji":   dict(R=15, gap=70, ey=178, bl=15, bt=7, hl=False, bl_dx=108, bl_dy=40, bl_r=12),
    "cyclops": dict(R=66, gap=0, ey=196, bl=36, bt=11, hl=True),
}


def drop(img, tx, ty, sz, al=1.0):
    circ = L.cover(np.hypot(L.X - tx, L.Y - ty) - sz)
    tip = L.poly_mask([[tx - sz * 0.9, ty - sz * 0.35], [tx + sz * 0.9, ty - sz * 0.35], [tx, ty - sz * 2.5]])
    F.fill(img, np.maximum(circ, tip), FL["tear"], al)


def eye(img, kind, cx, cy, R, inner, E, col, hl):
    keep = F.lid_keep(cx, cy, R, inner, E.get("lid_in", 0) * R, E.get("lid_out", 0) * R)
    if kind == "dot":
        F.fill(img, F.disc(cx, cy, R) * keep, col)
        if hl:
            F.fill(img, F.disc(cx - R * 0.32, cy - R * 0.34, R * 0.2) * keep, FL["white"])
    elif kind == "arch":
        F.fill(img, L.cover(L.sd_arc(L.X, L.Y, cx, cy + R * 0.5, R * 0.95, math.pi + 0.30, 2 * math.pi - 0.30) - R * 0.2), col)
    elif kind == "heart":
        F.fill(img, L.poly_mask(L.heart_pts(cx, cy - R * 0.08, R * 0.084)), col)
    elif kind == "wow":
        F.fill(img, F.disc(cx, cy, R), col)
        F.fill(img, L.poly_mask(F.sparkle_pts(cx, cy, R * 0.62)), FL["white"])
    elif kind == "spiral":
        sd = L.spiral_d(L.X, L.Y, cx, cy, R * 0.36, 0.0 if inner > 0 else 1.2)
        F.fill(img, F.disc(cx, cy, R), col)
        F.fill(img, L.cover(sd - max(1.4, R * 0.085)) * F.disc(cx, cy, R), FL["black"])
    elif kind == "chev":
        s_ = inner
        pts = [[cx - R * 0.55 * s_, cy - R * 0.66], [cx + R * 0.47 * s_, cy], [cx - R * 0.55 * s_, cy + R * 0.66]]
        F.fill(img, F.stroke_seg(pts, max(7, R * 0.4)), col)


def brows(img, rig, E, cxs, ey, R, col):
    if "brow" not in E:
        return
    a, dy, rot = E["brow"]
    for cx, inner in cxs:
        r_ = math.radians(rot) * (-inner)
        by = ey - R - rig["bt"] * 2.2 + dy
        dx, dyy = rig["bl"] * math.cos(r_), rig["bl"] * math.sin(r_)
        F.fill(img, F.stroke_seg([[cx - dx, by - dyy], [cx + dx, by + dyy]], rig["bt"]), col)


def shades(img, cxs, ey, w, h, r, col_edge=None):
    for cx, inner in cxs:
        lens = L.cover(L.sd_rbox(L.X - cx, L.Y - ey, w, h, r))
        F.fill(img, lens, FL["ink"])
        F.fill(img, F.stroke_seg([[cx - w * 0.55, ey + h * 0.3], [cx - w * 0.1, ey - h * 0.42]], h * 0.2) * lens, FL["ink2"])
        F.fill(img, F.stroke_seg([[cx - w * 0.2, ey + h * 0.42], [cx + w * 0.22, ey - h * 0.3]], h * 0.11) * lens, FL["ink2"])
    xs = [c for c, _ in cxs]
    if len(xs) == 2:
        F.fill(img, F.stroke_seg([[xs[0] + w * 0.9, ey - h * 0.35], [xs[1] - w * 0.9, ey - h * 0.35]], 6.0), FL["ink2"])


def props(img, E, rig, name, cxs, ey, R, col):
    # tears
    if E.get("tear"):
        cx0 = cxs[0][0]
        drop(img, cx0 - R * 0.3, ey + R + 22, max(7, R * 0.3))
    if E.get("tears"):
        for sx in (-1, 1):
            for k, (dx, dy, sz) in enumerate(((0.0, 0.0, 11), (14.0, -20.0, 8))):
                q = (0.35 + 0.5 * k) % 1.0
                span = max(c for c, _ in cxs) - 240 if len(cxs) > 1 else 70
                tx = 240 + sx * (span + R + 2 + dx + 26 * q)
                ty = ey + 6 + dy + 46 * q * q - 18 * q
                drop(img, tx, ty, sz, 1 - q ** 3)
    if E.get("stars"):
        for an, Rr in ((0.3, 22), (2.4, 18), (4.5, 20)):
            F.fill(img, L.poly_mask(L.star_pts(240 + 112 * math.cos(an), 94 + 20 * math.sin(an), Rr * (1 + 0.2 * math.sin(an)))), FL["gold"])
    if E.get("zzz"):
        for zx, zy, zs in ((330, 130, 10), (366, 96, 14), (410, 56, 19)):
            F.fill(img, F.stroke_seg([[zx - zs, zy - zs], [zx + zs, zy - zs], [zx - zs, zy + zs], [zx + zs, zy + zs]], 5.0), col)
    if E.get("burst"):
        for an in (-146, -124, -102, -78, -56, -34):
            a_ = math.radians(an)
            F.fill(img, F.stroke_seg([[240 + 152 * math.cos(a_), 200 + 152 * math.sin(a_)], [240 + 184 * math.cos(a_), 200 + 184 * math.sin(a_)]], 6.0), FL["gold"])
    if E.get("sparkle"):
        for cx, inner in cxs:
            F.fill(img, L.poly_mask(F.sparkle_pts(cx + R * 1.1, ey - R * 1.4, 12)), FL["white"])
    if E.get("blush") and "bl_dx" in rig:
        for sx in (-1, 1):
            F.fill(img, F.disc(240 + sx * rig["bl_dx"], ey + rig["bl_dy"], rig["bl_r"]), FL["blush"])


def mouth_generic(img, E, mx, my, mw, th, big=False, teeth_band=False):
    kind = E["mouth"]
    curve = E.get("curve", 0.5)
    if kind == "smile":
        xc = np.clip(L.X, mx - mw, mx + mw)
        u = (xc - mx) / mw
        amp = 24 * (mw / 30.0)
        f = my + curve * amp * (1 - u * u)
        F.fill(img, L.cover(np.hypot(L.X - xc, L.Y - f) - th / 2), FL["coral"])
    elif kind == "wavy":
        xc = np.clip(L.X, mx - mw, mx + mw)
        u = (xc - mx) / mw
        f = my + 7 * (mw / 40.0) * np.sin(u * 7.0)
        if E.get("tongue"):
            F.fill(img, L.cover(L.sd_rbox(L.X - (mx + mw * 0.33), L.Y - (my + mw * 0.55), mw * 0.35, mw * 0.5, mw * 0.32)), FL["tongue"])
        F.fill(img, L.cover(np.hypot(L.X - xc, L.Y - f) - th / 2), FL["coral"])
    elif kind == "o":
        rx, ry = mw * 0.62, mw * 0.9
        d = (np.hypot((L.X - mx) / rx, (L.Y - my - ry * 0.4) / ry) - 1) * min(rx, ry)
        F.fill(img, L.cover(d), FL["coral"])
    elif kind == "D":
        rx, ry = mw * 1.15, mw * 1.2
        cy_ = my - 6
        d_e = (np.hypot((L.X - mx) / rx, (L.Y - cy_) / ry) - 1) * min(rx, ry)
        d_d = np.maximum(d_e, cy_ - L.Y)
        F.fill(img, L.cover(d_d), FL["coral"])
        tg = (np.hypot((L.X - mx) / (rx * 0.62), (L.Y - cy_ - ry * 0.8) / (ry * 0.42)) - 1) * min(rx * 0.62, ry * 0.42)
        F.fill(img, L.cover(tg) * L.cover(d_d + 1.5), FL["tongue"])
        if teeth_band:
            band = L.cover(np.maximum(d_d + 1.5, (L.Y - (cy_ + ry * 0.26))))
            F.fill(img, band, FL["white"])


def finish(img):
    out = np.clip(img, 0, 1)
    out = cv2.resize(out, (N, N), interpolation=cv2.INTER_AREA) if L.SS != 1 else out
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float32)
    mask = np.clip(N / 2 - np.hypot(xx + 0.5 - N / 2, yy + 0.5 - N / 2), 0, 1)[..., None]
    return ((out * mask) * 255 + 0.5).astype(np.uint8)


def render_rig(name, face):
    E = EM[face]
    rig = RIGS[name]
    img = np.zeros((L.S, L.S, 3), np.float32)
    col = FL[E["pal"]]
    R, ey = rig["R"], rig["ey"]
    if E.get("small"):
        pass

    if name == "cyclops":
        return render_cyclops(img, E, rig, col)

    cxs = [(240 - rig["gap"], +1), (240 + rig["gap"], -1)]
    if E["eyes"] == "shades":
        if name == "bunny":
            shades(img, cxs, ey, 46, 28, 16)
        elif name == "eyes":
            shades(img, cxs, ey, 58, 36, 20)
        else:
            shades(img, cxs, ey, 36, 22, 12)
    else:
        for i, (cx, inner) in enumerate(cxs):
            kind = E["eyes"]
            if i == 1 and "eyeR" in E:
                kind = E["eyeR"]
            eye(img, kind, cx, ey, R * (1.25 if kind == "wow" and name == "emoji" else 1.0) * (1.2 if kind == "wow" and name != "emoji" else 1.0), inner, E, col, rig["hl"] and kind == "dot")
        brows(img, rig, E, cxs, ey, R * (1.2 if E["eyes"] == "wow" else 1.0), col)
    props(img, E, rig, name, cxs, ey, R, col)

    if name == "bunny":
        draw_bunny_muzzle(img, E)
    elif name == "emoji":
        mouth_generic(img, E, 240, 290, 52, 10.0, teeth_band=E["mouth"] == "D")
        if E.get("teeth"):
            pass
    # "eyes": no mouth at all
    return finish(img)


def draw_bunny_muzzle(img, E):
    ny = 246
    for dx, dy in ((-8, -3), (8, -3), (0, 7)):
        F.fill(img, F.disc(240 + dx, ny + dy, 11), FL["blush"])
    up = 8 if E.get("pal") in ("mint", "pink", "gold") else 0
    if E.get("curve", 0.5) < -0.2:
        up = -14
    for sx in (-1, 1):
        for k, ang in enumerate((-15, 0, 15)):
            x0, y0 = 240 + sx * 60, 252 + (k - 1) * 11
            x1 = x0 + sx * 50 * math.cos(math.radians(ang))
            y1 = y0 + 50 * math.sin(math.radians(ang)) - 50 * math.sin(math.radians(up))   # top whisker points up, bottom one down
            F.fill(img, F.stroke_seg([[x0, y0], [x1, y1]], 3.2), c_whisker())
    mx, my = 240, 274
    kind = E["mouth"]
    th = 5.5
    if kind == "o":
        d = (np.hypot((L.X - mx) / 13, (L.Y - 294) / 18) - 1) * 13
        F.fill(img, L.cover(d), FL["coral"])
    elif kind == "D":
        rx, ry, cy_ = 30, 33, 272
        d_e = (np.hypot((L.X - mx) / rx, (L.Y - cy_) / ry) - 1) * min(rx, ry)
        d_d = np.maximum(d_e, cy_ - L.Y)
        F.fill(img, L.cover(d_d), FL["coral"])
        tg = (np.hypot((L.X - mx) / (rx * 0.62), (L.Y - cy_ - ry * 0.8) / (ry * 0.42)) - 1) * min(rx * 0.62, ry * 0.42)
        F.fill(img, L.cover(tg) * L.cover(d_d + 1.5), FL["tongue"])
        for sx in (-1, 1):
            F.fill(img, L.cover(L.sd_rbox(L.X - (mx + sx * 7.4), L.Y - (cy_ + 9), 7.0, 10, 3)) * L.cover(d_d + 1), FL["white"])
    else:
        F.fill(img, F.stroke_seg([[mx, ny + 14], [mx, my + 2]], th), FL["coral"])      # philtrum
        curve = E.get("curve", 0.5)
        mw = 29
        for sx in (-1, 1):
            xc = np.clip(L.X, mx, mx + mw) if sx > 0 else np.clip(L.X, mx - mw, mx)
            t = np.abs(xc - mx) / mw
            f = my + 4 + curve * 14 * np.sin(math.pi * t)
            F.fill(img, L.cover(np.hypot(L.X - xc, L.Y - f) - th / 2), FL["coral"])      # the two lobes of the "w"
        if kind == "wavy":
            F.fill(img, L.cover(L.sd_rbox(L.X - (mx + 9), L.Y - (my + 32), 11, 15, 10)), FL["tongue"])
        if E.get("teeth"):
            for sx in (-1, 1):
                F.fill(img, L.cover(L.sd_rbox(L.X - (mx + sx * 6.6), L.Y - (my + 18), 6.2, 10.5, 3)), FL["white"])


def c_whisker():
    return np.array([196, 202, 220], np.float32) / 255.0


def render_cyclops(img, E, rig, col):
    cx, cy, R = 240, rig["ey"], rig["R"]
    kind = E["eyes"]
    keep = F.lid_keep(cx, cy, R, +1, E.get("lid_in", 0) * R * 1.0, E.get("lid_out", 0) * R * 1.0)
    if E["pal"] == "mint" and "eyeR" in E:                     # wink: the single eye half closes
        keep = F.lid_keep(cx, cy, R, +1, R * 1.05, R * 1.05)
        kind = "dot"
    ring_col = FL["ink2"]
    if kind in ("dot", "wow", "spiral"):
        F.fill(img, F.ring(cx, cy, R + 9, 5.0), ring_col)
    if kind == "dot":
        F.fill(img, F.disc(cx, cy, R) * keep, FL["white"])
        F.fill(img, F.disc(cx, cy, R * 0.62) * keep, col)
        F.fill(img, F.disc(cx, cy, R * 0.3) * keep, FL["black"])
        F.fill(img, F.disc(cx - R * 0.14, cy - R * 0.16, R * 0.11) * keep, FL["white"])
    elif kind == "wow":
        F.fill(img, F.disc(cx, cy, R + 6), FL["white"])
        F.fill(img, F.disc(cx, cy, R * 0.68), col)
        F.fill(img, L.poly_mask(F.sparkle_pts(cx, cy, R * 0.44)), FL["white"])
    elif kind == "spiral":
        sd = L.spiral_d(L.X, L.Y, cx, cy, 17.0, 0.0)
        F.fill(img, F.disc(cx, cy, R), FL["white"])
        F.fill(img, L.cover(sd - 2.6) * F.disc(cx, cy, R), FL["black"])
    elif kind == "arch":
        F.fill(img, L.cover(L.sd_arc(L.X, L.Y, cx, cy + 22, 56, math.pi + 0.30, 2 * math.pi - 0.30) - 8.5), col)
    elif kind == "chev":
        F.fill(img, L.cover(L.sd_arc(L.X, L.Y, cx, cy + 22, 56, math.pi + 0.30, 2 * math.pi - 0.30) - 8.5), col)
    elif kind == "heart":
        F.fill(img, L.poly_mask(L.heart_pts(cx, cy - 4, 4.8)), col)
    elif kind == "shades":
        lens = L.cover(L.sd_rbox(L.X - cx, L.Y - cy, 78, 38, 22))
        F.fill(img, lens, FL["ink"])
        F.fill(img, F.stroke_seg([[cx - 52, cy + 14], [cx - 20, cy - 24]], 9.0) * lens, FL["ink2"])
        F.fill(img, F.stroke_seg([[cx - 24, cy + 22], [cx + 10, cy - 18]], 5.0) * lens, FL["ink2"])
    if "brow" in E and kind not in ("shades",):
        a, dy, rot = E["brow"]
        r_ = math.radians(rot)
        by = cy - R - 30 + dy
        dx, dyy = 34 * math.cos(r_), 34 * math.sin(r_)
        F.fill(img, F.stroke_seg([[cx - dx, by - dyy], [cx + dx, by + dyy]], rig["bt"]), col)
    cxs = [(cx - 54, +1), (cx + 54, -1)]
    props(img, E, rig, "cyclops", [(cx, +1)], cy - 6, R * 0.55, col)
    if E.get("blush"):
        for sx in (-1, 1):
            F.fill(img, F.disc(cx + sx * 112, cy + 62, 16), FL["blush"])
    my = 300
    kindm = E["mouth"]
    if kindm == "smile" and E["pal"] == "pink":
        pass
    mouth_generic(img, E, cx, my + (6 if kindm == "o" else 0), 30 if kindm != "D" else 28, 7.5)
    return finish(img)


def reference(face):
    return F.render(1, F.FACES[face])


def label(cv, text, x, y, s=0.55):
    cv2.putText(cv, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, s, (225, 225, 230), 1, cv2.LINE_AA)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    L.setup(2)
    rows = {"1 Dots (reference)": {n: reference(n) for n in ORDER}}
    for name in ("bunny", "eyes", "emoji", "cyclops"):
        rows[name] = {n: render_rig(name, n) for n in ORDER}
        for n in ORDER:
            cv2.imwrite(str(OUT / f"{name}_{n}.png"), rows[name][n][..., ::-1])
        sh = F.sheet(rows[name], 6, 250)
        cv2.imwrite(str(OUT / f"{name}_sheet.png"), sh[..., ::-1])
        print("rig", name, flush=True)
    cell, pad, side = 176, 8, 150
    W = side + len(ORDER) * (cell + pad) + pad
    H = 30 + len(rows) * (cell + pad) + pad
    cv = np.full((H, W, 3), 22, np.uint8)
    for j, n in enumerate(ORDER):
        label(cv, n, side + j * (cell + pad) + 50, 20, 0.5)
    for i, (rn, imgs) in enumerate(rows.items()):
        y0 = 30 + i * (cell + pad) + pad
        label(cv, rn, 6, y0 + cell // 2, 0.55)
        for j, n in enumerate(ORDER):
            x0 = side + j * (cell + pad)
            cv[y0:y0 + cell, x0:x0 + cell] = cv2.resize(imgs[n], (cell, cell), interpolation=cv2.INTER_AREA)
    cv2.imwrite(str(OUT / "compare.png"), cv[..., ::-1])
    print("wrote", OUT / "compare.png")


if __name__ == "__main__":
    main()
