"""Export single v5 parts as STL in their print orientation (as on the plates), for cad/printcheck_v5.py. Light: no plates.
    ~/.local/bin/cadgen +0.8.2 run cad/stl_parts_v5.py                 # the interior plate + floor + head cap
    PARTS=servo_deck,bearing_tower ~/.local/bin/cadgen +0.8.2 run cad/stl_parts_v5.py
Then: uv run --no-project cad/printcheck_v5.py servo_deck bearing_tower ...   (WHERE=1 also lists where the thin walls are)
"""
import os
from pathlib import Path

import build123d as bd

import head_v5 as v

ROOT = Path(__file__).resolve().parent.parent / "exports" / "v5" / "STL"
DEFAULT = ("bench_stand", "servo_deck", "display_plate", "camera_pod", "camera_lock", "head_adapter", "bearing_tower",
           "port_usbc", "port_cable", "floor", "head_cap")

if __name__ == "__main__":
    want = [p for p in os.environ.get("PARTS", ",".join(DEFAULT)).split(",") if p]
    jobs = {}
    for plate, items in v.jobs5().items():
        for lab, sh, rot, x, y, col in items:
            jobs[lab] = (sh, rot, col)
    for name in want:
        sh, rot, col = jobs[name]
        raw = os.environ.get("RAW") == "1"                      # model frame (no print rotation): the check then reports model x, y
        q = sh if raw else v.pr(sh, rot, 0.0, 0.0, name, col)
        out = ROOT / (f"raw_{name}.stl" if raw else f"{name}.stl")
        bd.export_stl(q, str(out), tolerance=0.01, angular_tolerance=0.1)
        print("wrote", out, flush=True)
