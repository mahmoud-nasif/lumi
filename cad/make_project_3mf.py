"""Merge the per-plate 3MF files of exports/v3/3MF into ONE multi-plate Bambu Studio project.
    python3 cad/make_project_3mf.py        (plain Python, no cadgen; reads only our own exports)
Writes exports/v3/lumi_v3_all_plates.3mf: every part is an object, grouped in plates named in print order.
Bambu Studio plate layout convention used: A1 bed 256 x 256 mm, plates in a grid with a gap of 1/5 of the bed,
columns = round(sqrt(n)) (+1 if sqrt(n) was rounded down), origin of plate i = (col * 307.2, -row * 307.2).
NOT tested in Bambu Studio itself (not available here): if the plates come out scrambled, use the per-plate 3MF files.
"""
import math
import re
import sys
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent / "exports" / "v3"
BED = 256.0
STRIDE = BED * 1.2

# (file, plate name) in the recommended print order (see docs/CAD_V3.md section 8)
PLATES = [
    ("plate_3_grey_base_sg90", "1 GREY fit: SG90 base cup + base plate + adapter"),
    ("plate_4_white", "2 WHITE: ears, teeth, cheek and crown fluff"),
    ("plate_5_pink", "3 PINK: ear inlays"),
    ("plate_0_grey_test_face", "4 GREY fit: face coupon (camera window, glass pocket)"),
    ("plate_2_grey_lid_carrier", "5 GREY: rear lid + carrier board + speaker clamp"),
    ("plate_1_grey_front", "6 GREY: front shell (long print)"),
    ("plate_3_grey_base_gh37d", "7 GREY: GH-S37D base cup + base plate + adapter"),
]

OBJ_RE = re.compile(r'<object id="(\d+)"[^>]*?name="([^"]*)"[^>]*>(<mesh>.*?</mesh>)</object>', re.S)
ITEM_RE = re.compile(r'<item objectid="(\d+)" transform="([^"]+)"')
VERT_RE = re.compile(r'<vertex x="([^"]+)" y="([^"]+)" z="([^"]+)"')


def plate_origin(i, n):
    value = math.sqrt(n)
    r = round(value)
    cols = r + 1 if value > r else r
    return (i % cols) * STRIDE, -(i // cols) * STRIDE


def transformed_bbox(mesh_xml, t):
    xs, ys, zs = [], [], []
    for x, y, z in VERT_RE.findall(mesh_xml):
        x, y, z = float(x), float(y), float(z)
        xs.append(t[0] * x + t[3] * y + t[6] * z + t[9])
        ys.append(t[1] * x + t[4] * y + t[7] * z + t[10])
        zs.append(t[2] * x + t[5] * y + t[8] * z + t[11])
    return min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)


def main():
    n = len(PLATES)
    objects, items, plates = [], [], []
    next_id = 1
    problems = []
    for pi, (fname, pname) in enumerate(PLATES):
        ox, oy = plate_origin(pi, n)
        model = zipfile.ZipFile(ROOT / "3MF" / f"{fname}.3mf").read("3D/3dmodel.model").decode()
        meshes = {int(i): (name, mesh) for i, name, mesh in OBJ_RE.findall(model)}
        members = []
        for k, (oid, tr) in enumerate(ITEM_RE.findall(model)):
            name, mesh = meshes[int(oid)]
            t = [float(v) for v in tr.split()]
            bb = transformed_bbox(mesh, t)
            if not (0 <= bb[0] and bb[1] <= BED and 0 <= bb[2] and bb[3] <= BED and bb[4] > -1e-3 and bb[5] <= BED):
                problems.append((fname, name, [round(v, 1) for v in bb]))
            t[9] += ox
            t[10] += oy
            oid_new = next_id
            next_id += 1
            label = name if sum(1 for _, (nm, _m) in meshes.items() if nm == name) == 1 and k == 0 else f"{name}_{k + 1}"
            objects.append((oid_new, label, mesh))
            items.append((oid_new, t))
            members.append(oid_new)
        plates.append((pi + 1, pname, members))
    if problems:
        print("WARNING: parts outside the 256 mm plate:", problems)
        sys.exit(1)

    ns = 'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"'
    model_xml = ['<?xml version="1.0" encoding="UTF-8"?>',
                 f'<model unit="millimeter" xml:lang="en-US" {ns}>',
                 '<metadata name="Application">BambuStudio-01.09.00.00</metadata>',
                 '<metadata name="BambuStudio:3mfVersion">1</metadata>',
                 '<metadata name="Title">Lumi head v3, all print plates</metadata>',
                 '<resources>']
    for oid, label, mesh in objects:
        model_xml.append(f'<object id="{oid}" name="{escape(label)}" type="model">{mesh}</object>')
    model_xml.append("</resources><build>")
    for oid, t in items:
        model_xml.append(f'<item objectid="{oid}" transform="{" ".join(format(v, ".9g") for v in t)}" printable="1"/>')
    model_xml.append("</build></model>")

    cfg = ['<?xml version="1.0" encoding="UTF-8"?>', "<config>"]
    for oid, label, _m in objects:
        cfg.append(f'  <object id="{oid}">')
        cfg.append(f'    <metadata key="name" value="{escape(label)}"/>')
        cfg.append('    <metadata key="extruder" value="1"/>')
        cfg.append("  </object>")
    for pid, pname, members in plates:
        cfg.append("  <plate>")
        cfg.append(f'    <metadata key="plater_id" value="{pid}"/>')
        cfg.append(f'    <metadata key="plater_name" value="{escape(pname)}"/>')
        cfg.append('    <metadata key="locked" value="false"/>')
        for oid in members:
            cfg.append("    <model_instance>")
            cfg.append(f'      <metadata key="object_id" value="{oid}"/>')
            cfg.append('      <metadata key="instance_id" value="0"/>')
            cfg.append(f'      <metadata key="identify_id" value="{1000 + oid}"/>')
            cfg.append("    </model_instance>")
        cfg.append("  </plate>")
    cfg.append("</config>")

    content_types = ('<?xml version="1.0" encoding="UTF-8"?>'
                     '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                     '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                     '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
                     '<Default Extension="config" ContentType="text/xml"/></Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>'
            '</Relationships>')
    out = ROOT / "lumi_v3_all_plates.3mf"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types)
        z.writestr("_rels/.rels", rels)
        z.writestr("3D/3dmodel.model", "\n".join(model_xml))
        z.writestr("Metadata/model_settings.config", "\n".join(cfg))
    print(f"wrote {out} ({out.stat().st_size / 1e6:.2f} MB): {len(objects)} objects on {n} plates")
    for pid, pname, members in plates:
        print(f"  plate {pid}: {pname}: {len(members)} objects")


if __name__ == "__main__":
    main()
