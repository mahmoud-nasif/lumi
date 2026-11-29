"""Per-part STLs and the two Bambu Studio projects of v6, from exports/v6/3MF (plain Python, no cadgen):
    python3 cad/make_project_v6.py
Same pipeline as make_project_v4.py (welded meshes, A1 settings, one plate per filament). v6 differs in one thing that matters:
NO part needs supports and none needs a brim, so the project switches neither on. Print with supports OFF.
"""
from pathlib import Path

import make_project_v4 as mp

mp.ROOT = Path(__file__).resolve().parent.parent / "exports" / "v6"
mp.PROJECTS = {
    "lumi_v6_core": [
        ("core_1_grey", "1 GREY core: base tray, servo frame, bearing tower, head adapter, camera pod + strap, display plate, speaker cup, screw test coupon", 1),
    ],
    "lumi_v6_skin": [
        ("skin_1_grey_body", "1 GREY body shell", 1),
        ("skin_2_grey_head", "2 GREY head front + rear cap", 1),
        ("skin_3_white", "3 WHITE ears, arms, feet, tail", 1),
        ("skin_4_pink", "4 PINK ear inlays, cheeks, collar with bow", 1),
        ("skin_5_dark", "5 DARK lens bezel, 2 chest buttons", 1),
    ],
}
mp.SUPPORT = set()
mp.BRIM = {}

if __name__ == "__main__":
    mp.main()
