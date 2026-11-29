# /// script
# requires-python = ">=3.10"
# dependencies = ["trimesh", "numpy", "shapely", "rtree", "scipy", "networkx", "lxml"]
# ///
"""Printability check of the exported per-part STLs (exports/v5/STL, already in print orientation, bed at z = 0).
    uv run cad/printcheck_v5.py [part ...]        # all parts if none named; plain Python, no cadgen
Writes exports/v5/printcheck/report.txt and one heatmap 3MF per part (open with cad/cadgen viewer --json FILE):
    blue   = touches the bed           red    = flat ceiling (needs a bridge or support)
    orange = overhang > 45 deg         grey   = fine
Per part it reports the first layer (area, mean width), overhangs, flat ceilings, floating islands (a layer region with
nothing under it: spaghetti without support) and volume thinner than one / two line widths (0.42 mm nozzle line).
Supports: the per-part list in make_project_v5.py (SUPPORT) only applies when the 3MF PROJECT is opened
(File > Open Project); STLs dragged in on their own print with supports OFF (the project default).
"""
import re
import sys
import zipfile
from pathlib import Path

import numpy as np
import shapely
import trimesh
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parent.parent / "exports" / "v5"
OUT = ROOT / "printcheck"
LH, LW = 0.2, 0.42
WHERE = __import__('os').environ.get('WHERE') == '1'
BRIDGE_MAX = 10.0      # mm: a flat ceiling with a shorter span bridges cleanly in PLA
GAP_MIN = 3.0          # mm between parts on a plate (brim parts: + 5 mm)
BRIM_PARTS = {"body_shell", "bench_stand"}
SRC = (Path(__file__).resolve().parent / "make_project_v5.py").read_text()
SUPPORT = set(re.search(r"SUPPORT = \{([^}]*)\}", SRC).group(1).replace('"', "").replace(" ", "").split(","))
SUPPORT |= {"ear"} if {"ear_1", "ear_2"} & SUPPORT else set()

GREY, BLUE, ORANGE, RED = [170, 170, 170, 255], [40, 110, 230, 255], [245, 150, 30, 255], [220, 30, 30, 255]


def union(sec):
    if sec is None:
        return shapely.Polygon()
    try:
        ps = [p for p in sec.polygons_full if p.is_valid and p.area > 1e-4]
    except ValueError:                       # a slice through a mesh defect: take the closed loops as they are
        ps = [shapely.Polygon(p).buffer(0) for p in sec.discrete if len(p) > 3]
    return unary_union(ps) if ps else shapely.Polygon()


def pieces(g):
    return [] if g.is_empty else list(getattr(g, "geoms", [g]))


CLASSES = (("fine", GREY), ("overhang45", ORANGE), ("flat_ceiling", RED), ("on_bed", BLUE))


def write_heatmap(path, m, cls):
    mats = "".join(f'<base name="{n}" displaycolor="#{c[0]:02X}{c[1]:02X}{c[2]:02X}FF"/>' for n, c in CLASSES)
    objs, items = [], []
    for k, (label, _c) in enumerate(CLASSES):
        idx = np.where(cls == k)[0]
        if not len(idx):
            continue
        sub = m.submesh([idx], append=True)
        v = "".join(f'<vertex x="{x:.4f}" y="{y:.4f}" z="{z:.4f}"/>' for x, y, z in sub.vertices)
        t = "".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in sub.faces)
        oid = len(objs) + 2
        objs.append(f'<object id="{oid}" type="model" name="{label}" pid="1" pindex="{k}"><mesh><vertices>{v}</vertices>'
                    f'<triangles>{t}</triangles></mesh></object>')
        items.append(f'<item objectid="{oid}"/>')
    model = ('<?xml version="1.0" encoding="UTF-8"?><model unit="millimeter" xml:lang="en-US" '
             'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"><resources>'
             f'<basematerials id="1">{mats}</basematerials>{"".join(objs)}</resources><build>{"".join(items)}</build></model>')
    types = ('<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", types)
        z.writestr("_rels/.rels", rels)
        z.writestr("3D/3dmodel.model", model)


def analyse(path):
    m = trimesh.load(path, force="mesh")
    lo, hi = m.bounds
    zs = np.arange(lo[2] + LH / 2, hi[2], LH)
    L = [union(s) for s in m.section_multiplane([0, 0, 0], [0, 0, 1], list(zs))]
    first = L[0]
    n, c, a = m.face_normals, m.triangles_center, m.area_faces
    off = c[:, 2] > lo[2] + 0.3
    over = (n[:, 2] < -np.cos(np.radians(45))) & off
    flat = (n[:, 2] < -0.985) & off
    bed = (n[:, 2] < -0.985) & ~off
    # flat ceilings: one region each; a bridge is fine when its short span is small and it has no hole in it
    wide = []
    idx = np.where(flat)[0]
    if len(idx):
        for comp in m.submesh([idx], append=True).split(only_watertight=False):
            if comp.area < 2.0:
                continue
            U = unary_union([shapely.Polygon(t[:, :2]).buffer(0.01) for t in comp.triangles])
            span = 2 * shapely.maximum_inscribed_circle(U, 0.05).length      # widest circle inside = the bridge's short span
            holes = sum(len(g.interiors) for g in pieces(U))
            if span > BRIDGE_MAX or (holes and span > 3.0):                   # a narrow ring around a hole prints as an overhang
                wide.append((round(float(comp.triangles_center[:, 2].mean()), 1), round(span, 1), holes))
    islands, thin1, thin2 = [], 0.0, 0.0
    where = {}
    for i, P in enumerate(L):
        if P.is_empty:
            continue
        thin1 += (P.area - P.buffer(-LW / 2).buffer(LW / 2).area) * LH
        thin2 += (P.area - P.buffer(-LW).buffer(LW).area) * LH
        if WHERE:
            for g in pieces(P.difference(P.buffer(-LW / 2).buffer(LW / 2))):
                if g.area > 0.02:
                    c = g.centroid
                    k = (round(c.x / 3) * 3, round(c.y / 3) * 3)
                    w = where.setdefault(k, [0.0, zs[i], zs[i]])
                    w[0] += g.area * LH
                    w[2] = zs[i]
        if i and not P.is_empty:
            for g in pieces(P):
                if g.area >= 0.05 and (L[i - 1].is_empty or not g.intersects(L[i - 1])):
                    islands.append((round(float(zs[i]), 1), round(g.area, 1), round(g.centroid.x, 1), round(g.centroid.y, 1)))
    # heatmap: one object per class, coloured through 3MF base materials (the viewer ignores GLB vertex / face colours)
    cls = np.zeros(len(m.faces), int)
    cls[over], cls[flat], cls[bed] = 1, 2, 3
    write_heatmap(OUT / f"{path.stem}.3mf", m, cls)
    name = path.stem
    sup = name in SUPPORT
    width = 2 * first.area / first.length if first.length else 0
    r = dict(part=name, size="x".join(f"{v:.0f}" for v in hi - lo), first=first.area, width=width, over=a[over].sum(),
             flat=a[flat].sum(), islands=islands, thin1=thin1, thin2=thin2, support=sup, wide=wide)
    # verdict
    flags = []
    if width < 0.8 or first.area < 20:
        flags.append(f"first layer only {first.area:.1f} mm2, {width:.2f} mm wide")
    elif width < 2.0 and hi[2] - lo[2] > 20:
        flags.append(f"tall part on a {width:.1f} mm wide rim (brim)")
    if islands:
        flags.append(f"{len(islands)} floating island(s) from z {islands[0][0]}")
    if not sup and wide:
        flags.append("flat ceiling(s) too wide to bridge or bridging a hole, no support: " +
                     ", ".join(f"z {z} span {sp}" + (" over a hole" if h else "") for z, sp, h in wide[:3]))
    if thin1 > 2:
        flags.append(f"{thin1:.1f} mm3 thinner than one line")
    r["flags"] = flags
    if WHERE and islands:
        print(f"   {name}: islands (z, mm2, x, y): {islands[:8]}", flush=True)
    if WHERE and where:
        top = sorted(where.items(), key=lambda kv: -kv[1][0])[:8]
        print(f"   {name}: thinner than one line at (x, y) [mm3, z from-to]: " +
              "; ".join(f"({k[0]}, {k[1]}) {w[0]:.2f} z {w[1]:.1f}-{w[2]:.1f}" for k, w in top), flush=True)
    return r


def plate_layout():
    """every plate 3MF in exports/v5/3MF: parts inside the bed and not touching each other (footprint = convex hull)"""
    out = ["plate layout (gap between part footprints, mm; brim parts need 5 mm more):"]
    for f in sorted((ROOT / "3MF").glob("*.3mf")):
        sc = trimesh.load(f, force="scene")
        feet = []
        for node in sc.graph.nodes_geometry:
            T, g = sc.graph[node]
            v = trimesh.transform_points(sc.geometry[g].vertices, T)
            feet.append((node, shapely.MultiPoint(v[:, :2]).convex_hull, v))
        bad = []
        for i, (na, A, va) in enumerate(feet):
            if va[:, :2].min() < 0 or va[:, :2].max() > 256:
                bad.append(f"{na} off the bed")
            for nb, B, _ in feet[i + 1:]:
                need = GAP_MIN + (5.0 if any(k in na or k in nb for k in BRIM_PARTS) else 0.0)
                d = A.distance(B)
                if d < need:
                    bad.append(f"{na} / {nb} {d:.1f}")
        out.append(f"  {f.stem:24s} {len(feet)} parts  " + ("ok" if not bad else "PROBLEM: " + "; ".join(bad)))
    return out


def main():
    names = sys.argv[1:]
    files = [ROOT / "STL" / f"{n}.stl" for n in names] if names else sorted((ROOT / "STL").glob("*.stl"))
    lines = [f"{'part':18s} {'size mm':>12s} {'L1 mm2':>7s} {'L1 w':>5s} {'ovh45':>6s} {'ceil':>5s} {'isl':>3s} "
             f"{'<1line':>6s} {'<2line':>6s} sup  verdict"]
    for f in files:
        r = analyse(f)
        lines.append(f"{r['part']:18s} {r['size']:>12s} {r['first']:7.1f} {r['width']:5.2f} {r['over']:6.0f} {r['flat']:5.0f} "
                     f"{len(r['islands']):3d} {r['thin1']:6.1f} {r['thin2']:6.1f}  {'Y' if r['support'] else '-'}   "
                     + ("; ".join(r["flags"]) or "ok"))
        print(lines[-1], flush=True)
    layout = plate_layout()
    lines += [""] + layout
    print("\n" + "\n".join(layout))
    (OUT / "report.txt").write_text("\n".join(lines) + "\n")
    print(f"\nwrote {OUT / 'report.txt'} and {len(files)} heatmaps (3MF) in {OUT}")


if __name__ == "__main__":
    main()
