"""Per-part STLs and the two Bambu Studio projects of v5, from exports/v5/3MF (plain Python, no cadgen):
    python3 cad/make_project_v5.py
Same pipeline as make_project_v4.py (welded meshes, A1 settings, one plate per filament); only the paths, plate names
and per-object supports differ.
"""
from pathlib import Path

import make_project_v4 as mp

mp.ROOT = Path(__file__).resolve().parent.parent / "exports" / "v5"
mp.PROJECTS = {
    "lumi_v5_interior": [
        ("interior_1_grey", "1 GREY bench stand, deck, display plate, camera pod + lock key, head adapter, bearing tower, 2 port cartridges", 1),
        ("interior_2_white_floor", "2 WHITE floor (key post, USB-C pins)", 1),
    ],
    "lumi_v5_outer": [
        ("outer_1_grey_body", "1 GREY body shell (with pegs)", 1),
        ("outer_2_grey_head", "2 GREY head front + cap + speaker cup", 1),
        ("outer_3_white", "3 WHITE ears, arms, feet, tail", 1),
        ("outer_4_pink", "4 PINK ear inlays, cheeks, collar, bow", 1),
        ("outer_5_black_buttons", "5 BLACK chest buttons", 1),
    ],
}
# supports where an overhang cannot be designed out (see printcheck_v5.py): head_cap (spigot ring), ears (pegs lie flat),
# arms, tail, bow, collar (the dish of the push-on side above the flat land; hidden when fitted)
mp.SUPPORT = {"head_cap", "collar", "bow", "arm_L", "arm_R", "tail", "ear_1", "ear_2"}
mp.BRIM = {"body_shell": "outer_and_inner", "bench_stand": "outer_and_inner"}

if __name__ == "__main__":
    mp.main()
