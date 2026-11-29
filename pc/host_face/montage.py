"""Turn the PPMs of host_render into a contact sheet in the layout of visor_all.png (circle mask, 3 x 4)."""
import sys, pathlib
import numpy as np, cv2
d = pathlib.Path(sys.argv[1]); out = sys.argv[2]
names = ["neutral", "happy", "love", "surprised", "sad", "angry", "sleepy", "dizzy", "wink", "cool", "laugh"]
cell, pad, head, cols = 330, 10, 28, 4
sheet = np.full((3 * (cell + pad + head) + pad, cols * (cell + pad) + pad, 3), 22, np.uint8)
yy, xx = np.mgrid[0:480, 0:480].astype(np.float32)
mask = np.clip(240 - np.hypot(xx + .5 - 240, yy + .5 - 240), 0, 1)[..., None]
for i, n in enumerate(names):
    im = cv2.imread(str(d / f"{n}.ppm"))[..., ::-1].astype(np.float32) * mask
    im = cv2.resize(im.astype(np.uint8), (cell, cell), interpolation=cv2.INTER_AREA)
    j = i + 1; r, c = divmod(j, cols)
    x0, y0 = pad + c * (cell + pad), pad + r * (cell + pad + head)
    cv2.putText(sheet, n, (x0 + 6, y0 + 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (230, 230, 235), 1, cv2.LINE_AA)
    sheet[y0 + head:y0 + head + cell, x0:x0 + cell] = im
cv2.imwrite(out, sheet[..., ::-1])
