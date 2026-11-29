"""Export v6 parts as STL in their print orientation (bed at z = 0) for cad/dfm_check_v6.py.
    ~/.local/bin/cadgen +0.8.2 run cad/stl_parts_v6.py                    # every part
    PARTS=base_tray,body_shell ~/.local/bin/cadgen +0.8.2 run cad/stl_parts_v6.py
Then: uv run --no-project cad/dfm_check_v6.py [part ...]
"""
import os
from pathlib import Path

import build123d as bd

import head_v6 as v

ROOT = Path(__file__).resolve().parent.parent / "exports" / "v6" / "STL"

if __name__ == "__main__":
    ROOT.mkdir(parents=True, exist_ok=True)
    jobs = {}
    for plate, items in v.jobs6().items():
        for lab, sh, rot, x, y, col in items:
            jobs[lab] = (sh, rot, col)
    want = [p for p in os.environ.get("PARTS", ",".join(jobs)).split(",") if p]
    for name in want:
        sh, rot, col = jobs[name]
        q = v.pr(sh, rot, 0.0, 0.0, name, col)
        bd.export_stl(q, str(ROOT / f"{name}.stl"), tolerance=0.01, angular_tolerance=0.1)
        print("wrote", name, f"{q.volume / 1000:.2f} cm3", flush=True)
