"""CAD exports of v6. Run from the repo root inside the capped engine (CLAUDE.md, hazard 2b):
    ~/.local/bin/cadgen +0.8.2 run cad/exports_v6.py            # the six print plates (3MF) and the preview (GLB)
    PARTS=step ~/.local/bin/cadgen +0.8.2 run cad/exports_v6.py  # also the STEP files (needs about 4 GB free; run `cadgen stop` first)
Then `python3 cad/make_project_v6.py` for the per-part STLs and the two Bambu projects, and
`uv run --no-project cad/dfm_check_v6.py` for the print check of those STLs.
"""
import os
from pathlib import Path

from cadgen import export

import head_v6 as v

ROOT = Path(__file__).resolve().parent.parent / "exports" / "v6"

if __name__ == "__main__":
    for fn, name in zip(v.PLATES6, v.PLATE_NAMES6):
        export(fn(), ROOT / "3MF" / f"{name}.3mf")
        print("wrote plate", name, flush=True)
    export(v.lumi_v6_preview(), ROOT / "GLB" / "lumi_v6_preview.glb")
    if os.environ.get("PARTS") == "step":
        export(v.lumi_v6_core(), ROOT / "STEP" / "lumi_v6_core_with_electronics.step")
        export(v.lumi_v6_preview(), ROOT / "STEP" / "lumi_v6_outside.step")
    print("exports written to", ROOT)
