"""Build the v6 whole-robot models for the CAD viewer and print one link per model (engine under a memory cap, never snapshot them whole):
    lumi_v6_grouped   every part in place, grouped outer_shell / core / electronics (assembly)
    lumi_v6_preview   the outside only, with the black glass and eyes (the look)
Run:  cadgen +0.8.2 run cad/show_v6.py
"""
import head_v6 as v

if __name__ == "__main__":
    for m in (v.lumi_v6_grouped, v.lumi_v6_preview):
        d = m()
        print(f"   {d.shape.label}: {d.url}", flush=True)
