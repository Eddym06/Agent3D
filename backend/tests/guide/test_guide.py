from __future__ import annotations

import csv
import io
import os

import pytest
from build123d import Box, Cylinder, Pos
from PIL import Image

from agent3d.core.models import Annotation, Part, Pose
from agent3d.plugins.guide.suggest import suggest


@pytest.fixture
def add(rt):
    def _add(pid, shape, name=None, material=None, pos=(0, 0, 0), **more):
        g = rt.project.geometry.add(shape, pid)

        def edit(doc):
            doc.geometries[g.id] = g
            pose = Pose(position=pos)
            doc.parts[pid] = Part(id=pid, name=name or pid, geometry=g.id, pose=pose, home=pose.model_copy(), material=material, **more)

        rt.edit("prueba", edit)

    return _add


@pytest.fixture
def work(rt, run):
    def _work(name, **params):
        info = rt.jobs.wait(run(name, **params).id, 120)
        if os.environ.get("CI") and info.status == "failed" and info.error["code"] == "render_failed":
            pytest.skip("sin OpenGL en CI")
        assert info.status == "done", info.error
        return info.result

    return _work


@pytest.mark.parametrize(("name", "shape", "material", "supply"), [
    ("Tornillo M6×40 (1)", Cylinder(3, 40), "steel", "buy"),
    ("Rodamiento 608", Cylinder(11, 7) - Cylinder(4, 8), "steel", "buy"),
    ("Ball bearing", Cylinder(11, 7) - Cylinder(4, 8), None, "buy"),
    ("Soporte del motor", Box(40, 40, 30) - Pos(0, 0, 10) * Box(30, 30, 30), "pla", "print"),
    ("Soporte de motor", Box(40, 40, 30) - Pos(0, 0, 10) * Box(30, 30, 30), "aluminum", "make"),
    ("Motor bracket", Box(60, 60, 5), "aluminum", "cut"),
    ("Panel", Box(200, 120, 6) - Cylinder(5, 10), "plywood", "cut"),
    ("Larguero", Box(20, 20, 300) - Box(16, 16, 300), "aluminum", "cut"),
    ("Bloque", Box(40, 40, 40) - Pos(0, 0, 15) * Cylinder(5, 20), "steel", "make"),
    ("Cosa rara", Box(40, 40, 40), None, None),
])
def test_proposals(rt, add, name, shape, material, supply):
    add("p_1", shape, name, material)
    found = suggest(rt.project.document, rt.project.document.parts["p_1"])
    assert (found["supply"] if found else None) == supply


def test_proposals_are_not_decisions_until_accepted(rt, run, add):
    add("p_a", Cylinder(3, 20), "Tornillo M6 (1)", "steel")
    add("p_b", Cylinder(3, 20), "Tornillo M6 (2)", "steel")
    add("p_c", Box(10, 10, 10), "Cosa")
    g = run("guide.get")
    screws = next(r for r in g["groups"]["undecided"] if r["quantity"] == 2)
    assert screws["proposal"]["supply"] == "buy" and g["summary"]["undecided"] == 3 and g["summary"]["proposed"] == 2
    assert rt.project.document.parts["p_a"].supply is None
    out = run("guide.accept")
    assert out["accepted"] == 2 and rt.project.document.parts["p_a"].supply == "buy" and rt.project.document.parts["p_c"].supply is None
    row = run("guide.get")["groups"]["buy"][0]
    assert row["missing"] == ["spec"] and row["purchase"] is None  # No se inventa nada.
    run("guide.set_purchase", parts=["p_a", "p_b"], spec="ISO 4762 M6×20", url="https://ejemplo.org/x")
    run("guide.set_purchase", parts=["p_a", "p_b"], url="")
    row = run("guide.get")["groups"]["buy"][0]
    assert row["missing"] == [] and row["purchase"]["spec"] == "ISO 4762 M6×20" and row["purchase"]["url"] is None
    run("project.undo")
    assert rt.project.document.parts["p_a"].purchase.url == "https://ejemplo.org/x"
    assert not rt.bus.execute("guide.set_purchase", {"parts": ["p_a"], "url": "javascript:alert(1)"}).ok
    assert not rt.bus.execute("guide.accept", {"parts": ["p_a"]}).ok


def test_same_part_got_in_two_ways_makes_two_rows(run, add):
    for k in "ab":
        add(f"p_{k}", Box(10, 10, 10), f"Taco {k}", "pla")
    run("guide.assign", parts=["p_a"], supply="print")
    run("guide.assign", parts=["p_b"], supply="buy")
    g = run("guide.get")["groups"]
    assert g["print"][0]["parts"] == ["p_a"] and g["buy"][0]["parts"] == ["p_b"]
    out = run("steps.bom", csv=True)
    assert {r["supply"] for r in out["items"]} == {"print", "buy"}
    with open(out["file"], encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(io.StringIO(f.read()), delimiter=";"))
    assert {r["Cómo se consigue"] for r in rows} == {"Imprimir", "Comprar"}


def test_marks_remember_what_they_were(rt, run, add):
    add("p_a", Box(10, 10, 10), "Taco", "pla")
    step = run("steps.create", title="Coloca el taco", parts=["p_a"])["step"]
    run("guide.assign", parts=["p_a"], supply="print")
    run("guide.mark", parts=["p_a"], steps=[step])
    g = run("guide.get")
    assert g["groups"]["print"][0]["done"] == "all" and g["steps"][0]["done"] == "all"
    run("parts.move", parts=["p_a"], translate=[0, 0, 5])
    assert run("guide.get")["groups"]["print"][0]["done"] == "all"  # Moverla no obliga a reimprimirla.
    run("parts.set_material", parts=["p_a"], material="petg")
    assert run("guide.get")["groups"]["print"][0]["done"] == "changed"
    assert "[!]" in run("guide.read")["text"]
    run("guide.mark", parts=["p_a"], done=False)
    assert run("guide.get")["groups"]["print"][0]["done"] == "none"


def test_paper_copy_goes_stale(rt, run, add):
    add("p_a", Box(10, 10, 10), "Taco", "pla")
    add("p_b", Box(10, 20, 10), "Tapa", "pla")
    a = run("steps.create", title="Taco", parts=["p_a"])["step"]
    run("steps.create", title="Tapa", parts=["p_b"])
    assert run("guide.get")["edition"]["issued"] is None
    code = run("guide.issue")["code"]
    e = run("guide.get")["edition"]
    assert e["code"] == code and not e["stale"]
    path = str(rt.home / "proyectos" / "g.a3d")
    run("project.save", path=path)
    run("project.open", path=path)
    assert not run("guide.get")["edition"]["stale"]
    run("steps.update", step=a, tool="Llave de 10")
    run("parts.delete", parts=["p_b"])
    add("p_c", Box(5, 5, 5), "Cuña")
    e = run("guide.get")["edition"]
    assert e["stale"] and e["code"] != code
    said = " ".join(c["text"] for c in e["changes"])
    assert all(x in said for x in ("Piezas añadidas: «Cuña»", "Piezas quitadas: «Tapa»", "Pasos cambiados: «Taco»", "Pasos quitados: «Tapa»"))


def test_text_has_everything_for_an_ai(rt, run, work, prensa):
    run("guide.accept")
    run("guide.set_intro", text="Lima los bordes.")
    rt.edit("nota", lambda d: d.annotations.update(n_1=Annotation(id="n_1", text="Falta la arandela", created="x")))
    rt.edit("pedido", lambda d: d.annotations.update(n_2=Annotation(id="n_2", text="Agranda el agujero", created="x", request=True),
                                                     n_3=Annotation(id="n_3", text="Revisado por la IA", created="x", author="agent")))
    work("verify.run")
    text = run("guide.read")["text"]
    for x in ("guía de construcción", "Lima los bordes.", "## Qué comprar", "## Falta por resolver", "## Herramientas", "## Armado", "### [ ] 1.", "## Verificación geométrica", "Falta la arandela"):
        assert x in text, x
    assert "Agranda el agujero" not in text and "Revisado por la IA" not in text, "el trabajo en curso no va en la guía"
    doc = rt.project.document
    assert sum(r["quantity"] for g in run("guide.get")["groups"].values() for r in g) == len(doc.parts)
    assert "€" not in text and "$" not in text


def test_step_pictures_without_a_browser(rt, run, work, prensa):
    first, second = (s.id for s in rt.project.document.steps[:2])
    out = work("guide.illustrate", steps=[first, second])
    assert out["drawn"] == out["from_server"] == 2
    g = run("guide.get")["steps"]
    assert g[0]["image"]["url"] and not g[0]["image"]["stale"] and g[2]["image"]["url"] is None
    with Image.open(io.BytesIO(rt.project.results[f"guide/{first}.jpg"])) as im:
        assert im.format == "JPEG" and im.size == (1080, 720) and im.convert("L").getextrema()[0] < 120
    run("parts.set_color", parts=rt.project.document.steps[0].parts, color="#ff0000")
    assert run("guide.get")["steps"][0]["image"]["stale"]


def test_fit_coupons_are_not_part_of_the_build(run, add):
    add("p_a", Box(10, 10, 10), "Taco", "pla")
    run("fits.create_coupon", kind="turn")
    assert run("guide.get")["summary"]["pieces"] == 1


def test_empty_project(run):
    g = run("guide.get")
    assert g["summary"]["pieces"] == 0 and g["missing"][0]["code"] == "steps"


def test_a_cable_under_the_base_is_drawn_from_below(rt, run):
    from types import SimpleNamespace

    from build123d import Box

    from agent3d.core.models import Part, Pose, Step
    from agent3d.plugins.guide.images import HEIGHT, WIDTH, camera_for, image_key

    g = {k: rt.project.geometry.add(Box(*s), k) for k, s in {"base": (200, 100, 4), "cubo": (10, 10, 10)}.items()}

    def edit(doc):
        for x in g.values():
            doc.geometries[x.id] = x
        for i, (geo, at) in {"base": ("base", (0, 0, 0)), "abajo": ("cubo", (-50, 0, -7)), "abajo2": ("cubo", (50, 0, -7)), "arriba": ("cubo", (-50, 0, 7)), "arriba2": ("cubo", (50, 0, 7))}.items():
            pose = Pose(position=at)
            doc.parts[i] = Part(id=i, name=i, geometry=g[geo].id, pose=pose, home=pose.model_copy())
        doc.steps = [Step(id="s0", title="todo", parts=["base", "abajo", "abajo2", "arriba", "arriba2"])]

    rt.edit("prueba", edit)
    made = {}
    for side, z in (("abajo", -8), ("arriba", 8)):
        made[side] = run("cables.create", name=side, diameter=1.5, points=[{"part": side, "at": [-45, 0, z]}, {"part": "base", "at": [0, 0, 2.5 * z / 2]}, {"part": f"{side}2", "at": [45, 0, z]}])["id"]
    rt.edit("pasos", lambda doc: doc.steps.extend(Step(id=k, title=k, parts=[], cables=[c]) for k, c in made.items()))
    doc = rt.project.document
    ctx = SimpleNamespace(doc=doc, geometry=rt.project.geometry)
    cams = {s.id: camera_for(ctx, s, WIDTH / HEIGHT) for s in doc.steps if s.cables}
    assert cams["abajo"].position[2] < 0 < cams["arriba"].position[2]
    before = image_key(doc, doc.steps[-1])
    rt.edit("color", lambda d: setattr(d.cables[made["abajo"]], "color", "#ff0000"))
    assert image_key(rt.project.document, rt.project.document.steps[-1]) != before  # Un cable ya puesto también sale en el dibujo
