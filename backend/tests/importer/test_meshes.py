from __future__ import annotations

import io
import struct
import zipfile
from collections import Counter
from pathlib import Path

import numpy as np
import pytest
from build123d import Box, Cylinder, Pos, Rot, Shape, Sphere, fillet

from agent3d.core.geometry import _face_table, tessellate
from agent3d.plugins.importer.mesh_check import crossings, repair
from agent3d.plugins.importer.mesh_read import read
from agent3d.plugins.importer.mesh_regions import build
from agent3d.plugins.importer.meshes import suggest

NS = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"


@pytest.fixture
def folder(rt) -> Path:
    return rt.home / "subidas"


@pytest.fixture
def load(rt):
    def _load(*paths: Path, **params):
        res = rt.bus.execute("import.mesh", {"paths": [str(p) for p in paths], **params})
        assert res.ok, res.error
        return rt.jobs.wait(res.job.id, 120)

    return _load


def soup(shape: Shape) -> np.ndarray:
    m = tessellate(shape, _face_table(shape, None))
    return m.positions[m.triangles].astype(np.float32)


def stl(path: Path, tri: np.ndarray, header: bytes = b"solid hecho a mano", count: int | None = None) -> Path:
    data = np.zeros(len(tri), np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
    data["v"] = tri
    path.write_bytes(header.ljust(80, b" ") + struct.pack("<I", len(tri) if count is None else count) + data.tobytes())
    return path


def ascii_stl(path: Path, solids: dict[str, np.ndarray]) -> Path:
    out = []
    for name, tri in solids.items():
        out.append(f"solid {name}")
        for t in tri:
            out += ["facet normal 0 0 0", "outer loop", *(f"vertex {a:.6g} {b:.6g} {c:.6g}" for a, b, c in t), "endloop", "endfacet"]
        out.append(f"endsolid {name}")
    path.write_text("\n".join(out), encoding="utf-8")
    return path


def mesh_xml(tri: np.ndarray) -> str:
    v = "".join(f'<vertex x="{a:.6g}" y="{b:.6g}" z="{c:.6g}"/>' for a, b, c in tri.reshape(-1, 3))
    t = "".join(f'<triangle v1="{3 * i}" v2="{3 * i + 1}" v3="{3 * i + 2}"/>' for i in range(len(tri)))
    return f"<mesh><vertices>{v}</vertices><triangles>{t}</triangles></mesh>"


def three_mf(path: Path, resources: str, build_: str, unit: str = "millimeter", before: str = "", extra: dict[str, str] | None = None) -> Path:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("_rels/.rels", '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship '
                   'Target="/3D/modelo.model" Id="r0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
        z.writestr("3D/modelo.model", f'<?xml version="1.0" encoding="UTF-8"?>{before}<model unit="{unit}" xmlns="{NS}" xmlns:p="http://schemas.microsoft.com/'
                   f'3dmanufacturing/production/2015/06"><metadata name="Title">Mi conjunto</metadata><resources>{resources}</resources><build>{build_}</build></model>')
        for name, text in (extra or {}).items():
            z.writestr(name, text)
    return path


def codes(job) -> list[str]:
    return [w["code"] for w in job.result["warnings"]]


CUBE = soup(Box(20, 30, 40))
PLATE = Box(60, 40, 10) - Pos(15, 0, 0) * Cylinder(4, 10) - Pos(-15, 0, 0) * Cylinder(3, 10)


# --- Unidades --------------------------------------------------------------------------------------


def test_stl_units_are_never_assumed(rt, folder, load, run):
    path = stl(folder / "caja.stl", CUBE)
    job = load(path)
    assert job.status == "failed" and job.error["code"] == "unit_needed"
    assert job.error["details"]["suggested"] == "mm" and "mm" in job.error["hint"] and not rt.project.document.parts
    info = run("import.mesh_info", paths=[str(path)])
    assert info["size"] == [20, 30, 40] and info["file_unit"] is None and info["options"][0] == {"unit": "mm", "max_mm": 40, "fits": True}
    job = load(path, unit="in")
    assert job.status == "done", job.error
    (part,) = rt.project.document.parts.values()
    g = rt.project.document.geometries[part.geometry]
    assert g.bbox_max == pytest.approx((254, 381, 508)) and part.name == "caja" and g.source == "mesh"


@pytest.mark.parametrize(("size", "best"), [(120, "mm"), (12, "mm"), (3.2, "in"), (0.15, "m"), (1500, "mm"), (80_000, "um")])
def test_suggestion_by_size(size, best):
    assert suggest(size)[0]["unit"] == best


def test_header_unit_is_used(folder, load, run):
    path = stl(folder / "u.stl", CUBE / 10, b"COLOR=abc UNITS=cm")
    assert run("import.mesh_info", paths=[str(path)])["file_unit"] == "cm"
    assert load(path).result["bounds"]["max"] == pytest.approx([10, 15, 20])


# --- Forma -----------------------------------------------------------------------------------------


def test_faces_match_the_cad(rt, folder, load):
    job = load(stl(folder / "placa.stl", soup(PLATE)), unit="mm")
    r = job.result
    assert r["closed"] and r["faces"] == {"plane": 6, "cylinder": 2} and codes(job) == ["mesh_only"]
    g = rt.project.geometry.meta(rt.project.document.parts[r["part_ids"][0]].geometry)
    assert sorted(round(f.radius, 3) for f in g.faces if f.kind == "cylinder") == [3, 4]
    assert g.volume == pytest.approx(PLATE.volume, rel=2e-3)
    hole = next(f for f in g.faces if f.radius == pytest.approx(4, abs=1e-3))
    assert abs(hole.axis[2]) == pytest.approx(1) and hole.axis_origin[:2] == pytest.approx((15, 0), abs=1e-3)
    assert np.hypot(hole.center[0] - 15, hole.center[1]) == pytest.approx(4, abs=0.05) and hole.normal[0] * (hole.center[0] - 15) <= 0.01


@pytest.mark.parametrize("shape", [Sphere(12), fillet(Box(40, 30, 20).edges(), 3), PLATE, Cylinder(10, 30) - Rot(0, 90, 0) * Cylinder(3, 40)], ids=["bola", "cantos", "placa", "husillo"])
def test_regions_count_like_the_brep(shape):
    v, index = np.unique(soup(shape).reshape(-1, 3), axis=0, return_inverse=True)
    v, f, _, r = repair(v.astype(float), index.reshape(-1, 3))
    data, faces = build(v, f)
    real = Counter(x.geom_type.name.lower() for x in shape.faces())
    assert r.closed and Counter(x.kind for x in faces) == real
    assert sum(x.area for x in faces) == pytest.approx(shape.area, rel=0.01)
    assert [x[0] for x in data.faces] == [x.id for x in faces] and sum(x[2] for x in data.faces) == len(data.indices) == len(f) * 3


def test_face_ids_survive_reimporting(rt, folder, load):
    tri = soup(PLATE)
    a = load(stl(folder / "a.stl", tri), unit="mm").result
    b = load(stl(folder / "b.stl", tri[::-1][:, [1, 2, 0]]), unit="mm").result
    ids = [{f.id for f in rt.project.geometry.meta(rt.project.document.parts[r["part_ids"][0]].geometry).faces} for r in (a, b)]
    assert len(ids[0] & ids[1]) == 8


def test_noise_does_not_explode():
    """Un escaneo rugoso: sin caras claras, pero con un número razonable de zonas."""
    n = 120
    x, y = np.meshgrid(np.linspace(0, 50, n), np.linspace(0, 50, n))
    z = np.random.default_rng(1).normal(0, 0.4, (n, n))
    v = np.stack([x, y, z], 2).reshape(-1, 3)
    i = np.arange(n * n).reshape(n, n)
    f = np.concatenate([np.stack([i[:-1, :-1], i[:-1, 1:], i[1:, 1:]], 2).reshape(-1, 3), np.stack([i[:-1, :-1], i[1:, 1:], i[1:, :-1]], 2).reshape(-1, 3)])
    data, faces = build(v, f)
    assert len(faces) <= 3000 and len(data.triangles) == len(f)


# --- Defectos ----------------------------------------------------------------------------------------


def test_open_mesh_says_so_and_has_no_mass(rt, folder, load, run):
    job = load(stl(folder / "abierta.stl", CUBE[2:]), unit="mm")
    assert "mesh_open" in codes(job) and not job.result["closed"]
    g = next(iter(rt.project.document.geometries.values()))
    assert not g.closed and g.volume == 0 and any("hueco" in x for x in g.issues)
    (message,) = [w["message"] for w in job.result["warnings"] if w["code"] == "mesh_open"]
    assert "50,0 mm" in message  # Falta una cara de 30 × 40


def test_inverted_mesh_is_turned(folder, load):
    job = load(stl(folder / "reves.stl", CUBE[:, ::-1]), unit="mm")
    assert "mesh_inverted" in codes(job) and job.result["closed"]
    mixed = CUBE.copy()
    mixed[3] = mixed[3, ::-1]
    job = load(stl(folder / "mezcla.stl", mixed), unit="mm")
    assert "mesh_inverted" in codes(job) and job.result["closed"]


def test_inner_cavity_is_not_inverted(rt, folder, load):
    job = load(stl(folder / "hueca.stl", np.concatenate([CUBE, soup(Box(10, 10, 10))[:, ::-1]])), unit="mm", split=True)
    assert codes(job) == ["mesh_only"] and job.result["parts"] == 1
    assert next(iter(rt.project.document.geometries.values())).volume == pytest.approx(23000)


def test_self_crossing_is_found():
    a, b = CUBE, soup(Pos(8, 3, 2) * Box(20, 5, 5))
    for tri, crosses in ((np.concatenate([a, b]), True), (a, False), (np.concatenate([a, soup(Pos(0, 30, 0) * Box(20, 30, 40))]), False)):
        v, index = np.unique(tri.reshape(-1, 3), axis=0, return_inverse=True)
        n, at = crossings(v.astype(float), index.reshape(-1, 3))
        assert (n > 0) is crosses
        if crosses:
            assert at[0] == pytest.approx(10)


def test_bodies_split_only_when_asked(rt, folder, load):
    path = stl(folder / "dos.stl", np.concatenate([CUBE, soup(Pos(50, 0, 0) * Sphere(8))]))
    job = load(path, unit="mm")
    assert job.result["parts"] == 1 and "mesh_bodies" in codes(job)
    job = load(path, unit="mm", split=True, mode="replace", discard=True)
    assert job.result["parts"] == 2 and "mesh_bodies" not in codes(job)
    assert {p.name for p in rt.project.document.parts.values()} == {"dos 1", "dos 2"} and len(rt.project.document.groups) == 1


def test_small_cracks_are_closed(folder, load):
    tri = soup(PLATE).copy()
    tri += np.random.default_rng(0).uniform(-2e-5, 2e-5, tri.shape).astype(np.float32)
    assert load(stl(folder / "grietas.stl", tri), unit="mm").result["closed"]


# --- Archivos --------------------------------------------------------------------------------------


def test_ascii_with_several_solids(rt, folder, load):
    job = load(ascii_stl(folder / "texto.stl", {"tapa": CUBE, "bola": soup(Pos(60, 0, 0) * Sphere(8))}), unit="mm")
    assert job.status == "done", job.error
    assert {p.name for p in rt.project.document.parts.values()} == {"tapa", "bola"}


def test_damaged_files(folder, load):
    cut = stl(folder / "cortado.stl", CUBE, b"binario", count=40)
    assert "mesh_truncated" in codes(load(cut, unit="mm"))
    bad = CUBE.copy()
    bad[0, 0, 0] = np.nan
    assert "mesh_damaged" in codes(load(stl(folder / "nan.stl", bad), unit="mm"))
    for name, raw in (("vacio.stl", b""), ("texto.stl", b"hola, no soy un stl"), ("falso.3mf", b"PK\x03\x04roto"), ("letras.stl", b"solid a\nfacet normal\nvertex a b c\nvertex 1 2 3\nvertex 1 2 4\nendsolid")):
        (folder / name).write_bytes(raw)
        job = load(folder / name, unit="mm")
        assert job.status == "failed" and job.error["code"] in ("mesh_invalid", "mesh_empty"), (name, job.error)


def test_3mf_units_instances_names_and_colors(rt, folder, load):
    res = ('<basematerials id="9"><base name="Rojo" displaycolor="#CC2211FF"/></basematerials>'
           f'<object id="1" name="Pata" type="model" pid="9" pindex="0">{mesh_xml(CUBE / 25.4)}</object>'
           '<object id="2" name="Mesa" type="model"><components><component objectid="1"/><component objectid="1" transform="0 1 0 -1 0 0 0 0 1 4 0 0"/>'
           '<component objectid="1" transform="-1 0 0 0 1 0 0 0 1 8 0 0"/></components></object>'
           f'<object id="3" type="support">{mesh_xml(CUBE)}</object>')
    path = three_mf(folder / "mesa.3mf", res, '<item objectid="2" transform="1 0 0 0 1 0 0 0 1 0 0 2"/><item objectid="3"/>', unit="inch")
    job = load(path, mode="replace")
    assert job.status == "done", job.error
    d, r = rt.project.document, job.result
    assert (r["unit"], r["parts"], d.name) == ("in", 3, "Mi conjunto") and "mesh_skipped" in codes(job)
    parts = list(d.parts.values())
    assert [p.name for p in parts] == ["Pata", "Pata (2)", "Pata (3)"] and {p.color for p in parts} == {"#cc2211"}
    assert parts[0].geometry == parts[1].geometry and len(d.groups) == 1
    assert parts[1].pose.position == pytest.approx((101.6, 0, 50.8)) and abs(parts[1].pose.quat[2]) == pytest.approx(0.7071, abs=1e-3)
    assert all(d.geometries[p.geometry].volume == pytest.approx(24000, rel=1e-4) for p in parts)  # La espejada sigue siendo positiva


def test_3mf_from_slicers_with_split_files(rt, folder, load):
    sub = f'<?xml version="1.0"?><model unit="millimeter" xmlns="{NS}"><resources><object id="5" type="model">{mesh_xml(CUBE)}</object></resources></model>'
    names = '<config><object id="8"><metadata key="name" value="Carcasa"/><part id="5"><metadata key="name" value="Tapa.stl"/></part></object></config>'
    path = three_mf(folder / "orca.3mf", '<object id="8" type="model"><components><component p:path="/3D/Objects/o.model" objectid="5"/></components></object>',
                    '<item objectid="8"/>', extra={"3D/Objects/o.model": sub, "Metadata/model_settings.config": names})
    job = load(path)
    assert job.status == "done", job.error
    assert [p.name for p in rt.project.document.parts.values()] == ["Tapa.stl"]


def test_3mf_attacks(folder, load):
    cube = f'<object id="1" type="model">{mesh_xml(CUBE)}</object>'
    for name, kw, code in (
        ("entidad", {"before": '<!DOCTYPE m [<!ENTITY a "aaaa">]>'}, "xml_forbidden"),
        ("externa", {"before": '<!DOCTYPE m SYSTEM "file:///etc/passwd">'}, "xml_forbidden"),
    ):
        job = load(three_mf(folder / f"{name}.3mf", cube, '<item objectid="1"/>', **kw))
        assert job.error["code"] == code
    loop = '<object id="1" type="model"><components><component objectid="2"/></components></object><object id="2" type="model"><components><component objectid="1"/></components></object>'
    assert load(three_mf(folder / "bucle.3mf", loop, '<item objectid="1"/>')).error["code"] == "mesh_invalid"
    assert load(three_mf(folder / "falta.3mf", cube, '<item objectid="7"/>')).error["code"] == "mesh_invalid"
    out = '<object id="1" type="model"><mesh><vertices><vertex x="0" y="0" z="0"/></vertices><triangles><triangle v1="0" v2="1" v3="-9"/></triangles></mesh></object>'
    assert load(three_mf(folder / "fuera.3mf", out, '<item objectid="1"/>')).error["code"] == "mesh_invalid"
    # Multiplicar un objeto por componentes anidados.
    bomb = cube + "".join(f'<object id="{i}" type="model"><components>{f"<component objectid={chr(34)}{i - 1}{chr(34)}/>" * 10}</components></object>' for i in range(2, 9))
    assert load(three_mf(folder / "bomba.3mf", bomb, '<item objectid="8"/>')).error["code"] == "mesh_too_large"


def test_zip_bomb_stops(folder, monkeypatch):
    from agent3d.core.errors import A3DError
    from agent3d.plugins.importer import mesh_read

    monkeypatch.setattr(mesh_read, "MAX_XML", 3_000_000)
    path = three_mf(folder / "gorda.3mf", f'<object id="1" type="model">{mesh_xml(CUBE)}</object>' + " " * 5_000_000, '<item objectid="1"/>')
    assert path.stat().st_size < 50_000
    with pytest.raises(A3DError, match="descomprimir"):
        read(path)


# --- Con el resto del programa -----------------------------------------------------------------------


@pytest.fixture
def pair(rt, folder, load) -> list[str]:
    """Una placa y un pasador que se mete 1 mm en ella."""
    return load(stl(folder / "placa.stl", soup(PLATE)), stl(folder / "pasador.stl", soup(Pos(15, 0, 10) * Cylinder(6, 12))), unit="mm").result["part_ids"]


def test_survives_saving(rt, run, pair, tmp_path):
    path = tmp_path / "mallas.a3d"
    before = rt.project.document.model_dump()
    rt.project.save(path)
    from agent3d.core.project import Project

    again = Project.load(path).document.model_dump()
    assert again["geometries"] == before["geometries"] and again["parts"] == before["parts"]


def test_collisions_measures_and_mass(rt, run, pair):
    plate, pin = pair
    job = run("parts.check_collisions", parts=[])
    r = rt.jobs.wait(job.id, 60).result if hasattr(job, "id") else job
    assert r["overlaps"] == 1 and r["pairs"][0]["depth"] == pytest.approx(1, abs=0.05)
    run("parts.set_material", parts=pair, material="pla")
    assert run("parts.inspect", parts=[plate])["total"]["mass"] > 0
    faces = {f.radius and round(f.radius, 2): f.id for f in rt.project.geometry.meta(rt.project.document.parts[plate].geometry).faces if f.kind == "cylinder"}
    m = run("measure.take", kind="distance", refs=[{"part": plate, "face": faces[r], "use": "axis"} for r in (4.0, 3.0)])
    assert m["value"] == pytest.approx(30, abs=1e-3) and m["exact"] is False
    assert run("measure.entities", part=plate, kinds=["circle"])["total"] == 4


def test_undo_removes_them(rt, run, pair):
    rt.project.undo()
    assert not rt.project.document.parts


def test_uploads_reach_the_command(rt, folder):
    from fastapi.testclient import TestClient

    from agent3d.api.app import create_app

    buf = io.BytesIO(stl(folder / "x.stl", CUBE).read_bytes())
    with TestClient(create_app(rt)) as c:
        path = c.post("/api/files", files={"file": ("mi pieza.stl", buf)}).json()["path"]
    assert rt.bus.execute("import.mesh_info", {"paths": [path]}).result["files"][0]["triangles"] == 12


def test_simulation_and_steps_accept_meshes(rt, run, pair):
    plate, pin = pair
    run("parts.set_material", parts=pair, material="pla")
    for command in ("motion.simulate", "steps.propose"):
        job = run(command)
        assert rt.jobs.wait(job.id, 120).status == "done", command


# --- Dónde queda -----------------------------------------------------------------------------------


def test_lands_beside_what_is_already_there(prensa, folder, load, run):
    before = run("parts.inspect")["total"]["bounds"]
    poses = {k: p.pose for k, p in prensa.project.document.parts.items()}
    # Dos archivos de un mismo conjunto, lejos del origen: se mueven en bloque.
    a, b = stl(folder / "a.stl", CUBE + [500, 0, -300]), stl(folder / "b.stl", CUBE + [530, 5, -300])
    r = load(a, b, unit="mm").result
    low, high = r["bounds"]["min"], r["bounds"]["max"]
    assert low[0] >= before["max"][0] + 10 and low[2] == pytest.approx(0, abs=1e-3)
    assert (low[1] + high[1]) / 2 == pytest.approx((before["min"][1] + before["max"][1]) / 2, abs=1e-3)
    d = prensa.project.document
    pa, pb = (np.array(d.parts[x].pose.position) for x in r["part_ids"])
    assert pb - pa == pytest.approx((0, 0, 0), abs=1e-6)  # la separación de 30 y 5 mm va en la propia malla
    assert high[0] - low[0] == pytest.approx(50, abs=1e-3)
    assert {k: d.parts[k].pose for k in poses} == poses and d.parts[r["part_ids"][0]].home == d.parts[r["part_ids"][0]].pose
    assert prensa.project.session.selection.parts == r["part_ids"]


def test_file_coordinates_or_an_exact_place(prensa, folder, load):
    path = stl(folder / "tapa.stl", CUBE)
    r = load(path, unit="mm", place="file").result
    assert r["offset"] == [0, 0, 0] and r["bounds"]["min"] == pytest.approx([-10, -15, -20], abs=1e-3)
    r = load(path, unit="mm", position=[5, 6, 40]).result
    assert r["bounds"]["min"] == pytest.approx([-5, -9, 40], abs=1e-3) and r["bounds"]["max"] == pytest.approx([15, 21, 80], abs=1e-3)


def test_first_mesh_keeps_its_coordinates(folder, load):
    assert load(stl(folder / "sola.stl", CUBE), unit="mm").result["bounds"]["min"] == pytest.approx([-10, -15, -20], abs=1e-3)
