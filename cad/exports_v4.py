"""CAD exports of v4. Run from the repo root under a memory cap:
    systemd-run --user --scope -p MemoryMax=5G -p MemorySwapMax=0 ~/.local/bin/cadgen +0.8.2 run cad/exports_v4.py
Then run `python3 cad/make_project_v4.py` for the per-part STLs and the Bambu project.
"""
from pathlib import Path

from cadgen import export

import head_v4 as v

ROOT = Path(__file__).resolve().parent.parent / "exports" / "v4"
PLATES = [getattr(v, n) for n in v.PLATE_NAMES]

if __name__ == "__main__":
    export(v.lumi_v4_printed(), ROOT / "STEP" / "lumi_v4_printed_parts.step")
    export(v.lumi_v4_full(), ROOT / "STEP" / "lumi_v4_full_with_electronics.step")
    export(v.lumi_v4_grouped(), ROOT / "STEP" / "lumi_v4_grouped_outer_inner_electronics.step")
    export(v.lumi_v4_bench(), ROOT / "STEP" / "lumi_v4_bench_interior_on_stand.step")
    export(v.lumi_v4_preview(), ROOT / "GLB" / "lumi_v4_preview.glb")
    for fn in PLATES:
        export(fn(), ROOT / "3MF" / f"{fn.__name__}.3mf")
    print("exports written to", ROOT)
