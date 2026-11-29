"""Build the one-file Bambu Studio project and the per-part STLs from exports/v4/3MF (plain Python, no cadgen).
    python3 cad/make_project_v4.py [path/to/flattened_settings.json]
A real project needs Metadata/project_settings.config: without it Bambu Studio treats the file as plain geometry
and ignores the plates. The file must not claim a newer version than the app opening it (a newer file loses its config,
"invalid config, load geometry data only"), so this and the final CLI pass use 02.08.02.61, the version installed here. The settings are the A1 + PLA system profiles, flattened once into cad/bambu_a1_pla_settings.json.
"""
import json
import math
import re
import struct
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent / "exports" / "v4"
SETTINGS = Path(__file__).resolve().parent / "bambu_a1_pla_settings.json"
BED, STRIDE = 256.0, 256.0 * 1.2

# project -> [(file, plate name, filament slot)]: slot always 1, one spool per plate on an A1 without AMS (the plate name says which)
PROJECTS = {
    "lumi_v4_interior": [
        ("interior_1_grey", "1 GREY bench stand, deck, display plate, camera holder + strap, adapter, bearing tower, 2 port cartridges", 1),
        ("interior_2_white_floor", "2 WHITE floor (LED window)", 1),
    ],
    "lumi_v4_outer": [
        ("outer_1_grey_body", "1 GREY body shell", 1),
        ("outer_2_grey_head", "2 GREY head front + cap", 1),
        ("outer_3_white", "3 WHITE ears, arms, feet, tail", 1),
        ("outer_4_pink", "4 PINK ear inlays, cheeks, collar, bow", 1),
        ("outer_5_black_buttons", "5 BLACK chest buttons", 1),
    ],
}
COLOURS = ["#63666B"]
# Per-object settings (they only apply when the file is opened with File > Open Project; STLs dragged in get none):
# supports where a part has a hidden overhang that cannot be designed out (2026-11-12 print review, cad/printcheck_v4.py):
#   head_cap: its snap ring stands on the bed and the seam rim hangs 4 mm above it; ears: the pegs lie flat;
#   arms, tail, bow, collar: the dish of the glue side above the flat land (hidden when glued);
#   camera_cradle: the far end of the -y end wall starts 2 mm above the flange (the body wall curves away there)
SUPPORT = {"head_cap", "collar", "bow", "arm_L", "arm_R", "tail", "ear_1", "ear_2", "camera_cradle"}
# brim on both sides of the rim: tall parts that start on the 1.2 mm ring below the floor's counterbore
BRIM = {"body_shell": "outer_and_inner", "bench_stand": "outer_and_inner"}
OVERRIDES = {"wall_generator": "arachne",          # thin walls as variable-width lines instead of gaps (classic drops them)
             "support_on_build_plate_only": 1}     # tree supports grow from the bed, never from a visible surface

OBJ_RE = re.compile(r'<object id="(\d+)"[^>]*?name="([^"]*)"[^>]*>(<mesh>.*?</mesh>)</object>', re.S)
ITEM_RE = re.compile(r'<item objectid="(\d+)" transform="([^"]+)"')
VERT_RE = re.compile(r'<vertex x="([^"]+)" y="([^"]+)" z="([^"]+)"')
TRI_RE = re.compile(r'<triangle v1="(\d+)" v2="(\d+)" v3="(\d+)"')


def origin(i, n):
    value = math.sqrt(n)
    r = round(value)
    cols = r + 1 if value > r else r
    return (i % cols) * STRIDE, -(i // cols) * STRIDE


def apply(t, x, y, z):
    return (t[0] * x + t[3] * y + t[6] * z + t[9], t[1] * x + t[4] * y + t[7] * z + t[10], t[2] * x + t[5] * y + t[8] * z + t[11])


def write_stl(path, verts, tris):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"lumi v4".ljust(80, b" "))
        f.write(struct.pack("<I", len(tris)))
        for a, b, c in tris:
            p, q, r = verts[a], verts[b], verts[c]
            u = (q[0] - p[0], q[1] - p[1], q[2] - p[2])
            v = (r[0] - p[0], r[1] - p[1], r[2] - p[2])
            nx, ny, nz = u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]
            L = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
            f.write(struct.pack("<12fH", nx / L, ny / L, nz / L, *p, *q, *r, 0))


def weld(verts, tris, tol=1e-3):
    """the exporter meshes every CAD face on its own: merge coincident vertices, drop collapsed triangles, count open edges"""
    ids, out_v, remap = {}, [], []
    for v in verts:
        key = (round(v[0] / tol), round(v[1] / tol), round(v[2] / tol))
        if key not in ids:
            ids[key] = len(out_v)
            out_v.append(v)
        remap.append(ids[key])
    out_t, seen = [], set()
    for a, b, c in tris:
        t = (remap[a], remap[b], remap[c])
        if len(set(t)) < 3:
            continue
        k = tuple(sorted(t))
        if k in seen:
            continue
        seen.add(k)
        out_t.append(t)
    out_t = fix_t_junctions(out_v, out_t, tol)
    edges = {}
    for a, b, c in out_t:
        for u, w in ((a, b), (b, c), (c, a)):
            k = (min(u, w), max(u, w))
            edges[k] = edges.get(k, 0) + 1
    return out_v, out_t, sum(1 for x in edges.values() if x != 2)


def fix_t_junctions(verts, tris, tol):
    """two CAD faces meshed apart can meet with a vertex of one lying inside an edge of the other (zero-width crack):
    split each open edge's triangle at the open-edge vertices that lie on it, keeping the winding"""
    for _ in range(5):
        count = {}
        for t in tris:
            for u, w in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
                k = (min(u, w), max(u, w))
                count[k] = count.get(k, 0) + 1
        open_e = [k for k, n in count.items() if n == 1]
        if not open_e:
            return tris
        pts = {i for k in open_e for i in k}
        split = {}
        for a, b in open_e:
            pa, pb = verts[a], verts[b]
            d = [pb[i] - pa[i] for i in range(3)]
            L2 = sum(x * x for x in d)
            on = []
            for v in pts:
                if v in (a, b):
                    continue
                pv = verts[v]
                s = sum((pv[i] - pa[i]) * d[i] for i in range(3)) / L2
                if 0.0 < s < 1.0 and sum((pa[i] + s * d[i] - pv[i]) ** 2 for i in range(3)) < tol * tol:
                    on.append((s, v))
            if on:
                split[(a, b)] = [v for _, v in sorted(on)]
        if not split:
            return tris
        out = []
        for t in tris:
            done = False
            for j in range(3):
                u, w, c = t[j], t[(j + 1) % 3], t[(j + 2) % 3]
                k = (min(u, w), max(u, w))
                if k in split:
                    mids = split[k] if u < w else split[k][::-1]
                    chain = [u] + mids + [w]
                    out += [(chain[i], chain[i + 1], c) for i in range(len(chain) - 1)]
                    done = True
                    break
            if not done:
                out.append(t)
        tris = out
    return tris


def main():
    for name, plates in PROJECTS.items():
        build(name, plates)


def build(project, PLATES):
    n = len(PLATES)
    objects, items, plates = [], [], []
    nid, seen = 1, {}
    for pi, (fname, pname, slot) in enumerate(PLATES):
        ox, oy = origin(pi, n)
        model = zipfile.ZipFile(ROOT / "3MF" / f"{fname}.3mf").read("3D/3dmodel.model").decode()
        meshes = {int(i): (nm, m) for i, nm, m in OBJ_RE.findall(model)}
        members = []
        for k, (oid, tr) in enumerate(ITEM_RE.findall(model)):
            name, mesh = meshes[int(oid)]
            t = [float(x) for x in tr.split()]
            local = [(float(a), float(b), float(c)) for a, b, c in VERT_RE.findall(mesh)]
            lv, lt, bad = weld(local, [(int(a), int(b), int(c)) for a, b, c in TRI_RE.findall(mesh)])
            print(f"    {name:20s} triangles {len(lt):6d}  edges not shared by exactly 2 triangles: {bad}")
            mesh = "<mesh><vertices>" + "".join(f'<vertex x="{a:.6f}" y="{b:.6f}" z="{c:.6f}"/>' for a, b, c in lv) + "</vertices><triangles>" \
                + "".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in lt) + "</triangles></mesh>"
            verts = [apply(t, *q) for q in lv]
            xs, ys, zs = zip(*verts)
            if not (min(xs) >= 0 and max(xs) <= BED and min(ys) >= 0 and max(ys) <= BED and min(zs) > -0.01 and max(zs) <= BED):
                raise SystemExit(f"{fname}/{name} is outside the bed: {min(xs):.1f}..{max(xs):.1f} {min(ys):.1f}..{max(ys):.1f} {min(zs):.1f}..{max(zs):.1f}")
            base = re.sub(r"_\d+$", "", name) if name.startswith(("ear_", "cheek_", "button_")) and not name.startswith("button_lens") else name
            if name in seen:
                seen[name] += 1
                label = f"{name}_{seen[name]}"
            else:
                seen[name] = 1
                label = name
            write_stl(ROOT / "STL" / f"{base}.stl", verts, lt)
            t[9] += ox
            t[10] += oy
            objects.append((nid, label, mesh, slot, name))
            items.append((nid, t))
            members.append(nid)
            nid += 1
        plates.append((pi + 1, pname, members))

    model_xml = ['<?xml version="1.0" encoding="UTF-8"?>',
                 '<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" xmlns:BambuStudio="http://schemas.bambulab.com/package/2021">',
                 '<metadata name="Application">BambuStudio-02.08.02.61</metadata>',
                 '<metadata name="BambuStudio:3mfVersion">1</metadata>',
                 f'<metadata name="Title">{project}</metadata>', '<resources>']
    for oid, label, mesh, _s, _n in objects:
        model_xml.append(f'<object id="{oid}" name="{escape(label)}" type="model">{mesh}</object>')
    model_xml.append("</resources><build>")
    for oid, t in items:
        model_xml.append(f'<item objectid="{oid}" transform="{" ".join(format(x, ".9g") for x in t)}" printable="1"/>')
    model_xml.append("</build></model>")

    cfg = ['<?xml version="1.0" encoding="UTF-8"?>', "<config>"]
    for oid, label, _m, slot, name in objects:
        cfg += [f'  <object id="{oid}">', f'    <metadata key="name" value="{escape(label)}"/>', f'    <metadata key="extruder" value="{slot}"/>']
        if name in SUPPORT:
            cfg.append('    <metadata key="enable_support" value="1"/>')
        if name in BRIM:
            cfg.append(f'    <metadata key="brim_type" value="{BRIM[name]}"/>')
        cfg += [f'    <part id="{oid}" subtype="normal_part">', f'      <metadata key="name" value="{escape(label)}"/>',
                f'      <metadata key="extruder" value="{slot}"/>', '    </part>', "  </object>"]
    for pid, pname, members in plates:
        cfg += ["  <plate>", f'    <metadata key="plater_id" value="{pid}"/>', f'    <metadata key="plater_name" value="{escape(pname)}"/>', '    <metadata key="locked" value="false"/>']
        for oid in members:
            cfg += ["    <model_instance>", f'      <metadata key="object_id" value="{oid}"/>', '      <metadata key="instance_id" value="0"/>', f'      <metadata key="identify_id" value="{1000 + oid}"/>', "    </model_instance>"]
        cfg.append("  </plate>")
    cfg.append("</config>")

    settings = json.loads(SETTINGS.read_text())
    settings["filament_colour"] = COLOURS
    settings.update({k: str(v) for k, v in OVERRIDES.items()})
    types = ('<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
             '<Default Extension="config" ContentType="text/xml"/></Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
    out = ROOT / f"{project}.3mf"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", types)
        z.writestr("_rels/.rels", rels)
        z.writestr("3D/3dmodel.model", "\n".join(model_xml))
        z.writestr("Metadata/model_settings.config", "\n".join(cfg))
        z.writestr("Metadata/project_settings.config", json.dumps(settings, indent=1))
    print(f"wrote {out}: {len(objects)} objects on {n} plates")
    for pid, pname, members in plates:
        print(f"  plate {pid}: {pname}: {len(members)} objects")


if __name__ == "__main__":
    main()
