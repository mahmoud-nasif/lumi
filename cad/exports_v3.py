"""Standing deliverables of CAD v3. Run from the repo root under a memory cap:
    systemd-run --user --scope -p MemoryMax=4G -p MemorySwapMax=0 ~/.local/bin/cadgen +0.8.2 run cad/exports_v3.py
Writes exports/v3/{STEP,STL,3MF}. STEP = editable assemblies (world coordinates, named parts, colours),
STL = one print-oriented file per part, 3MF = one print job per plate (one colour per plate, Bambu A1).
"""
from pathlib import Path

from cadgen import export

import head_v3 as v

ROOT = Path(__file__).resolve().parent.parent / "exports" / "v3"

PARTS = [
    v.p_test_face, v.p_front, v.p_rear, v.p_carrier, v.p_spk_clamp,
    v.p_ear_outer, v.p_ear_inner, v.p_teeth, v.p_cheek, v.p_crown,
    v.p_adapter_sg90, v.p_adapter_gh37d, v.p_base_cup_sg90, v.p_base_cup_gh37d, v.p_base_plate,
]
PLATES = [
    v.plate_0_grey_test_face, v.plate_1_grey_front, v.plate_2_grey_lid_carrier, v.plate_3_grey_base_sg90, v.plate_3_grey_base_gh37d,
    v.plate_4_white, v.plate_5_pink,
]

if __name__ == "__main__":
    export(v.lumi_v3_printed(), ROOT / "STEP" / "lumi_v3_printed_parts.step")
    export(v.lumi_v3_full(), ROOT / "STEP" / "lumi_v3_full_with_electronics.step")
    for fn in PARTS:
        doc = fn()
        export(doc, ROOT / "STL" / f"{fn.__name__[2:]}.stl")
    for fn in PLATES:
        doc = fn()
        export(doc, ROOT / "3MF" / f"{fn.__name__}.3mf")
    print("exports written to", ROOT)
