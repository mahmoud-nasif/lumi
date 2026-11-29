# /// script
# requires-python = ">=3.10"
# dependencies = ["trimesh", "numpy", "shapely", "rtree", "scipy", "networkx", "lxml"]
# ///
"""Strict design-for-manufacturing gate for parts that print with SUPPORTS OFF (Bambu A1, 0.4 mm nozzle, 0.2 mm layers).
    uv run --no-project cad/dfm_check_v6.py [--root exports/v6] [part ...]     # all parts if none named; plain Python, no cadgen
Reads <root>/STL/*.stl (print orientation, bed at z = 0), writes <root>/dfm/report.txt. Exit code is always 0.
A part passes only if every rule passes (thresholds are the constants below):
  R1 first layer   area >= 60 mm2 (>= 20 mm2 for parts up to 5 mm tall), (area >= 150 mm2 or height <= 15 mm), mean width 2A/perimeter >= 1.6 mm
  R2 islands       no layer region (>= 0.05 mm2) without any overlap with the layer below
  R3 overhang      P_i minus P_(i-1).buffer(0.30) (about 56 deg from vertical); pieces under 0.3 mm2 dropped; a piece anchored
                   on opposite sides over <= 10 mm is a bridge, so is the roof of an enclosed channel or pocket up to 10 mm
                   wide; everything else counts, total must be <= 12 mm2
  R4 thin walls    volume of features narrower than 1.2 mm (3 lines; 0.02 mm tolerance) that stay that thin at the same place
                   over 1.6 mm of height (a wall, a rib, a pin; not the top of a ridge or a sloped edge), must be <= 6 mm3
  R5 slender pins  a connected piece under 7 mm2 that stays that small for more than 2 mm of height
"""
import sys
import time
from pathlib import Path

import numpy as np
import shapely
import trimesh
from shapely.ops import unary_union

LH = 0.2
R1_AREA, R1_AREA_TALL, R1_TALL_H, R1_WIDTH = 60.0, 150.0, 15.0, 1.6
R1_AREA_FLAT, R1_FLAT_H = 20.0, 5.0
Z_OFF = 0.1037          # slices never fall exactly on a face that sits on a 0.1 mm grid (a coplanar slice gives garbage)
THIN_PERSIST = 8        # layers (1.6 mm)
ISLAND_MIN = 0.05
OVH_STEP, OVH_MIN, BRIDGE_MAX, OVH_TOTAL, CONTACT = 0.30, 0.3, 10.0, 12.0, 0.35
THIN_R, THIN_TOL, THIN_PIECE, THIN_LONG, THIN_TOTAL = 0.6, 0.02, 0.15, 1.5, 6.0
PIN_AREA, PIN_HEIGHT, PIN_LINK = 7.0, 2.0, 1.0
ENCLOSED = 0.85         # share of an overhang piece's outline that lies on supported material for it to count as an enclosed roof
RULES = ("R1", "R2", "R3", "R4", "R5")


def union(sec):
    """one layer as a shapely geometry (robust against slices through mesh defects, as in printcheck_v5)"""
    if sec is None:
        return shapely.Polygon()
    try:
        ps = [p for p in sec.polygons_full if p.is_valid and p.area > 1e-4]
    except ValueError:
        ps = [shapely.Polygon(p).buffer(0) for p in sec.discrete if len(p) > 3]
    return unary_union(ps) if ps else shapely.Polygon()


def parts_of(g):
    return [] if g.is_empty else list(shapely.get_parts(g))


def rect(g):
    """minimum rotated rectangle of a piece: (side1, side2, unit axis along side1, unit axis along side2)"""
    r = shapely.minimum_rotated_rectangle(g)
    if r.geom_type != "Polygon":
        return 0.0, 0.0, np.array([1.0, 0.0]), np.array([0.0, 1.0])
    c = np.array(r.exterior.coords)
    e1, e2 = c[1] - c[0], c[2] - c[1]
    l1, l2 = float(np.hypot(*e1)), float(np.hypot(*e2))
    return l1, l2, e1 / max(l1, 1e-9), e2 / max(l2, 1e-9)


def bridge_span(g, supported):
    """span (mm) if the overhang piece g is a bridge anchored on opposite sides of `supported`, else None.
    Axis a counts when contact exists in the lowest and in the highest 25 % along a, and that contact lies in the middle 50 %
    of the other axis b (so a ledge hanging off ONE wall, whose contact line runs along a, is not taken for a bridge)."""
    l1, l2, u, v = rect(g)
    pts = shapely.get_coordinates(shapely.segmentize(g.boundary, 0.25))
    near = shapely.distance(shapely.points(pts), supported) < CONTACT
    ct = pts[near]
    if not len(ct):
        return None
    # the roof of a narrow channel or of a small pocket (a ring groove, a counterbore): supported all round, every bridge line is short
    mean_w = 2 * g.area / max(g.length, 1e-9)
    if near.mean() >= ENCLOSED and 2 * mean_w <= BRIDGE_MAX:
        return 2 * mean_w
    if min(l1, l2) > BRIDGE_MAX:
        return None
    best = None
    for a, b in ((u, v), (v, u)):
        ta, tb, ca, cb = pts @ a, pts @ b, ct @ a, ct @ b
        ext = ta.max() - ta.min()
        if ext > BRIDGE_MAX:
            continue
        mid = (cb >= tb.min() + 0.25 * np.ptp(tb)) & (cb <= tb.max() - 0.25 * np.ptp(tb))
        if (mid & (ca <= ta.min() + 0.25 * ext)).any() and (mid & (ca >= ta.max() - 0.25 * ext)).any():
            best = ext if best is None else min(best, ext)
    return best


def fmt(items):
    return "; ".join(items) if items else "-"


def analyse(path):
    m = trimesh.load(path, force="mesh")
    lo, hi = m.bounds
    size = hi - lo
    zs = np.arange(lo[2] + Z_OFF, hi[2], LH)
    L = [union(s) for s in m.section_multiplane([0, 0, 0], [0, 0, 1], list(zs))]
    del m
    res, txt = {}, {}

    # R1 first layer
    first = L[0]
    per = first.length
    width = 2 * first.area / per if per else 0.0
    need = R1_AREA_FLAT if size[2] <= R1_FLAT_H else R1_AREA
    ok = first.area >= need and (first.area >= R1_AREA_TALL or size[2] <= R1_TALL_H) and width >= R1_WIDTH
    res["R1"] = ok
    txt["R1"] = f"first layer {first.area:.1f} mm2, mean width {width:.2f} mm, height {size[2]:.1f} mm"

    islands, ovh, bridges, thin_vol = [], [], [], 0.0
    thin_where, small_runs, active = {}, [], []          # active: [x, y, z_from, z_to, min_area]
    thin_layers = {}
    prev_buf = None
    for i, P in enumerate(L):
        if P.is_empty:
            prev_buf = None
            active = []
            continue
        z = float(zs[i])
        ps = parts_of(P)
        # R5 slender pins: small pieces linked through consecutive layers by centroid distance
        small = [(g.centroid.x, g.centroid.y, g.area) for g in ps if g.area < PIN_AREA]
        nxt, used = [], set()
        for x, y, a in small:
            cand = [(np.hypot(r[0] - x, r[1] - y), k) for k, r in enumerate(active) if k not in used]
            d, k = min(cand) if cand else (9e9, -1)
            if d < PIN_LINK:
                used.add(k)
                r = active[k]
                nxt.append([x, y, r[2], z, min(r[4], a)])
            else:
                nxt.append([x, y, z, z, a])
        small_runs += [r for k, r in enumerate(active) if k not in used]
        active = nxt
        # R4 thin walls: what a 0.6 mm opening removes
        r = THIN_R - THIN_TOL            # 0.02 mm tolerance: a wall drawn at exactly 1.2 mm (3 lines) is not thin
        thin = P.difference(P.buffer(-r, 8).buffer(r, 8))
        thin_layers[i] = unary_union([g for g in parts_of(thin) if g.area >= THIN_PIECE and max(rect(g)[:2]) >= THIN_LONG] or [shapely.Polygon()])
        if i and not L[i - 1].is_empty:
            # R2 islands
            shapely.prepare(L[i - 1])
            hit = shapely.intersects(np.array(ps, dtype=object), L[i - 1]) if ps else []
            islands += [(round(z, 1), round(g.area, 1), round(g.centroid.x, 1), round(g.centroid.y, 1))
                        for g, h in zip(ps, hit) if g.area >= ISLAND_MIN and not h]
            # R3 overhang: what sticks out more than 0.30 mm past the (grown) layer below
            for g in parts_of(P.difference(prev_buf)):
                if g.area < OVH_MIN:
                    continue
                span = bridge_span(g, prev_buf)
                if span is not None:
                    bridges.append(span)
                else:
                    ovh.append((round(z, 1), round(g.area, 1), round(g.centroid.x, 1), round(g.centroid.y, 1)))
        elif i:
            islands += [(round(z, 1), round(g.area, 1), round(g.centroid.x, 1), round(g.centroid.y, 1))
                        for g in ps if g.area >= ISLAND_MIN]
        prev_buf = P.buffer(OVH_STEP, 4)
    small_runs += active
    # R4: a thin region counts where it is also thin 1.6 mm higher or lower (the same place): walls and ribs, not ridge tops
    empty = shapely.Polygon()
    for i, T in thin_layers.items():
        if T.is_empty:
            continue
        other = unary_union([thin_layers.get(i + THIN_PERSIST, empty), thin_layers.get(i - THIN_PERSIST, empty)])
        for g in parts_of(T.intersection(other)):
            if g.area < 0.05:
                continue
            thin_vol += g.area * LH
            c = g.centroid
            w = thin_where.setdefault((round(c.x / 3) * 3, round(c.y / 3) * 3), [0.0, float(zs[i]), float(zs[i])])
            w[0] += g.area * LH
            w[2] = float(zs[i])

    res["R2"] = not islands
    txt["R2"] = f"{len(islands)} island(s) (z, mm2, x, y): " + fmt([str(t) for t in islands[:6]])
    tot = sum(t[1] for t in ovh)
    res["R3"] = tot <= OVH_TOTAL
    worst = sorted(ovh, key=lambda t: -t[1])[:6]
    txt["R3"] = (f"overhang {tot:.1f} mm2 (limit {OVH_TOTAL:g}), {len(bridges)} bridge piece(s), longest span "
                 f"{max(bridges, default=0):.1f} mm; worst (z, mm2, x, y): " + fmt([str(t) for t in worst]))
    res["R4"] = thin_vol <= THIN_TOTAL
    top = sorted(thin_where.items(), key=lambda kv: -kv[1][0])[:6]
    txt["R4"] = (f"thin volume {thin_vol:.2f} mm3 (limit {THIN_TOTAL:g}); worst (x, y, mm3, z): "
                 + fmt([f"({k[0]}, {k[1]}, {w[0]:.2f}, {w[1]:.1f}-{w[2]:.1f})" for k, w in top]))
    pins = sorted((r for r in small_runs if r[3] - r[2] + LH > PIN_HEIGHT), key=lambda r: r[2] - r[3])
    res["R5"] = not pins
    txt["R5"] = f"{len(pins)} slender pin(s) (x, y, z, min mm2): " + fmt(
        [f"({r[0]:.1f}, {r[1]:.1f}, {r[2]:.1f}-{r[3]:.1f}, {r[4]:.1f})" for r in pins[:6]])
    return "x".join(f"{v:.0f}" for v in size), res, txt


def main():
    args = sys.argv[1:]
    root = Path(__file__).resolve().parent.parent / "exports" / "v6"
    if "--root" in args:
        k = args.index("--root")
        root = Path(args[k + 1]).resolve()
        del args[k:k + 2]
    files = [root / "STL" / f"{n}.stl" for n in args] if args else sorted((root / "STL").glob("*.stl"))
    t0 = time.time()
    lines, table = [f"DFM check, supports OFF, root {root}", ""], []
    for f in files:
        if not f.exists():
            lines += [f"PART {f.stem}  missing: {f}", ""]
            continue
        size, res, txt = analyse(f)
        ok = all(res.values())
        lines.append(f"PART {f.stem}  {size} mm  {'PASS' if ok else 'FAIL'}")
        lines += [f"  {r} {'PASS' if res[r] else 'FAIL'} {txt[r]}" for r in RULES] + [""]
        table.append((f.stem, res, ok))
        print("\n".join(lines[-7:]), flush=True)
    summ = [f"{'part':20s} " + " ".join(RULES) + "  result"]
    summ += [f"{n:20s} " + "  ".join("P" if res[r] else "F" for r in RULES) + f"  {'PASS' if ok else 'FAIL'}" for n, res, ok in table]
    summ.append(f"\n{sum(ok for *_, ok in table)} of {len(table)} parts pass ({time.time() - t0:.0f} s)")
    lines += summ
    print("\n" + "\n".join(summ))
    (root / "dfm").mkdir(parents=True, exist_ok=True)
    (root / "dfm" / "report.txt").write_text("\n".join(lines) + "\n")
    print(f"wrote {root / 'dfm' / 'report.txt'}")


if __name__ == "__main__":
    main()
