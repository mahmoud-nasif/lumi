#!/usr/bin/env python3
"""Previews for the two voice states the owner asked for (2026-11-25), in the visor look. PC preview only, nothing is flashed.

    .venv/bin/python face_states_preview.py  ->  ../design/face_states/states_options.png (+ one PNG per option in options/)

Listening: a ring at the rim of the round display so the owner knows the robot is listening. Thinking: its own face while the answer is
being made. Pulsing and spinning are animations on the real screen; a preview shows one frame.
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

OUT = HERE.parent / "design" / "face_states"
BLUE, AQUA, GOLD = V.COL["blue"], V.COL["aqua"], V.COL["gold"]


def radius():
    return np.hypot(L.X - 240, L.Y - 240)


def ring_shadow(img, glow, strength=1.0):
    """Listening A, 'shadow ring': a soft glow hugging the inside of the rim, like a halo; pulses between 40 % and 100 % on the screen."""
    r = radius()
    halo = np.exp(-(((240 - r) - 12.0) / 15.0) ** 2) * (r < 244)
    L.over(img, BLUE[0], halo * 0.62 * strength)
    glow += (halo * 0.5 * strength)[..., None] * BLUE[0]


def ring_thin(img, glow):
    """Listening B, thin bright ring close to the rim with a soft glow."""
    r = radius()
    m = L.cover(np.abs(r - 229) - 2.4)
    L.over(img, AQUA[1], m * 0.95)
    halo = np.exp(-((229 - r) / 10.0) ** 2) * (r < 236)
    glow += (halo * 0.55)[..., None] * AQUA[0] + m[..., None] * AQUA[0] * 0.5


def ring_arcs(img, glow, rot=18.0):
    """Listening C, three arcs with gaps (like a microphone ring); on the screen they turn slowly."""
    for k in range(3):
        a0 = math.radians(rot + k * 120)
        d = L.sd_arc(L.X, L.Y, 240, 240, 227, a0, a0 + math.radians(76))
        m = L.cover(d - 3.4)
        V.paint(img, m, BLUE, 240, 240, ext=200)
        glow += m[..., None] * BLUE[0] * 0.5


def attentive_face(img, glow):
    V.eyes_round(img, glow, BLUE, a=56, b=66, w=19)
    V.crescent(img, glow, 240, V.EY + 58, 24, 7, 5, BLUE)


def eyes_at(img, glow, col=BLUE, dx=-14, dy=-18, w=19, gaze=(-10, -12), lid_in=0, lid_out=0, spin=None):
    """Eyes shifted up and to the left (the thinking gaze); spin = angle in radians for a spinner inside each eye."""
    for inner in (+1, -1):
        cx, cy = 240 - inner * V.GAP + dx, V.EY + dy
        d = V.eye_sd(cx, cy, 54, 64, 0, inner, lid_in, lid_out)
        interior = None
        if spin is not None:
            def interior(base, cx=cx, cy=cy, inner=inner):
                dd = L.sd_arc(L.X, L.Y, cx, cy, 23.0, spin + (0.0 if inner > 0 else 1.1), spin + (0.0 if inner > 0 else 1.1) + math.radians(120))
                m = L.cover(dd - 3.6)[..., None]
                return base * (1 - m) + col[1][None, None, :] * m
        V.ring_eye(img, glow, d, cx, cy, 54, 64, col, w, (gaze[0] * inner, gaze[1]), 0.0 if spin is not None else 1.0, interior)


def dots(img, glow, n=3, col=GOLD):
    """Thought dots at the upper right: growing, one lit more on the screen after another."""
    for i, (x, y, r) in enumerate(((318, 108, 6.5), (344, 90, 9.0), (376, 68, 12.0))[:n]):
        m = L.cover(np.hypot(L.X - x, L.Y - y) - r)
        V.paint(img, m, col, x, y, ext=40)
        glow += m[..., None] * col[0] * 0.5


def thinking_dots(img, glow):
    eyes_at(img, glow)
    V.crescent(img, glow, 214, V.EY + 66, 13, 0, 4, BLUE)  # small flat mouth, off to the side
    dots(img, glow)


def thinking_spinner(img, glow):
    eyes_at(img, glow, dx=-8, dy=-12, spin=math.radians(40))
    V.crescent(img, glow, 226, V.EY + 66, 12, 0, 4, BLUE)


def thinking_hmm(img, glow):
    eyes_at(img, glow, dx=-10, dy=-14, lid_in=10, lid_out=10)
    cx_r, cx_l = 240 + V.GAP - 10, 240 - V.GAP - 10
    V.stroke(img, glow, (cx_r - 30, V.EY - 112), (cx_r, V.EY - 132), (cx_r + 30, V.EY - 114), 4.4, 4.4, BLUE, cx_r, V.EY - 118)   # raised brow
    V.stroke(img, glow, (cx_l - 30, V.EY - 92), (cx_l, V.EY - 98), (cx_l + 30, V.EY - 88), 4.4, 4.4, BLUE, cx_l, V.EY - 94)       # lowered brow
    V.crescent(img, glow, 222, V.EY + 68, 15, -2, 4, BLUE)


def with_ring(ring):
    def f(img, glow):
        attentive_face(img, glow)
        ring(img, glow)
    return f


OPTIONS = [
    ("L1 shadow ring (pulses)", with_ring(ring_shadow)),
    ("L2 thin bright ring", with_ring(ring_thin)),
    ("L3 three arcs (turn)", with_ring(ring_arcs)),
    ("T1 up-left + thought dots", thinking_dots),
    ("T2 up-left + spinner", thinking_spinner),
    ("T3 raised brow + hmm mouth", thinking_hmm),
]


def main():
    L.setup(2)
    (OUT / "options").mkdir(parents=True, exist_ok=True)
    cell, pad, head, cols = 330, 10, 30, 3
    imgs = []
    for name, fn in OPTIONS:
        im = V.render(fn)
        cv2.imwrite(str(OUT / "options" / (name.split()[0] + ".png")), im[..., ::-1])
        imgs.append(cv2.resize(im, (cell, cell), interpolation=cv2.INTER_AREA))
    rows = (len(OPTIONS) + cols - 1) // cols
    sheet = np.full((rows * (cell + pad + head) + pad, cols * (cell + pad) + pad, 3), 22, np.uint8)
    for i, ((name, _), im) in enumerate(zip(OPTIONS, imgs)):
        r, c = divmod(i, cols)
        x0, y0 = pad + c * (cell + pad), pad + r * (cell + pad + head)
        cv2.putText(sheet, name[:44], (x0 + 4, y0 + 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (230, 230, 235), 1, cv2.LINE_AA)
        sheet[y0 + head:y0 + head + cell, x0:x0 + cell] = im
    out = OUT / "states_options.png"
    cv2.imwrite(str(out), sheet[..., ::-1])
    print("wrote", out)


if __name__ == "__main__":
    main()
