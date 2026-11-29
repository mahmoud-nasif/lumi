"""Build the assembled Lumi v4 for the CAD viewer and print one link per model. Run it through cad/view_v4.sh (memory cap).
    lumi_v4_grouped   every part in place, in three groups (outer_shell, inner_frame, electronics): use the viewer's part
                      tree to hide / show / isolate a part or a whole group, and its Explode slider to pull the parts apart
    lumi_v4_exploded  the hand-tuned explode (each part along its own assembly direction, cad/explode_v4.py)
    lumi_v4_bench     the interior on the bench stand, as it is wired and tested before the shells are printed
Never snapshot lumi_v4_grouped as a whole (the worker runs out of memory); the live viewer page is fine.
"""
import explode_v4 as x
import head_v4 as v

if __name__ == "__main__":
    v.lumi_v4_grouped()
    x.lumi_v4_exploded()
    v.lumi_v4_bench()
