"""Exportes para el taller: STL y 3MF que vuelven a leerse, contornos DXF/SVG de caras y desplegados de chapa.

Las cuentas se hacen a mano sobre piezas asimétricas: así se nota un espejo, una escala o un giro cambiado.
"""

from __future__ import annotations

import math
import struct
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

import ezdxf
import lib3mf
import numpy as np
import pytest
import trimesh
from build123d import Axis, Box, Cylinder, Ellipse, Plane, Pos, Sphere, extrude, fillet

from agent3d.core.models import Part, Pose
from agent3d.core.runtime import REPO
from agent3d.plugins.assembly.bounds import world_bounds
from agent3d.plugins.forge import engine

NS = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}


def add_part(rt, shape, name="Pieza", pid="p", pose=None, geometry=None):
    geo = geometry or rt.project.geometry.add(shape, name)

    def put(doc):
        doc.geometries[geo.id] = geo
        doc.parts[pid] = Part(id=pid, name=name, geometry=geo.id, pose=pose or Pose(), home=pose or Pose())

    rt.edit("Añadir pieza", put)
    return geo, pid


def import_back(rt, path: Path, **params):
    res = rt.bus.execute("import.mesh", {"paths": [str(path)], "mode": "replace", "discard": True, **params})
    assert res.ok, res.error
    job = rt.jobs.wait(res.job.id, 180)
    assert job.status == "done", job.error
    return job.result


def stl_volume(path: Path) -> tuple[float, int]:
    raw = path.read_bytes()
    count = struct.unpack_from("<I", raw, 80)[0]
    data = np.frombuffer(raw, np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]), count, 84)
    tri = data["v"].astype(float)
    a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
    return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0), count


def total_length(prims):
    total = 0.0
    for prim in prims:
        if prim["kind"] == "line":
            total += math.dist(prim["from"], prim["to"])
        elif prim["kind"] == "circle":
            total += 2 * math.pi * prim["radius"]
        elif prim["kind"] == "arc":
            cx, cy = prim["center"]
            a0 = math.atan2(prim["from"][1] - cy, prim["from"][0] - cx)
            am = math.atan2(prim["through"][1] - cy, prim["through"][0] - cx)
            a1 = math.atan2(prim["to"][1] - cy, prim["to"][0] - cx)
            ccw = 0 < (am - a0) % (2 * math.pi) < (a1 - a0) % (2 * math.pi)
            sweep = (a1 - a0) % (2 * math.pi) if ccw else (a0 - a1) % (2 * math.pi)
            total += prim["radius"] * sweep
    return total


def dxf_length(doc, layer: str | None = None) -> float:
    total = 0.0
    for entity in doc.modelspace():
        if layer is not None and entity.dxf.layer != layer:
            continue
        kind = entity.dxftype()
        if kind == "LINE":
            total += math.dist((entity.dxf.start.x, entity.dxf.start.y), (entity.dxf.end.x, entity.dxf.end.y))
        elif kind == "CIRCLE":
            total += 2 * math.pi * float(entity.dxf.radius)
        elif kind == "ARC":
            sweep = (float(entity.dxf.end_angle) - float(entity.dxf.start_angle)) % 360.0
            if sweep == 0:
                sweep = 360.0
            total += float(entity.dxf.radius) * math.radians(sweep)
    return total


def dxf_loops(doc, layer: str):
    return [(e.dxftype(), e.dxf.layer) for e in doc.modelspace() if e.dxf.layer == layer]


# --- Modelos STL y 3MF ------------------------------------------------------------------------------


def test_prensa_roundtrips_in_stl_and_3mf_with_same_size_and_volume(prensa, run):
    doc = prensa.project.document
    exact = sum(doc.geometries[p.geometry].volume for p in doc.parts.values())
    low, high = world_bounds(prensa.project.geometry, doc.parts.values(), home=True)
    want_size = [b - a for a, b in zip(low, high, strict=True)]

    out3 = run("export.model", format="3mf")
    assert out3["format"] == "3mf" and out3["unit"] == "mm" and out3["parts"] == 14
    assert out3["closed"] and not out3["skipped"] and not out3["warnings"]
    assert out3["tolerance_mm"] == 0.05 and out3["geometries"] == 9
    assert Path(out3["file"]).stat().st_size == out3["bytes"] and out3["url"].startswith("/api/files/")
    assert out3["size_mm"] == pytest.approx(want_size, abs=0.02)
    assert out3["volume_mm3"] == pytest.approx(exact, rel=1e-3)
    assert abs(out3["volume_error_mm3"]) < 1e-3 * exact

    with zipfile.ZipFile(out3["file"]) as z:
        assert "3D/3dmodel.model" in z.namelist()
        root = ET.fromstring(z.read("3D/3dmodel.model"))
    assert root.attrib["unit"] == "millimeter"
    objects = root.findall(".//m:object", NS)
    mesh_objects = [o for o in objects if o.find("m:mesh", NS) is not None]
    wrapper_objects = [o for o in objects if o.find("m:components", NS) is not None]
    assert len(mesh_objects) == 9, "una malla por forma distinta, compartida por las copias"
    assert len(wrapper_objects) == 5 and len(objects) == 14 and len(root.findall(".//m:item", NS)) == 14
    assert all(o.attrib.get("name") and o.attrib.get("pid") and o.attrib.get("pindex") for o in mesh_objects)
    assert all(o.attrib.get("name") and "pid" not in o.attrib for o in wrapper_objects)
    assert {o.attrib["name"] for o in objects} >= {"Base", "Tornillo M6×44 (1)", "Tornillo M6×44 (4)", "Pomo izquierdo"}
    assert len(root.findall(".//m:base", NS)) == 5  # cinco colores de material
    checker = lib3mf.get_wrapper().CreateModel()
    reader = checker.QueryReader("3mf")
    reader.SetStrictModeActive(True)
    reader.ReadFromFile(out3["file"])
    assert reader.GetWarningCount() == 0, "el 3MF cumple el formato estricto"

    out1 = run("export.model", format="stl", merge=True)
    assert out1["format"] == "stl" and out1["unit"] == "mm" and out1["closed"]
    raw = Path(out1["file"]).read_bytes()
    assert b"UNITS=mm" in raw[:80], "el STL dice que va en mm"
    assert out1["size_mm"] == pytest.approx(want_size, abs=0.02)
    assert out1["volume_mm3"] == pytest.approx(exact, rel=1e-3)

    back3 = import_back(prensa, out3["file"])
    d3 = prensa.project.document
    vol3 = sum(d3.geometries[p.geometry].volume for p in d3.parts.values())
    low3, high3 = world_bounds(prensa.project.geometry, d3.parts.values())
    assert back3["parts"] == 14 and back3["closed"] and len(d3.geometries) == 9
    assert vol3 == pytest.approx(exact, rel=1e-3)
    assert [b - a for a, b in zip(low3, high3, strict=True)] == pytest.approx(want_size, abs=0.02)

    back1 = import_back(prensa, out1["file"], unit="mm")
    d1 = prensa.project.document
    vol1 = sum(d1.geometries[p.geometry].volume for p in d1.parts.values())
    low1, high1 = world_bounds(prensa.project.geometry, d1.parts.values())
    assert back1["parts"] == 1 and back1["closed"]
    assert vol1 == pytest.approx(exact, rel=1e-3)
    assert [b - a for a, b in zip(low1, high1, strict=True)] == pytest.approx(want_size, abs=0.02)
    assert back1["bounds"]["min"] == pytest.approx(low, abs=0.02) and back1["bounds"]["max"] == pytest.approx(high, abs=0.02)


def test_stl_one_file_per_piece_weird_names_and_no_overwrite(rt, run):
    shape = Box(60, 40, 20) - Pos(12, 7, 0) * Cylinder(4, 20)
    geo, _ = add_part(rt, shape, name='Pieza <rara> & "otra" / 100% #1', pid="a")
    add_part(rt, Box(20, 30, 40), name='Pieza <rara> & "otra" / 100% #1', pid="b")
    exact = geo.volume + 20 * 30 * 40
    first = run("export.model", format="stl", merge=False)
    assert len(first["files"]) == 2 and first["parts"] == 2 and not first["skipped"]
    paths = {f["file"] for f in first["files"]}
    assert len(paths) == 2 and all(Path(f["file"]).parent == rt.home / "exportes" for f in first["files"])
    for row in first["files"]:
        name = Path(row["file"]).name
        assert not any(ch in name for ch in '<>"/%#') and row["bytes"] == Path(row["file"]).stat().st_size
        assert row["url"] == f"/api/files/{name}"
    total = sum(stl_volume(Path(f["file"]))[0] for f in first["files"])
    assert total == pytest.approx(exact, rel=1e-3)
    second = run("export.model", format="stl", merge=False)
    assert not ({f["file"] for f in second["files"]} & paths), "no se pisa ningún archivo"
    assert all(Path(f["file"]).is_file() for f in first["files"] + second["files"])

    # Un 3MF con los mismos nombres raros: XML válido y nombres completos.
    out3 = run("export.model", format="3mf")
    names = {o.attrib.get("name") for o in ET.fromstring(_model_xml(out3["file"])).findall(".//m:object", NS)}
    assert 'Pieza <rara> & "otra" / 100% #1' in names


def _model_xml(path: str) -> bytes:
    with zipfile.ZipFile(path) as z:
        return z.read("3D/3dmodel.model")


def test_model_skips_broken_part_with_reason(rt, run):
    geo_ok, _ = add_part(rt, Box(10, 10, 10), name="Buena", pid="ok")
    geo_bad, _ = add_part(rt, Box(20, 20, 20), name="Sin geometría", pid="mal")
    rt.project.document.geometries.pop(geo_bad.id)
    out = run("export.model", format="stl", merge=True)
    assert out["parts"] == 1 and out["skipped"] == [{"part": "mal", "name": "Sin geometría", "reason": "Su geometría ya no está en el proyecto."}]
    assert stl_volume(Path(out["file"]))[1] == len(rt.project.geometry.mesh(geo_ok.id).triangles)


def test_model_works_on_mesh_source_and_warns_if_open(rt, run):
    folder = rt.home / "subidas"
    folder.mkdir(exist_ok=True)
    solid = trimesh.creation.box((20, 30, 40))
    path = folder / "cerrada.stl"
    solid.export(path)
    job = run("import.mesh", paths=[str(path)], unit="mm", mode="replace")
    assert rt.jobs.wait(job.id, 60).status == "done"
    for fmt in ("stl", "3mf"):
        out = run("export.model", format=fmt, in_place=False)
        assert out["closed"] and not out["warnings"] and out["volume_mm3"] == pytest.approx(24000, rel=2e-3)
        assert out["size_mm"] == pytest.approx([20, 30, 40], abs=0.05)
        back = import_back(rt, out["file"], **({"unit": "mm"} if fmt == "stl" else {}))
        assert back["parts"] == 1 and back["closed"]
        assert back["bounds"]["max"] == pytest.approx([10, 15, 20], abs=0.05)
        job = run("import.mesh", paths=[str(path)], unit="mm", mode="replace", discard=True)
        assert rt.jobs.wait(job.id, 60).status == "done"

    open_path = folder / "abierta.stl"
    tri = solid.triangles[:6]
    rec = np.zeros(len(tri), dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
    rec["v"] = tri.astype("<f4")
    open_path.write_bytes(b"open".ljust(80, b" ") + struct.pack("<I", len(tri)) + rec.tobytes())
    job = run("import.mesh", paths=[str(open_path)], unit="mm", mode="replace", discard=True)
    assert rt.jobs.wait(job.id, 60).status == "done"
    for fmt in ("stl", "3mf"):
        res = run("export.model", format=fmt, in_place=False)
        assert res["closed"] is False and any("malla abierta" in w for w in res["warnings"])
        assert Path(res["file"]).is_file() and res["triangles"] == 6


def test_rotated_asymmetric_part_keeps_orientation_and_position(rt, run):
    shape = Box(60, 40, 20) - Pos(12, 7, 0) * Cylinder(4, 20)
    angle = math.radians(90)
    pose = Pose(position=(100, 20, 30), quat=(0, 0, math.sin(angle / 2), math.cos(angle / 2)))
    for fmt in ("3mf", "stl"):
        run("project.new", name="girada", discard=True)
        add_part(rt, shape, name="Placa girada", pid="p", pose=pose)
        placed = run("export.model", format=fmt, parts=["p"], in_place=True)
        assert placed["size_mm"] == pytest.approx([40, 60, 20], abs=0.02)
        assert placed["bounds"]["min"] == pytest.approx([80, -10, 20], abs=0.02)
        assert placed["bounds"]["max"] == pytest.approx([120, 50, 40], abs=0.02)
        local = run("export.model", format=fmt, parts=["p"], in_place=False)
        assert local["size_mm"] == pytest.approx([60, 40, 20], abs=0.02)
        assert local["bounds"]["min"] == pytest.approx([-30, -20, -10], abs=0.02)

        back = import_back(rt, placed["file"], **({"unit": "mm"} if fmt == "stl" else {}))
        doc = rt.project.document
        (part,) = doc.parts.values()
        assert back["bounds"]["min"] == pytest.approx([80, -10, 20], abs=0.02)
        hole = next(f for f in doc.geometries[part.geometry].faces if f.kind == "cylinder")
        if fmt == "3mf":
            assert part.pose.position == pytest.approx((100, 20, 30), abs=1e-3)
            assert abs(part.pose.quat[2]) == pytest.approx(math.sqrt(0.5), abs=1e-4)
            assert hole.axis_origin[:2] == pytest.approx((12, 7), abs=0.05), "el agujero no se ha espejado"
        else:
            assert hole.axis_origin[:2] == pytest.approx((93, 32), abs=0.05), "giro de 90° y traslación a mano"


def test_model_refusals(rt, run):
    res = rt.bus.execute("export.model", {})
    assert not res.ok and res.error["code"] == "nothing_to_export"
    add_part(rt, Box(10, 10, 10), name="Cubo", pid="p")
    bad = rt.bus.execute("export.model", {"parts": ["no_existe"]})
    assert bad.error["code"] == "part_not_found"
    conflict = rt.bus.execute("export.model", {"format": "3mf", "merge": True})
    assert conflict.error["code"] == "params_conflict"
    zero = rt.bus.execute("export.model", {"tolerance_mm": 0})
    assert zero.error["code"] == "params_invalid"


# --- Contornos DXF y SVG ----------------------------------------------------------------------------


def test_outline_face_is_exact_1to1_and_not_mirrored(rt, run):
    shape = Box(60, 40, 20) - Pos(12, 7, 0) * Cylinder(4, 20)
    geo, _ = add_part(rt, shape, name="Placa rara", pid="p")
    meta = rt.project.document.geometries[geo.id]
    top = next(f for f in meta.faces if f.kind == "plane" and f.normal and f.normal[2] > 0.99)

    out = run("export.outline", part="p", face=top.id, format="dxf")
    assert out["face"] == top.id and out["face_auto"] is False and out["holes"] == 1
    assert out["segments"] == {"lines": 4, "arcs": 0, "circles": 1, "approximated": 0}
    assert out["draft"] is False and not out["warnings"] and not out["skipped"]
    assert out["layers"] == ["corte", "plegado", "grabado"] and out["unit"] == "mm" and out["scale"] == "1:1"
    assert out["area_mm2"] == pytest.approx(60 * 40 - math.pi * 4**2, rel=1e-6)
    assert out["size_mm"] == pytest.approx([60, 40], abs=1e-6)
    assert Path(out["file"]).stat().st_size == out["bytes"] and out["url"] == f"/api/files/{Path(out['file']).name}"

    doc = ezdxf.readfile(out["file"])
    assert doc.units == 4 and doc.header["$INSUNITS"] == 4
    assert {"corte", "plegado", "grabado"} <= {layer.dxf.name for layer in doc.layers}
    assert dxf_loops(doc, "corte") == [("LINE", "corte")] * 4 + [("CIRCLE", "corte")]
    circle = next(e for e in doc.modelspace() if e.dxftype() == "CIRCLE")
    assert (circle.dxf.center.x, circle.dxf.center.y) == pytest.approx((12, 7), abs=1e-6)
    assert circle.dxf.radius == pytest.approx(4, abs=1e-6)
    assert dxf_length(doc, "corte") == pytest.approx(2 * (60 + 40) + 2 * math.pi * 4, rel=1e-6)

    svg = run("export.outline", part="p", face=top.id, format="svg")
    text = Path(svg["file"]).read_text(encoding="utf-8")
    root = ET.fromstring(text)
    assert root.attrib["width"] == "60mm" and root.attrib["height"] == "40mm"
    assert root.attrib["viewBox"] == "-30 -20 60 40"
    groups = {g.attrib.get("id") for g in root if g.tag.endswith("g")}
    assert {"corte", "plegado", "grabado"} <= groups
    circle_svg = next(e for e in root.iter() if e.tag.endswith("circle"))
    assert float(circle_svg.attrib["cx"]) == pytest.approx(12, abs=1e-6)
    assert float(circle_svg.attrib["cy"]) == pytest.approx(-7, abs=1e-6)
    assert float(circle_svg.attrib["r"]) == pytest.approx(4, abs=1e-6)

    auto = run("export.outline", part="p")
    assert auto["face_auto"] is True
    planes = [f for f in meta.faces if f.kind == "plane"]
    biggest = max(f.area for f in planes)
    assert auto["face"] in {f.id for f in planes if abs(f.area - biggest) < 1e-6}


def test_outline_arcs_are_exact_and_other_curves_say_how_much_they_deviate(rt, run):
    rounded = fillet(Box(60, 40, 20).edges().filter_by(Axis.Z), 5)
    geo, _ = add_part(rt, rounded, name="Redonda", pid="r")
    top = next(f for f in rt.project.document.geometries[geo.id].faces if f.kind == "plane" and f.normal and f.normal[2] > 0.99)
    out = run("export.outline", part="r", face=top.id, format="dxf")
    assert out["segments"] == {"lines": 4, "arcs": 4, "circles": 0, "approximated": 0}
    assert out["draft"] is False and "approximated" not in out
    doc = ezdxf.readfile(out["file"])
    assert dxf_loops(doc, "corte").count(("ARC", "corte")) == 4
    want = 2 * (60 - 10) + 2 * (40 - 10) + 2 * math.pi * 5
    assert dxf_length(doc, "corte") == pytest.approx(want, rel=1e-6)
    svg_round = run("export.outline", part="r", face=top.id, format="svg")
    svg_text = Path(svg_round["file"]).read_text(encoding="utf-8")
    assert svg_round["size_mm"] == pytest.approx([60, 40], abs=1e-6) and svg_text.count(" A ") == 4

    ellipse = extrude(Plane.XY * Ellipse(20, 10), 5)
    geo2, _ = add_part(rt, ellipse, name="Elipse", pid="e")
    face = max((f for f in rt.project.document.geometries[geo2.id].faces if f.kind == "plane"), key=lambda f: f.area)
    fine = run("export.outline", part="e", face=face.id, format="dxf", curve_tolerance_mm=0.02)
    assert fine["segments"]["approximated"] == 1 and fine["draft"] is True
    assert fine["approximated"]["curves"] == 1 and fine["approximated"]["tolerance_mm"] == 0.02
    assert 0 < fine["approximated"]["max_deviation_mm"] <= 0.02
    assert any("aproxim" in w for w in fine["warnings"])
    assert fine["size_mm"] == pytest.approx([40, 20], abs=0.05)
    doc2 = ezdxf.readfile(fine["file"])
    assert dxf_loops(doc2, "corte") == [("LWPOLYLINE", "corte")]
    coarse = run("export.outline", part="e", face=face.id, format="svg", curve_tolerance_mm=0.1)
    pts_fine = len(next(e for e in doc2.modelspace() if e.dxftype() == "LWPOLYLINE").get_points("xy"))
    assert coarse["segments"]["approximated"] == 1
    svg_text = Path(coarse["file"]).read_text(encoding="utf-8")
    assert 'data-approximated="true"' in svg_text
    assert pts_fine > svg_text.count(" L ")


def test_outline_forged_sheet_dxf_matches_its_unfold(rt, run):
    source = (REPO / "examples" / "forgedown" / "caja_chapa.forge").read_text(encoding="utf-8")
    flat = engine.make(source).flat["plano"]
    created = run("forge.create", source=source)
    pid = created["part"]
    out = run("export.outline", part=pid, format="dxf")
    assert out["unfold"] is True and out["draft"] is True
    assert out["k"] == flat["k"] and out["thickness_mm"] == flat["thickness_mm"]
    assert out["holes"] == len(flat["holes"]) == 2 and len(out["bends"]) == len(flat["bends"]) == 4
    assert out["size_mm"] == pytest.approx(flat["size_mm"], abs=1e-5)
    assert out["area_mm2"] == pytest.approx(flat["area_mm2"], rel=1e-9)
    assert "borrador" in out["note"].lower() and any("borrador" in w.lower() for w in out["warnings"])
    assert out["bounds"][1] == pytest.approx(flat["bounds"][1], abs=1e-5)

    doc = ezdxf.readfile(out["file"])
    assert doc.units == 4 and {"corte", "plegado", "grabado"} <= {layer.dxf.name for layer in doc.layers}
    assert len(dxf_loops(doc, "plegado")) == 4 and not dxf_loops(doc, "grabado")
    want_contour = total_length(flat["contour"]) + sum(total_length(h) for h in flat["holes"])
    assert dxf_length(doc, "corte") == pytest.approx(want_contour, rel=1e-6)
    circles = sorted((round(e.dxf.center.x, 4), round(e.dxf.center.y, 4), round(e.dxf.radius, 4))
                     for e in doc.modelspace() if e.dxf.layer == "corte" and e.dxftype() == "CIRCLE")
    want_circles = sorted((round(s["center"][0], 4), round(s["center"][1], 4), round(s["radius"], 4))
                          for h in flat["holes"] for s in h if s["kind"] == "circle")
    assert circles == want_circles
    bends = sorted(tuple(sorted(((round(e.dxf.start.x, 4), round(e.dxf.start.y, 4)), (round(e.dxf.end.x, 4), round(e.dxf.end.y, 4)))))
                   for e in doc.modelspace() if e.dxf.layer == "plegado")
    expected = sorted(tuple(sorted(((round(b["line"][0][0], 4), round(b["line"][0][1], 4)), (round(b["line"][1][0], 4), round(b["line"][1][1], 4)))))
                      for b in flat["bends"])
    assert bends == expected

    svg = run("export.outline", part=pid, format="svg")
    assert svg["size_mm"] == pytest.approx(flat["size_mm"], abs=1e-5)
    svg_text = Path(svg["file"]).read_text(encoding="utf-8")
    assert 'width="110.79646mm"' in svg_text and 'id="plegado"' in svg_text

    # Se guarda el proyecto y se vuelve a abrir: el desplegado se rehace desde el texto del diseño.
    saved = rt.home / "proyectos" / "chapa.a3d"
    run("project.save", path=str(saved))
    run("project.new", name="vacío", discard=True)
    run("project.open", path=str(saved))
    assert "flat" not in rt.project.document.ext["forge"]["parts"][pid]
    again = run("export.outline", part=pid, format="dxf")
    assert again["file"] != out["file"] and Path(out["file"]).is_file()
    assert again["size_mm"] == pytest.approx(out["size_mm"], abs=1e-6)
    assert again["bends"] == out["bends"]


def test_sheet_without_unfold_and_forged_solid_without_sheet(rt, run):
    source = """forgedown 1
part "Chapa" {
  base = sheet [60, 40] mm thickness 2 mm k 0.4 at [0, 0, 0]
  a = bend base.side[0] angle 90 deg length 15 mm radius 2 mm
  hueco = hole 8 mm on base.top
}"""
    pid = run("forge.create", source=source)["part"]
    out = run("export.outline", part=pid, format="dxf")
    arm = 15 + math.pi / 2 * (2 + 0.4 * 2)
    assert out["unfold"] is True and out["size_mm"] == pytest.approx([60, 40 + arm], abs=1e-4)
    assert out["holes"] == 1 and len(out["bends"]) == 1
    refused = rt.bus.execute("export.outline", {"part": pid, "face": "f_loquesea"})
    assert refused.error["code"] == "face_not_found", "con `face`, una chapa es una pieza como las demás"

    solid_src = 'forgedown 1\npart "Taco" {\n  pie = add box [40, 30, 10] mm at [0, 0, 0]\n  hueco = hole 6 mm on pie.top\n}'
    tip = run("forge.create", source=solid_src)["part"]
    found = run("export.outline", part=tip, format="dxf")
    assert "unfold" not in found and found["face_auto"] is True
    assert found["area_mm2"] == pytest.approx(40 * 30 - math.pi * 3**2, rel=1e-4)
    assert found["segments"]["lines"] == 4 and found["segments"]["circles"] == 1


def test_outline_refusals_and_no_overwrite(rt, run):
    add_part(rt, Box(20, 20, 20), name="Taco", pid="p")
    second = run("export.outline", part="p", format="svg")
    third = run("export.outline", part="p", format="svg")
    assert second["file"] != third["file"] and Path(second["file"]).is_file() and Path(third["file"]).is_file()

    missing = rt.bus.execute("export.outline", {"part": "nada"})
    assert missing.error["code"] == "part_not_found"
    bad_face = rt.bus.execute("export.outline", {"part": "p", "face": "f_nada"})
    assert bad_face.error["code"] == "face_not_found"

    # Cara cilíndrica: no es plana.
    geo2, _ = add_part(rt, Cylinder(10, 20), name="Cilindro", pid="c")
    circles = [f.id for f in rt.project.document.geometries[geo2.id].faces if f.kind == "cylinder"]
    res = rt.bus.execute("export.outline", {"part": "c", "face": circles[0]})
    assert res.error["code"] == "face_not_planar", res.error

    # Sin cara plana y desde malla.
    add_part(rt, Sphere(5), name="Bola", pid="b")
    res = rt.bus.execute("export.outline", {"part": "b"})
    assert res.error["code"] == "no_planar_face"

    folder = rt.home / "subidas"
    folder.mkdir(exist_ok=True)
    mpath = folder / "malla.stl"
    trimesh.creation.box((10, 10, 10)).export(mpath)
    job = run("import.mesh", paths=[str(mpath)], unit="mm", mode="replace", discard=True)
    assert rt.jobs.wait(job.id, 60).status == "done"
    mesh_pid = next(iter(rt.project.document.parts))
    res = rt.bus.execute("export.outline", {"part": mesh_pid})
    assert res.error["code"] == "mesh_has_no_face"

    # Una chapa con `face` se niega y dice cómo salir.
    src = 'forgedown 1\npart "Chapa" {\n  base = sheet [60, 40] mm thickness 2 mm at [0, 0, 0]\n  plano = unfold\n}'
    run("project.new", name="chapa", discard=True)
    sid = run("forge.create", source=src)["part"]
    res = rt.bus.execute("export.outline", {"part": sid, "face": "f_x"})
    assert res.error["code"] == "face_not_found"


def test_a_sheet_changed_elsewhere_does_not_export_its_old_unfold(rt, run):
    run("project.new", name="Chapa")
    part = run("forge.create", source=(REPO / "examples" / "forgedown" / "caja_chapa.forge").read_text(encoding="utf-8"))["part"]
    run("export.outline", part=part)
    geo = rt.project.geometry.add(Box(30, 20, 2), "otra")

    def put(doc):
        doc.geometries[geo.id] = geo
        doc.parts[part].geometry = geo.id

    rt.edit("Cambiar por otro lado", put)
    res = rt.bus.execute("export.outline", {"part": part})
    assert not res.ok and res.error["code"] == "design_drifted"
    face = next(f.id for f in geo.faces if f.kind == "plane")
    assert run("export.outline", part=part, face=face)["holes"] == 0


def test_a_part_that_is_not_a_plate_says_the_outline_is_only_its_face(rt, run):
    plate = Box(60, 40, 4) - Pos(12, 7, 0) * Cylinder(4, 10)
    add_part(rt, plate, "Placa", "a")
    add_part(rt, plate + Pos(-20, 0, 10) * Cylinder(5, 20), "Con poste", "b")
    assert run("export.outline", part="a")["warnings"] == []
    assert any("no es una placa" in w for w in run("export.outline", part="b")["warnings"])


def test_export_leaves_the_shared_mesh_alone(rt, run):
    geo, pid = add_part(rt, Cylinder(10, 20), "CON")
    before = rt.project.geometry.mesh(geo.id).encode()
    out = run("export.model", format="stl", parts=[pid], tolerance_mm=2)
    assert Path(out["file"]).name == "_CON.stl"
    assert rt.project.geometry.mesh(geo.id).encode() == before and rt.project.geometry.shape(geo.id).is_valid


def test_for_the_bed_each_part_lies_down_as_it_will_be_printed(rt, run):
    """Una placa de pie en el montaje se imprime tumbada: el STL ya sale así, sin girarlo en el laminador."""
    up = Pose(position=(100, 20, 30), quat=(math.sqrt(0.5), 0, 0, math.sqrt(0.5)))
    run("project.new", name="cama", discard=True)
    add_part(rt, Box(60, 40, 5), name="Placa", pid="p", pose=up)
    add_part(rt, Box(30, 20, 5), name="Otra", pid="q", pose=up)
    assert run("export.model", format="stl", parts=["p"])["size_mm"] == pytest.approx([60, 5, 40], abs=0.02)
    said = run("export.model", format="stl", parts=["p"], on_bed=True)
    assert any("print.orient" in w for w in said["warnings"])
    run("print.orient", parts=["p", "q"])
    one = run("export.model", format="stl", parts=["p", "q"], on_bed=True)
    assert len(one["files"]) == 2 and not one["warnings"]
    for f in one["files"]:
        low, high = f["bounds"]
        assert low[2] == pytest.approx(0, abs=0.01) and high[2] == pytest.approx(5, abs=0.02) and low[0] == pytest.approx(-high[0], abs=0.02)
    for how in ({"format": "3mf"}, {"format": "stl", "merge": True}):
        both = run("export.model", parts=["p", "q"], on_bed=True, **how)
        assert both["bounds"]["min"][2] == pytest.approx(0, abs=0.01) and both["size_mm"][2] == pytest.approx(5, abs=0.02)
        assert min(both["size_mm"][:2]) > 40 or max(both["size_mm"][:2]) > 90, "no van una encima de otra"
