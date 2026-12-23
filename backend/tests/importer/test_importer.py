from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pytest
from build123d import Box, Color, Compound, Face, Location, Pos, Sphere, Wire, export_step

from agent3d.core.runtime import REPO
from agent3d.plugins.importer.matching import Leaf, Resolver, assign_names, clean

PRENSA = REPO / "examples" / "prensa"


@pytest.fixture
def folder(rt) -> Path:
    return rt.home / "subidas"


@pytest.fixture
def load(rt):
    """Importa y espera. Devuelve el trabajo terminado."""

    def _load(path: Path, **params):
        res = rt.bus.execute("import.step", {"path": str(path), **params})
        assert res.ok, res.error
        return rt.jobs.wait(res.job.id, 120)

    return _load


def one_box(folder: Path, name: str = "caja", label: str = "Caja", size=(10, 20, 30)) -> Path:
    b = Box(*size)
    b.label = label
    export_step(b, folder / f"{name}.step")
    return folder / f"{name}.step"


def codes(job) -> list[str]:
    return [w["code"] for w in job.result["warnings"]]


def test_prensa_completa(rt, load):
    job = load(PRENSA / "prensa.step", manifest=str(PRENSA / "prensa.json"))
    assert job.status == "done", job.error
    r = job.result
    assert (r["parts"], r["groups"], r["geometries"], r["joints"], r["steps"]) == (14, 3, 9, 13, 12)
    assert r["warnings"] == [] and r["name"] == "Prensa de banco"
    d = rt.project.document
    names = {p.name: p for p in d.parts.values()}
    screws = [names[f"Tornillo M6×44 ({i})"] for i in (1, 2, 3, 4)]
    assert len({s.geometry for s in screws}) == 1
    assert {tuple(round(c, 3) for c in s.pose.position) for s in screws} == {(-63, 22, 47.5), (-63, -22, 47.5), (69, 18, 47.5), (69, -18, 47.5)}
    base = names["Base"]
    assert base.material == "cast_iron" and base.color is None and d.groups[base.parent].name == "Cuerpo"
    jaw = next(j for j in d.joints.values() if j.type == "slider")
    assert (d.parts[jaw.parent].name, d.parts[jaw.child].name, jaw.limits.upper) == ("Base", "Mandíbula móvil", 30)
    assert not rt.project.dirty and rt.project.path is None
    # Mismo sitio en el mundo que el .a3d de referencia.
    np.testing.assert_allclose(r["bounds"]["min"], (-80, -47, 0), atol=0.05)


def test_el_a3d_importado_se_guarda_y_se_abre(rt, run, load):
    load(PRENSA / "prensa.step", manifest=str(PRENSA / "prensa.json"))
    path = run("project.save", path="copia.a3d")["path"]
    run("project.open", path=path)
    assert len(rt.project.document.parts) == 14


def test_unidades(folder, load):
    src = one_box(folder)
    text = src.read_text(encoding="utf-8")
    milli = "( LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.) )"
    assert milli in text
    size = lambda job: np.subtract(job.result["bounds"]["max"], job.result["bounds"]["min"])  # noqa: E731
    np.testing.assert_allclose(size(load(src)), (10, 20, 30), rtol=1e-5)
    meters = folder / "metros.step"
    meters.write_text(text.replace(milli, "( LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT($,.METRE.) )"), encoding="utf-8")
    np.testing.assert_allclose(size(load(meters)), (10_000, 20_000, 30_000), rtol=1e-5)
    inches = folder / "pulgadas.step"
    inches.write_text(text.replace(milli, "( CONVERSION_BASED_UNIT('INCH',#90001) LENGTH_UNIT() NAMED_UNIT(#90002) )").replace(
        "ENDSEC;\nEND-ISO", "#90001 = LENGTH_MEASURE_WITH_UNIT(LENGTH_MEASURE(25.4),#90003);\n"
        "#90002 = DIMENSIONAL_EXPONENTS(1.,0.,0.,0.,0.,0.,0.);\n"
        "#90003 = ( LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.) );\nENDSEC;\nEND-ISO"), encoding="utf-8")
    np.testing.assert_allclose(size(load(inches)), (254, 508, 762), rtol=1e-5)


@pytest.mark.parametrize("encode", [
    lambda s: s.encode("utf-8"),
    lambda s: s.encode("cp1252"),
    lambda s: s.replace("ñ", "\\X2\\00F1\\X0\\").replace("ó", "\\X\\F3").encode("ascii"),
])
def test_acentos(folder, load, rt, encode):
    src = one_box(folder, label="Cañón")
    target = folder / "acentuación.step"
    target.write_bytes(encode(src.read_text(encoding="utf-8")))
    assert load(target).status == "done"
    assert [p.name for p in rt.project.document.parts.values()] == ["Cañón"]


@pytest.mark.parametrize(("data", "code"), [
    (b"", "step_empty"),
    (b"hola", "step_invalid"),
    (b"ISO-10303-21;\nHEADER;\nbasura", "step_invalid"),
    (None, "step_invalid"),
])
def test_archivos_rotos(folder, load, rt, data, code):
    if data is None:  # Cortado a la mitad
        whole = one_box(folder).read_bytes()
        data = whole[: len(whole) // 2]
    f = folder / "roto.step"
    f.write_bytes(data)
    before = rt.project
    job = load(f)
    assert job.status == "failed" and job.error["code"] == code and job.error["hint"]
    assert rt.project is before


def test_sin_solidos(folder, load):
    export_step(Compound(label="Curvas", children=[Wire.make_circle(5)]), folder / "curva.step")
    assert load(folder / "curva.step").error["code"] == "step_no_geometry"
    face = Face.make_rect(5, 5)
    face.label = "Chapa"
    export_step(face, folder / "cara.step")
    job = load(folder / "cara.step")
    assert job.status == "done" and "surface" in codes(job)


def test_nombres_repetidos_instancias_y_cuerpos(folder, load, rt):
    b = Box(4, 4, 4)
    b.label, b.color = "Taco", Color("#336699")
    kids = [b, b.moved(Location((10, 0, 0))), b.moved(Location((20, 0, 0), (0, 0, 90)))]
    nameless = Pos(0, 30, 0) * Sphere(3)
    double = Compound([Box(1, 2, 3).solid(), (Pos(9, 0, 0) * Sphere(1)).solid()])
    double.label = "Doble"
    export_step(Compound(label="Todo", children=[*kids, nameless, double]), folder / "varios.step")
    job = load(folder / "varios.step")
    d = rt.project.document
    names = sorted(p.name for p in d.parts.values())
    # «Todo-1» es el nombre que el exportador dio a la esfera que no lo tenía.
    assert names == ["Doble (1)", "Doble (2)", "Taco (1)", "Taco (2)", "Taco (3)", "Todo-1"]
    tacos = [p for p in d.parts.values() if p.name.startswith("Taco")]
    assert len({t.geometry for t in tacos}) == 1 and tacos[0].color == "#336699"
    assert "split" in codes(job)
    assert d.name.startswith("Todo") and [g.name for g in d.groups.values()] == ["Doble"]


def test_lo_que_no_casa_avisa(folder, load, rt):
    b = Box(4, 4, 4)
    b.label = "Taco"
    export_step(Compound(label="R", children=[b, b.moved(Location((10, 0, 0)))]), folder / "r.step")
    (folder / "r.json").write_text(json.dumps({
        "parts": [{"match": "taco*", "material": "steel"}, {"match": "Fantasma", "material": "steel"},
                  {"match": "Taco (1)", "material": "unobtainium", "color": "rojo"}],
        "joints": [
            {"name": "A", "type": "fixed", "parent": "Taco (1)", "child": "Taco (2)", "origin": [0, 0, 0]},
            {"name": "B", "type": "fixed", "parent": None, "child": "Taco", "origin": [0, 0, 0]},
            {"name": "C", "type": "fixed", "parent": "Nada", "child": "Taco (1)", "origin": [0, 0, 0]},
            {"name": "D", "type": "revolute", "child": "Taco (1)", "origin": [0, 0, 0], "axis": [0, 0, 0]}],
        "steps": [{"title": "Uno", "parts": ["Taco*"]}, {"title": "Dos", "parts": ["Nada"]}],
    }), encoding="utf-8")
    job = load(folder / "r.step", manifest=str(folder / "r.json"))
    assert job.status == "done", job.error
    d = rt.project.document
    assert all(p.material == "steel" for p in d.parts.values())
    assert [j.name for j in d.joints.values()] == ["A"] and [len(s.parts) for s in d.steps] == [2]
    got = codes(job)
    for code in ("part_unmatched", "material_unknown", "color_invalid", "part_ambiguous", "joint_invalid", "step_invalid"):
        assert code in got
    assert "manifest_available" in codes(load(folder / "r.step"))


def test_json_invalido(folder, load):
    src = one_box(folder)
    (folder / "malo.json").write_text("{", encoding="utf-8")
    assert load(src, manifest=str(folder / "malo.json")).error["code"] == "manifest_invalid"
    (folder / "malo.json").write_text('{"parts": [{"material": "steel"}]}', encoding="utf-8")
    assert "parts.0.match" in load(src, manifest=str(folder / "malo.json")).error["message"]


def test_cambios_sin_guardar_y_combinar(folder, load, rt, run):
    src = one_box(folder)
    load(src)
    run("project.rename", name="Otro")
    job = load(src)
    assert job.status == "failed" and job.error["code"] == "unsaved_changes" and rt.project.document.name == "Otro"
    job = load(src, mode="merge")
    assert job.status == "done", job.error
    assert sorted(p.name for p in rt.project.document.parts.values()) == ["Caja", "Caja (1)"]
    assert rt.project.session.selection.parts == job.result["part_ids"]
    run("project.undo")
    assert len(rt.project.document.parts) == 1
    assert load(src, discard=True).status == "done" and rt.project.document.name == "Caja"


def test_cancelar(folder, load, rt):
    kids = [Pos(i * 20, 0, 0) * (Box(10, 10, 10 + i / 100) - Sphere(5.5)) for i in range(60)]
    export_step(Compound(label="Muchas", children=[k.solid() for k in kids]), folder / "muchas.step")
    before = rt.project
    job = rt.bus.execute("import.step", {"path": str(folder / "muchas.step")}).job
    time.sleep(0.3)
    start = time.monotonic()
    rt.bus.execute("jobs.cancel", {"job": job.id})
    assert rt.jobs.wait(job.id, 10).status == "cancelled"
    assert time.monotonic() - start < 3 and rt.project is before


def test_ruta_prohibida(rt, load, tmp_path):
    assert load(one_box(tmp_path)).error["code"] == "path_forbidden"


# --- Emparejado, sin OpenCascade ---------------------------------------------------------------


def leaf(product="", instance="", *groups) -> Leaf:
    return Leaf(0, [], None, product, instance, list(groups), "g" if groups else None)


def test_limpia_nombres_automaticos():
    assert [clean(n) for n in ("=>[0:1:1:2]", "SOLID", "NAUO12", "Open CASCADE STEP translator 7.8 1", " Eje\n largo ")] == ["", "", "", "", "Eje largo"]


def test_numerar_no_choca():
    rows = [leaf("Pin"), leaf("Pin"), leaf("Pin (1)"), leaf(), leaf()]
    assign_names(rows)
    assert [r.name for r in rows] == ["Pin (2)", "Pin (3)", "Pin (1)", "Pieza 1", "Pieza 2"]
    more = [leaf("Pin (1)")]
    assign_names(more, [r.name for r in rows])
    assert more[0].name not in {r.name for r in rows}


def test_rutas_y_comodines():
    rows = [leaf("M6", "", "Prensa", "Tapa"), leaf("M6", "", "Prensa", "Base"), leaf("Eje [1]", "", "Prensa", "Base")]
    assign_names(rows)
    r = Resolver(rows)
    assert r.find("tapa/M6") == [rows[0]] and r.find("Prensa/Base/M6") == [rows[1]]
    assert r.find("Base/*") == rows[1:] and r.find("M?") == rows[:2] and r.find("M6") == rows[:2]
    assert r.find("Eje [1]") == [rows[2]] and r.find("Base") == rows[1:] and r.find("X/M6") == []
