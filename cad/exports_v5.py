"""CAD exports of v5. Run from the repo root under a memory cap:
    systemd-run --user --scope -p MemoryMax=4000M -p MemorySwapMax=0 ~/.local/bin/cadgen +0.8.2 run cad/exports_v5.py
Then `python3 cad/make_project_v5.py` for the per-part STLs and the two Bambu projects. Set PARTS=plates to write only
the print plates (lighter on memory).
"""
import os
from pathlib import Path

from cadgen import export

import head_v5 as v

ROOT = Path(__file__).resolve().parent.parent / "exports" / "v5"

if __name__ == "__main__":
    for fn, name in zip(v.PLATES5, v.PLATE_NAMES):
        export(fn(), ROOT / "3MF" / f"{name}.3mf")
    if os.environ.get("PARTS", "all") != "plates":
        export(v.lumi_v5_printed(), ROOT / "STEP" / "lumi_v5_printed_parts.step")
        export(v.lumi_v5_interior(), ROOT / "STEP" / "lumi_v5_interior_with_electronics.step")
        export(v.lumi_v5_bench(), ROOT / "STEP" / "lumi_v5_bench_interior_on_stand.step")
        export(v.lumi_v5_preview(), ROOT / "GLB" / "lumi_v5_preview.glb")
    print("exports written to", ROOT)
