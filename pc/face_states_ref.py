#!/usr/bin/env python3
"""Thinking emote, third round (2026-11-25): a replica of the owner's reference GIF (the classic thinking emoji) in Lumi's visor look.
Eyes rolled up and sliding sideways, a blink at the end of the loop, one brow raised and one lowered (they swap), a flat tilted mouth, the
whole face tilting and swaying, and a hand with its back facing forward, index finger at the chin, and the other fingers curled.
PC preview only, nothing is flashed.

    .venv/bin/python face_states_ref.py  ->  ../design/face_states/thinking_v3/ (frames, GIF, overview sheet)
"""
import math
import pathlib
import sys

import cv2
import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import face_preview_lumi as L  # noqa: E402
import face_visor_style as V  # noqa: E402

OUT = HERE.parent / "design" / "face_states" / "thinking_v3"
BLUE, GOLD = V.COL["blue"], V.COL["gold"]
SKIN = V.rgb(226, 244, 252)          # the hand: very pale blue, like the reference
SKIN_SHADE = V.rgb(168, 208, 238)
FRAMES = 24                          # one loop = 2.4 s at 10 fps in the GIF; the firmware would run it at the panel's frame rate


def bump(t, t0, width):
    """0..1..0 over [t0, t0 + width]."""
    x = (t - t0) / width
    return math.sin(math.pi * x) if 0.0 <= x <= 1.0 else 0.0


def eyes(img, glow, dx, dy, gaze, bscale):
    """Ring eyes rolled up; bscale < 1 closes them (blink): thin eyes are drawn filled."""
    for inner in (+1, -1):
        cx, cy = 240 - inner * V.GAP + dx, V.EY + dy
        if bscale < 0.45:      # closed: a soft downward curve, like the sleepy and happy lids
            V.stroke(img, glow, (cx - 38, cy - 2), (cx, cy + 12), (cx + 38, cy - 2), 6.4, 6.4, BLUE, cx, cy)
            continue
        a, b = 57.0, 61.0 * bscale
        d = V.eye_sd(cx, cy, a, b, 0, inner, 0, 0)
        w = 19.0 if bscale > 0.8 else max(6.0, 19.0 * bscale)
        V.ring_eye(img, glow, d, cx, cy, a, b, BLUE, w, (gaze[0] * inner, gaze[1] * bscale), 1.55 if bscale > 0.8 else 0.0)


def face_layer(img, glow, t):
    """Eyes, brows, mouth and blush for phase t (0..1). Offsets (the sway) are applied here; the tilt is applied afterwards to the layer."""
    ox = 5.0 * math.sin(2 * math.pi * t + 0.6)
    oy = 2.5 * math.sin(4 * math.pi * t)
    gx = -2.0 - 12.0 * math.cos(2 * math.pi * t)         # the glance slides from up-left to up-right and back
    gy = -26.0 + 2.5 * math.sin(4 * math.pi * t + 0.8)       # glint near the top edge of the eye: looking up
    blink = bump(t, 0.86, 0.10)
    eyes(img, glow, -4 + ox + 0.5 * gx, -12 + oy, (gx, gy), 1.0 - 0.9 * blink)
    cl, cr = 240 - V.GAP - 4 + ox, 240 + V.GAP - 4 + ox
    swap = math.sin(2 * math.pi * t)                       # the raised brow and the lowered brow trade places a little
    lift_r, lift_l = 8.0 + 7.0 * swap, 8.0 - 7.0 * swap
    V.stroke(img, glow, (cl - 24, V.EY - 92 + oy - lift_l * 0.5), (cl, V.EY - 100 + oy - lift_l), (cl + 24, V.EY - 94 + oy - lift_l * 0.2), 6.2, 6.2, BLUE, cl, V.EY - 98 + oy)
    V.stroke(img, glow, (cr - 24, V.EY - 94 + oy - lift_r * 0.2), (cr, V.EY - 104 + oy - lift_r), (cr + 24, V.EY - 94 + oy - lift_r * 0.5), 6.2, 6.2, BLUE, cr, V.EY - 100 + oy)
    mx, my = 226 + ox, V.EY + 72 + oy                       # flat mouth, a little tilted, like the reference
    V.stroke(img, glow, (mx - 17, my + 2), (mx, my), (mx + 17, my - 3), 4.4, 4.4, BLUE, mx, my)


def outline(mask, width, col, img, glow):
    """A blue outline just outside a mask."""
    outside = cv2.distanceTransform((mask < 0.5).astype(np.uint8), cv2.DIST_L2, 3) / L.SS
    ring = L.cover(outside - width) * (1.0 - mask)
    L.over(img, col[0], ring)
    glow += ring[..., None] * col[0] * 0.25
    return ring


def part(img, glow, mask, f, outline_w=2.8):
    """Paint one part of the hand: blue outline first, then the pale fill with a soft shade (f: 0 light .. 1 shaded). Later parts cover earlier ones,
    so each part keeps its own outline: that is what makes the fingers separate."""
    outline(mask, outline_w, BLUE, img, glow)
    L.over(img, SKIN[None, None, :] * (1 - f * 0.55) + SKIN_SHADE[None, None, :] * (f * 0.55), mask)


def bez(p0, p1, p2, p3, n=24):
    t = np.linspace(0.0, 1.0, n)[:, None]
    p0, p1, p2, p3 = (np.array(p, float) for p in (p0, p1, p2, p3))
    return (1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t ** 2 * p2 + t ** 3 * p3


def path(*segs):
    """Cubic segments ((p0, p1, p2, p3), ...) or straight lines ((p0, p1),) joined into one polygon."""
    pts = []
    for sg in segs:
        pts.append(bez(*sg) if len(sg) == 4 else np.array(sg, float))
    return np.vstack(pts)


# The hand, traced against the owner's reference GIF (2026-11-28): a soft mitten seen from the thumb side. Short rounded thumb up on the left, a FAT
# index finger pointing up and to the right, the three curled fingers only as short creases on the right edge, a big rounded palm below.
# Local units = pixels of a 4x crop of the reference (thumb tip at (205, 78), index tip at (398, 105)).
HAND_OUTLINE = path(
    ((205, 78), (228, 76), (244, 100), (243, 128)),     # thumb: tip and right side down to the valley
    ((243, 128), (272, 128), (335, 104), (395, 80)),    # top edge of the index finger (long: it reaches well past the other fingers)
    ((395, 80), (415, 70), (446, 70), (454, 94)),       # index fingertip, a full round
    ((454, 94), (458, 114), (420, 140), (378, 172)),
    ((378, 172), (388, 195), (392, 225), (386, 250)),   # knuckles of the curled fingers (right edge)
    ((386, 250), (392, 275), (388, 305), (383, 335)),
    ((383, 335), (380, 355), (350, 375), (300, 392)),   # heel of the hand
    ((300, 392), (250, 408), (185, 412), (140, 385)),
    ((140, 385), (100, 355), (88, 300), (100, 255)),    # thumb side of the palm
    ((100, 255), (115, 215), (145, 185), (160, 150)),
    ((160, 150), (168, 115), (180, 88), (205, 78)),     # thumb: left side up to the tip
)
HAND_CREASES = [   # (start on the edge, control, end inside, width at the edge, width at the inner end): tapered strokes
    ((380, 176), (340, 182), (290, 214), 8.5, 2.0),     # index | middle finger
    ((388, 247), (355, 252), (312, 268), 8.5, 2.0),     # middle | ring finger
    ((385, 312), (360, 314), (330, 323), 8.0, 2.0),     # ring | little finger
    ((180, 182), (215, 172), (262, 146), 2.0, 8.0),     # thumb | index finger (grows towards the valley)
]


def taper(p0, c, p1, w0, w1, n=20):
    """Polygon of a curved stroke whose width goes from w0 to w1 (a quadratic curve through p0, c, p1)."""
    t = np.linspace(0.0, 1.0, n)[:, None]
    p0, c, p1 = (np.array(p, float) for p in (p0, c, p1))
    pts = (1 - t) ** 2 * p0 + 2 * (1 - t) * t * c + t ** 2 * p1
    d = np.gradient(pts, axis=0)
    nrm = np.stack([-d[:, 1], d[:, 0]], 1) / (np.linalg.norm(d, axis=1, keepdims=True) + 1e-9)
    w = (w0 + (w1 - w0) * t) / 2.0
    return np.vstack([pts + nrm * w, (pts - nrm * w)[::-1]])


def hand(img, glow, t):
    """The thinking hand: index finger at the chin, a small wrist settle with t. Returns the alpha of the whole hand (outline included)."""
    sway = math.sin(2 * math.pi * t + 0.25)
    settle = 1.5 * math.sin(2 * math.pi * t - 0.5)
    ang = math.radians(-2.0 + 1.2 * sway)
    scale = 0.42
    anchor = np.array([398.0, 105.0])                    # the index fingertip
    place = np.array([300.0 + 1.5 * sway, 355.0 - settle])   # ... goes just under the right end of the mouth
    c, s_ = math.cos(ang), math.sin(ang)
    Rm = np.array([[c, -s_], [s_, c]])

    def to_panel(pts):
        q = ((np.asarray(pts, float) - anchor) * scale) @ Rm.T + place
        return (q * L.SS).astype(np.int32)

    mask8 = np.zeros((L.S, L.S), np.uint8)
    cv2.fillPoly(mask8, [to_panel(HAND_OUTLINE)], 255, lineType=cv2.LINE_AA)
    mask = mask8.astype(np.float32) / 255.0
    ring = outline(mask, 3.2, BLUE, img, glow)
    # fill: light on top, a cool teal-blue towards the heel of the hand, a touch darker on the right edge where the fingers curl away
    top, bot = place[1] - 28, place[1] + 112
    f = np.clip((L.Y - top) / (bot - top), 0, 1) * 0.8 + np.clip((L.X - (place[0] - 30)) / 40.0, 0, 1) * 0.12
    f = np.clip(f, 0, 1)[..., None]
    L.over(img, SKIN[None, None, :] * (1 - f * 0.85) + SKIN_SHADE[None, None, :] * (f * 0.85), mask)
    # soft highlight on the top of the index finger and the thumb
    hl = np.zeros((L.S, L.S), np.uint8)
    for a, b in (((255, 114), (395, 86)), ((200, 98), (214, 94))):
        cv2.polylines(hl, [to_panel([a, b])], False, 255, max(1, int(round(5.0 * scale * L.SS))), cv2.LINE_AA)
    hl = cv2.GaussianBlur(hl, (0, 0), 1.6 * L.SS).astype(np.float32) / 255.0
    L.over(img, V.rgb(255, 255, 255), hl * mask * 0.45)
    # creases: tapered strokes in the outline blue, from the edge inwards
    ln = np.zeros((L.S, L.S), np.uint8)
    for p0, cc, p1, w0, w1 in HAND_CREASES:
        cv2.fillPoly(ln, [to_panel(taper(p0, cc, p1, w0, w1))], 255, lineType=cv2.LINE_AA)
    L.over(img, BLUE[0], (ln.astype(np.float32) / 255.0) * mask * 0.9)
    glow += mask[..., None] * SKIN * 0.05
    return np.maximum(mask, ring)                       # alpha of the whole hand, outline included


def frame(t):
    L.setup(2)
    img = V.background()
    glow = np.zeros_like(img)
    face_layer(img, glow, t)
    tilt = 4.0 * math.sin(2 * math.pi * t + 1.2)           # the head tilts a little to each side
    c = (240 * L.SS, 252 * L.SS)
    M = cv2.getRotationMatrix2D(c, tilt, 1.0)
    img = cv2.warpAffine(img, M, (img.shape[1], img.shape[0]), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    glow = cv2.warpAffine(glow, M, (glow.shape[1], glow.shape[0]), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
    hand(img, glow, t)
    return V.finish(img, glow)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "loop").mkdir(exist_ok=True)
    frames = []
    for k in range(FRAMES):
        im = frame(k / FRAMES)
        frames.append(im)
        cv2.imwrite(str(OUT / "loop" / f"{k:02d}.png"), im[..., ::-1])
    # Keep the animated preview in sync with the source frames.
    try:
        from PIL import Image
        Image.fromarray(frames[0][..., ::-1]).save(
            OUT / "thinking_v3.gif", save_all=True,
            append_images=[Image.fromarray(im[..., ::-1]) for im in frames[1:]],
            duration=100, loop=0, optimize=False,
        )
    except ImportError:
        print("Pillow unavailable; skipped GIF export")
    cell, pad, head, cols = 300, 8, 26, 4
    idx = [0, 3, 6, 9, 12, 15, 19, 21]                      # 21 and 22 are the blink
    rows = (len(idx) + cols - 1) // cols
    sheet = np.full((rows * (cell + pad + head) + pad, cols * (cell + pad) + pad, 3), 22, np.uint8)
    for j, k in enumerate(idx):
        r, c = divmod(j, cols)
        x0, y0 = pad + c * (cell + pad), pad + r * (cell + pad + head)
        cv2.putText(sheet, f"frame {k} of {FRAMES}", (x0 + 4, y0 + 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (230, 230, 235), 1, cv2.LINE_AA)
        sheet[y0 + head:y0 + head + cell, x0:x0 + cell] = cv2.resize(frames[k], (cell, cell), interpolation=cv2.INTER_AREA)
    cv2.imwrite(str(OUT / "thinking_v3_frames.png"), sheet[..., ::-1])
    print("wrote", OUT / "thinking_v3_frames.png")


if __name__ == "__main__":
    main()
