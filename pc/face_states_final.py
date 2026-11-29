#!/usr/bin/env python3
"""Final candidates for the two voice states (owner's picks of 2026-11-25): listening = L2 (thin bright ring, pulsing), thinking = T3
(raised brow, 'hmm' mouth) plus a hand on the chin that taps while the answer is made. PC preview only, nothing is flashed.

    .venv/bin/python face_states_final.py  ->  ../design/face_states/final/ (frames, a looping GIF and one overview sheet)
"""
import math
import pathlib
import sys

import cv2
import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import face_preview_lumi as L  # noqa: E402
import face_states_preview as P  # noqa: E402
import face_visor_style as V  # noqa: E402

OUT = HERE.parent / "design" / "face_states" / "final"
WHITE, BLUE = V.COL["white"], V.COL["blue"]


def ring_L2(img, glow, level=1.0):
    """Thin bright ring near the rim; on the screen it pulses slowly between about 45 % and 100 %."""
    r = P.radius()
    m = L.cover(np.abs(r - 229) - 2.4)
    L.over(img, V.COL["aqua"][1], m * 0.95 * level)
    halo = np.exp(-((229 - r) / 10.0) ** 2) * (r < 236)
    glow += (halo * 0.55 * level)[..., None] * V.COL["aqua"][0] + m[..., None] * V.COL["aqua"][0] * 0.5 * level


def paw(img, glow, cx, cy, rot_deg):
    """A bunny paw seen from the front, pointing up: round palm, three rounded fingers with thin gaps. (cx, cy) = centre of the palm."""
    a = math.radians(rot_deg)
    dx, dy = L.X - cx, L.Y - cy
    u = dx * math.cos(a) + dy * math.sin(a)       # across the paw
    v = -dx * math.sin(a) + dy * math.cos(a)      # along the paw, down is +
    palm = L.cover(L.sd_rbox(u, v, 38.0, 30.0, 24.0))
    fingers = np.zeros_like(palm)
    for fx, top in ((-24.0, -62.0), (0.0, -72.0), (24.0, -62.0)):
        fingers = np.maximum(fingers, L.cover(L.sd_rbox(u - fx, v - (top + 30.0), 11.0, 30.0, 11.0)))
    shape = np.maximum(palm, fingers)
    # dark gaps between the fingers
    gaps = np.zeros_like(palm)
    for gx in (-12.0, 12.0):
        gaps = np.maximum(gaps, L.cover(L.sd_rbox(u - gx, v + 38.0, 1.5, 22.0, 1.5)))
    V.paint(img, shape, WHITE, cx, cy, ext=110)
    L.over(img, V.INNER, gaps * shape * 0.85)
    glow += shape[..., None] * WHITE[0] * 0.12


def hand_chin(img, glow, tap):
    """Hand on the chin like the thinking emoji: a fist at the lower left, the thumb up beside the mouth, the index finger lying under the
    mouth; tap in 0..1 lifts the index fingertip and lets it fall back (the finger turns about its base)."""
    fx, fy = 190.0, 374.0                          # centre of the fist
    fist = L.cover(L.sd_rbox(L.X - fx, L.Y - fy, 40.0, 33.0, 26.0))
    thumb = L.cover(L.sd_segment(L.X, L.Y, fx - 15, fy - 12, fx - 11, fy - 66) - 16.0)
    th = math.radians(-8.0 + 13.0 * tap)           # index angle: negative = tip up
    bx, by = fx + 16.0, fy - 16.0 + 2.0 * tap
    tx, ty = bx + 98.0 * math.cos(th), by + 98.0 * math.sin(th)
    index = L.cover(L.sd_segment(L.X, L.Y, bx, by, tx, ty) - 15.0)
    shape = np.maximum(np.maximum(fist, thumb), index)
    V.paint(img, shape, WHITE, fx + 40, fy - 20, ext=150)
    # thin dark creases: where the curled fingers meet the fist, and the thumb meets the fist
    for (x0, y0, x1, y1) in ((fx - 4, fy + 4, fx + 34, fy + 6), (fx - 6, fy + 19, fx + 32, fy + 20)):
        L.over(img, V.INNER, L.cover(L.sd_segment(L.X, L.Y, x0, y0, x1, y1) - 1.3) * fist * 0.8)
    glow += shape[..., None] * WHITE[0] * 0.12


def thinking_T3(img, glow, t=0.0):
    """The T3 face; t in 0..1 is the phase of the tapping paw."""
    P.eyes_at(img, glow, dx=-10, dy=-14, lid_in=10, lid_out=10)
    cx_r, cx_l = 240 + V.GAP - 10, 240 - V.GAP - 10
    V.stroke(img, glow, (cx_r - 30, V.EY - 112), (cx_r, V.EY - 132), (cx_r + 30, V.EY - 114), 4.4, 4.4, BLUE, cx_r, V.EY - 118)
    V.stroke(img, glow, (cx_l - 30, V.EY - 92), (cx_l, V.EY - 98), (cx_l + 30, V.EY - 88), 4.4, 4.4, BLUE, cx_l, V.EY - 94)
    V.crescent(img, glow, 222, V.EY + 68, 15, -2, 4, BLUE)
    s = math.sin(2 * math.pi * t)
    hand_chin(img, glow, 0.5 * (1 + s))


def render(fn):
    L.setup(2)
    return V.render(fn)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    frames = {}
    for name, level in (("listening_L2_dim", 0.45), ("listening_L2_bright", 1.0)):
        frames[name] = render(lambda i, g, lv=level: (P.attentive_face(i, g), ring_L2(i, g, lv)))
    phases = [0.0, 0.25, 0.5, 0.75]
    for k, ph in enumerate(phases, 1):
        frames[f"thinking_T3_hand_{k}"] = render(lambda i, g, ph=ph: thinking_T3(i, g, ph))
    for n, im in frames.items():
        cv2.imwrite(str(OUT / f"{n}.png"), im[..., ::-1])
    # loop for the GIF: 12 frames of one tapping cycle
    gif = [render(lambda i, g, t=k / 12: thinking_T3(i, g, t)) for k in range(12)]
    (OUT / 'loop').mkdir(exist_ok=True)
    for k, g in enumerate(gif):
        cv2.imwrite(str(OUT / 'loop' / f'{k:02d}.png'), g[..., ::-1])
    try:
        import imageio.v2 as iio
        iio.mimsave(str(OUT / "thinking_T3_hand.gif"), gif, duration=0.09, loop=0)
        print("wrote the GIF")
    except Exception as e:  # noqa: BLE001
        try:
            from PIL import Image
            pil = [Image.fromarray(g) for g in gif]
            pil[0].save(OUT / "thinking_T3_hand.gif", save_all=True, append_images=pil[1:], duration=90, loop=0)
            print("wrote the GIF (Pillow)")
        except Exception as e2:  # noqa: BLE001
            print("no GIF:", e, e2)
    # overview sheet: 3 columns
    cell, pad, head, cols = 330, 10, 30, 3
    names = list(frames)
    labels = {"listening_L2_dim": "Listening L2: dim phase", "listening_L2_bright": "Listening L2: bright phase",
              "thinking_T3_hand_1": "Thinking: finger lifted", "thinking_T3_hand_2": "Thinking: coming down", "thinking_T3_hand_3": "Thinking: finger down", "thinking_T3_hand_4": "Thinking: lifting"}
    order = ["listening_L2_dim", "listening_L2_bright", "thinking_T3_hand_1", "thinking_T3_hand_2", "thinking_T3_hand_3", "thinking_T3_hand_4"]
    rows = (len(order) + cols - 1) // cols
    sheet = np.full((rows * (cell + pad + head) + pad, cols * (cell + pad) + pad, 3), 22, np.uint8)
    for i, n in enumerate(order):
        r, c = divmod(i, cols)
        x0, y0 = pad + c * (cell + pad), pad + r * (cell + pad + head)
        cv2.putText(sheet, labels[n], (x0 + 4, y0 + 20), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (230, 230, 235), 1, cv2.LINE_AA)
        sheet[y0 + head:y0 + head + cell, x0:x0 + cell] = cv2.resize(frames[n], (cell, cell), interpolation=cv2.INTER_AREA)
    cv2.imwrite(str(OUT / "states_final.png"), sheet[..., ::-1])
    print("wrote", OUT / "states_final.png")


if __name__ == "__main__":
    main()
