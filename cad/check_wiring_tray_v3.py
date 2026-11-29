"""Tray clearance for the wiring board v3 supply wires (2026-11-25).
    uv run --no-project --with trimesh --with numpy --with shapely --with scipy --with networkx --with rtree python -I cad/check_wiring_tray_v3.py
Reads exports/v6/STL/base_tray.stl (print frame, centred on (58, 58); shifted to the v6 world frame here), cuts it at several heights and
checks: (1) the case footprint is free of tray material, (2) a Ø1.5 wire leaving each supply exit has at least MIN_RUN mm of free floor
before it meets tray material at wire height, and the space above (world z >= 6) is free so the wire can bend up.
Numbers below mirror cad/wiring_board_v3.py (X0, X1, SUP_Y_P5V, SUP_Y_GND; floor of the case at world z 3.0).
"""
import sys
from pathlib import Path

import numpy as np
import trimesh
from shapely.affinity import affine_transform
from shapely.geometry import Point, box
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parent.parent
X0, X1, Y0, Y1 = -20.5, 0.5, -15.0, 15.0
EXITS = {"+5V (back wall)": (X0, 7.1, -1.0), "GND (front wall)": (X1, 11.1, +1.0)}
WIRE_R = 0.75
MIN_RUN = 4.0                       # mm of free floor the wire needs to bend up (22 AWG, about 3 mm bend radius)

m = trimesh.load(ROOT / "exports/v6/STL/base_tray.stl")
m.apply_translation([-58.0, -58.0, 0.0])


def solid_at(zw):
    sec = m.section(plane_origin=[0, 0, zw], plane_normal=[0, 0, 1])
    if sec is None:
        return None
    p2, T = sec.to_2D()
    a = [T[0, 0], T[0, 1], T[1, 0], T[1, 1], T[0, 3], T[1, 3]]
    return unary_union([affine_transform(pg, a) for pg in p2.polygons_full])


ok = True
for zw in (3.2, 4.2, 5.0, 6.0, 8.0, 10.0, 12.0, 14.0):
    S = solid_at(zw)
    if S is None:
        continue
    foot = S.intersection(box(X0, Y0, X1, Y1)).area
    runs = []
    for name, (xw, y, d) in EXITS.items():
        run = None
        for s in np.arange(0.0, 20.0, 0.1):
            if S.intersects(Point(xw + d * s, y).buffer(WIRE_R)):
                run = s
                break
        runs.append((name, run))
        if zw <= 5.8 and run is not None and run < MIN_RUN:
            ok = False
        if zw >= 6.0 and run is not None and run < MIN_RUN:
            ok = False
    ok = ok and foot < 0.01
    print(f"world z {zw:5.1f}: case footprint overlap {foot:.2f} mm2; " + ", ".join(f"{n}: {'>20' if r is None else f'{r:.1f}'} mm free" for n, r in runs), flush=True)
print("ALL PASS" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
