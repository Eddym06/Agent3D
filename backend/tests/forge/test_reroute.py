"""Editar el recorrido con la mano: el cambio se escribe en el texto del diseño, y se guarda y se deshace como cualquier otro."""

from __future__ import annotations

import numpy as np
import pytest

from agent3d.plugins.forge import designs, sets

BAR = """forgedown 1
part "Barra" {
  material petg
  param d = 6 mm in 3..9 "Diámetro"
  param largo = 80 mm in 60..120 "Largo"
  // Se queda este comentario
  s = add strand round d d through [[0, 0, 0], [largo/2, 0, 25], [largo, 0, 0]] mm // y este
}"""
HOSE = """forgedown 1
assembly "Manguera" {
  material petg
  piece bomba "Bomba" { c = add box [40, 40, 40] mm at [0, 0, 0]
    boca = add tube [[0, 0, 0], [0, 0, 15]] mm d 12 mm hole 8 mm on c.top }
  piece filtro "Filtro" { c = add box [40, 40, 40] mm at [0, 0, 0]
    boca = add tube [[0, 0, 0], [0, 0, 15]] mm d 12 mm hole 8 mm on c.top }
  piece manguera "Manguera" { material rubber
    m = add strand tube d 12 mm wall 2 mm through [bomba.boca.end, [60, 0, 120] mm, filtro.boca.end] }
  place bomba at [0, 0, 0]
  place filtro at [120, 0, 0] mm
}"""


class Bench:
    """Una pieza larga en el visor: lo que ve la interfaz y lo que pide."""

    def __init__(self, rt, run, source: str, piece: str | None = None) -> None:
        self.rt, self.run = rt, run
        made = run("forge.create", source=source)
        self.ids = {v["piece"]: k for k, v in designs(rt.project.document).items() if "piece" in v}
        self.part = self.ids[piece] if piece else made["part"]

    @property
    def text(self) -> str:
        return designs(self.rt.project.document)[self.part]["source"]

    @property
    def route(self) -> dict:
        return self.run("forge.routes", part=self.part)["routes"][0]

    def drag(self, **change) -> dict:
        """Prueba el cambio, lo guarda como lo haría la interfaz y devuelve cómo queda."""
        before = self.text
        got = self.run("forge.glimpse", part=self.part, route=change)
        assert self.text == before and got["mesh"]
        self.run("forge.edit", part=self.part, **got["change"])
        now = self.route
        assert now["length_mm"] == pytest.approx(got["routes"][0]["length_mm"], abs=1e-3)
        return now

    def refused(self, **change) -> str:
        res = self.rt.bus.execute("forge.glimpse", {"part": self.part, "route": change}, actor="human")
        assert not res.ok
        return res.error["message"]


def keep(n: int, **swap) -> list[dict]:
    return [swap.get(f"p{i}", {"keep": i}) for i in range(n)]


@pytest.fixture
def bar(rt, run):
    return Bench(rt, run, BAR)


@pytest.fixture
def hose(rt, run):
    return Bench(rt, run, HOSE, "manguera")


def test_it_tells_what_can_be_moved(bar):
    r = bar.route
    assert (r["kind"], r["closed"], r["locked"], r["step"]) == ("round", False, None, "s")
    assert [p["at"] for p in r["points"]] == [[0, 0, 0], [40, 0, 25], [80, 0, 0]] and not any(p["fixed"] for p in r["points"])
    assert r["sizes"]["d"] == {"value": [6.0], "fixed": False, "param": "d"}
    line = np.array(r["line"])
    assert np.linalg.norm(np.diff(line, axis=0), axis=1).sum() == pytest.approx(r["length_mm"], rel=2e-3)


def test_a_moved_point_changes_only_its_piece_of_the_text(bar, run):
    first = bar.text
    r = bar.drag(points=keep(3, p1={"keep": 1, "at": [45, 10, 25]}))
    assert r["points"][1]["at"] == [45, 10, 25]
    assert bar.text == first.replace("[largo/2, 0, 25]", "[largo/2 + 5 mm, 10 mm, 25]")
    # Sigue atado a su medida
    run("forge.edit", part=bar.part, params={"largo": 100})
    assert [p["at"][0] for p in bar.route["points"]] == [0, 55, 100]
    bar.drag(points=keep(3, p1={"keep": 1, "at": [50, 10, 25]}))
    assert "[largo/2, 10 mm, 25]" in bar.text
    for _ in range(3):
        run("project.undo")
    assert bar.text == first


def test_points_come_and_go(bar):
    r = bar.drag(points=[{"keep": 0}, {"at": [15, 5, 15]}, {"keep": 1}, {"keep": 2}])
    assert len(r["points"]) == 4 and "[[0, 0, 0], [15, 5, 15], [largo/2, 0, 25], [largo, 0, 0]] mm" in bar.text
    r = bar.drag(points=[{"keep": 0}, {"keep": 2}, {"keep": 3}])
    assert "[[0, 0, 0], [largo/2, 0, 25], [largo, 0, 0]] mm" in bar.text and "Se queda este comentario" in bar.text and "// y este" in bar.text
    assert "dos puntos" in bar.refused(points=[{"keep": 0}]) or "2 a 100" in bar.refused(points=[{"keep": 0}])


def test_a_size_per_point_keeps_up(rt, run):
    b = Bench(rt, run, BAR.replace("round d d", "oval wide [10, 14, 10] mm thick [d, 8 mm, d]"))
    b.drag(points=[{"keep": 0}, {"at": [20, 0, 18]}, {"keep": 1}, {"keep": 2}])
    assert "wide [10, 12, 14, 10] mm thick [d, (d + 8 mm)/2, 8 mm, d]" in b.text
    b.drag(points=[{"keep": 0}, {"keep": 2}, {"keep": 3}])
    assert "wide [10, 14, 10] mm thick [d, 8 mm, d]" in b.text


def test_sizes_and_profile(bar):
    assert bar.drag(sizes={"d": 8})["sizes"]["d"]["value"] == [8] and "param d = 8 mm" in bar.text
    assert bar.drag(sizes={"d": [8, 5]})["sizes"]["d"]["value"] == [8, 5] and "round d [8, 5] mm through" in bar.text
    for kind in bar.route["kinds"]:
        if kind == bar.route["kind"]:
            continue
        r = bar.drag(kind=kind)
        assert r["kind"] == kind and set(r["kinds"][kind]) <= set(r["sizes"])
    assert "medida" in bar.refused(sizes={"zeta": 3})


def test_how_it_goes(bar):
    first = bar.route["length_mm"]
    r = bar.drag(smooth=False)
    assert r["bend"] and r["length_mm"] < first
    assert bar.drag(bend=12)["bend"] == 12
    assert bar.drag(smooth=True)["length_mm"] == pytest.approx(first)
    assert bar.drag(length=120)["length_mm"] == pytest.approx(120, abs=0.01)
    assert bar.drag(length=None)["length_mm"] == pytest.approx(first)
    assert bar.drag(closed=True)["closed"] and bar.text.count("closed") == 1
    assert not bar.drag(closed=False)["closed"] and "closed" not in bar.text
    assert bar.drag(edge=True)["edge"] and not bar.drag(edge=False)["edge"]
    assert bar.run("forge.glimpse", part=bar.part, route={"edge": False})["change"] == {}


def test_a_loop_that_repeats_its_first_point(rt, run):
    b = Bench(rt, run, BAR.replace("[largo, 0, 0]] mm", "[largo, 0, 0], [0, 0, 0]] mm"))
    assert b.route["closed"] and len(b.route["points"]) == 3
    b.drag(points=keep(3, p0={"keep": 0, "at": [0, 0, -5]}))
    assert "[[0, 0, -5], [largo/2, 0, 25], [largo, 0, 0]] mm closed" in b.text
    b = Bench(rt, run, BAR.replace("[largo, 0, 0]] mm", "[largo, 0, 0], [0, 0, 0]] mm"))
    assert not b.drag(closed=False)["closed"]


def test_it_says_where_it_is_tied(hose):
    a, mid, z = hose.route["points"]
    assert (a["kind"], a["piece"], a["part"], a["where"]) == ("on", "bomba", hose.ids["bomba"], "boca") and z["piece"] == "filtro"
    assert mid["kind"] == "point" and mid["at"] == [60, 0, 120]


def test_an_end_goes_to_another_face_and_back(hose, run):
    first = hose.text
    meta = hose.rt.project.document.geometries[hose.rt.project.document.parts[hose.ids["filtro"]].geometry]
    side = next(f for f in meta.faces if f.kind == "plane" and np.allclose(f.center, [20, 0, 20], atol=0.1))
    r = hose.drag(points=[{"keep": 0}, {"at": [80, 0, 130]}, {"at": [190, 0, 110]}, {"part": hose.ids["filtro"], "face": side.id}])
    assert r["points"][3]["piece"] == "filtro" and r["points"][3]["at"] == [140, 0, 20]
    # Sigue a la pieza a la que se acaba de enganchar
    run("parts.move", parts=[hose.ids["filtro"]], translate=[10, 0, 0])
    assert hose.route["points"][3]["at"] == [150, 0, 20]
    run("project.undo")
    run("project.undo")
    assert hose.text == first


def test_an_end_goes_where_it_is_dropped_on_a_face_split_by_another_step(hose, run):
    """La boca deja la cara de arriba en dos trozos con el mismo nombre, y en su centro está la propia boca."""
    first, filtro = hose.text, hose.ids["filtro"]
    meta = hose.rt.project.document.geometries[hose.rt.project.document.parts[filtro].geometry]
    top = max((f for f in meta.faces if f.kind == "plane" and abs(f.center[2] - 40) < 0.1), key=lambda f: f.area)
    drop = {"part": filtro, "face": top.id}
    assert "nombre propio" in hose.refused(points=[{"keep": 0}, {"keep": 1}, drop])  # Sin decir dónde, no se sabe cuál
    r = hose.drag(points=[{"keep": 0}, {"keep": 1}, drop | {"at": [13, -12, 40]}])
    assert "spot(filtro.c.end, [13, -12] mm)" in hose.text
    end = r["points"][2]
    assert (end["kind"], end["piece"], end["part"], end["where"], end["at"]) == ("on", "filtro", filtro, "c", [133, -12, 40])
    # Sigue a su pieza, y otro punto se mueve sin tocar este
    run("parts.move", parts=[filtro], translate=[10, 0, 0])
    assert hose.route["points"][2]["at"] == [143, -12, 40]
    assert hose.drag(points=[{"keep": 0}, {"keep": 1, "at": [70, 0, 130]}, {"keep": 2}])["points"][2]["at"] == [143, -12, 40]
    for _ in range(3):
        run("project.undo")
    assert hose.text == first


@pytest.mark.parametrize("y", [0, 5])
def test_a_hose_swallowing_a_spout_is_a_clash_wherever_it_comes_from(run, y):
    """Con y = 0 las dos paredes van casi pegadas: el núcleo exacto daba 0,004 mm³ y no se avisaba. La malla da unos 900 en los dos casos."""
    r = run("forge.create", source=HOSE.replace("[60, 0, 120]", f"[60, {y}, 120]").replace("filtro.boca.end]", "filtro.c.top]"))
    (clash,) = r["overlaps"]
    assert clash["pieces"] == ["filtro", "manguera"] and clash["volume_mm3"] == pytest.approx(905, rel=0.03)


@pytest.mark.parametrize(("site", "says"), [
    ("spot(filtro.c.top, [5, 0] mm)", "cae fuera"), ("spot(filtro.c.top, [30, 0] mm)", "cae fuera"),
    ("spot(filtro.boca.side, [0, 0] mm)", "no es una cara plana"), ("spot(filtro.c.top)", "en qué punto"), ("spot(filtro.c.top, [1, 2, 3] mm)", "dos medidas"),
])
def test_a_spot_that_cannot_be(rt, site, says):
    res = rt.bus.execute("forge.create", {"source": HOSE.replace("filtro.boca.end]", site + "]")}, actor="agent")
    text = str(res.error or res.result.get("failed"))
    assert says in text, text


def test_loose_ends_and_tied_again(hose, run):
    r = hose.drag(points=[{"at": hose.route["points"][0]["loose"]}, {"keep": 1}, {"keep": 2}])
    assert r["points"][0]["kind"] == "point" and "place manguera" not in hose.text
    r = hose.drag(points=[{"keep": 0}, {"keep": 1}, {"at": r["points"][2]["loose"]}])
    assert "place manguera at [0, 0, 0]" in hose.text and [p["kind"] for p in r["points"]] == ["point"] * 3
    # Aunque esté en otro sitio, al engancharla no se mueve lo demás
    run("forge.edit", part=hose.part, edits=[{"old": "place manguera at [0, 0, 0]", "new": "place manguera at [5, 0, 10] mm turn 20 deg"}])
    was = hose.route
    m = np.eye(4)
    t = np.radians(20)
    m[:2, :2], m[:3, 3] = [[np.cos(t), -np.sin(t)], [np.sin(t), np.cos(t)]], [5, 0, 10]
    top = next(f for f in hose.rt.project.document.geometries[hose.rt.project.document.parts[hose.ids["bomba"]].geometry].faces if f.kind == "plane" and np.allclose(f.center, [0, 0, 55], atol=0.1))
    r = hose.drag(points=[{"part": hose.ids["bomba"], "face": top.id}, {"keep": 1}, {"keep": 2}])
    assert "place manguera" not in hose.text and r["points"][0]["piece"] == "bomba"
    assert np.allclose(r["points"][1]["at"], (m @ [*was["points"][1]["at"], 1])[:3], atol=2e-3)


def test_what_cannot_be_moved_by_hand(rt, run, hose):
    loose = run("forge.create", source=BAR)["part"]
    face = next(iter(rt.project.document.geometries[rt.project.document.parts[loose].geometry].faces)).id
    assert "mismo conjunto" in hose.refused(points=[{"keep": 0}, {"part": loose, "face": face}])
    b = Bench(rt, run, BAR.replace("  s = add", "  let camino = [[0, 0, 0], [40, 0, 25], [80, 0, 0]] mm\n  s = add").replace("through [[0, 0, 0], [largo/2, 0, 25], [largo, 0, 0]] mm", "through camino"))
    assert b.route["locked"] == "formula" and "fórmula" in b.refused(points=[{"keep": 0}, {"keep": 1, "at": [40, 5, 25]}, {"keep": 2}])
    assert b.drag(edge=True)["edge"]
    plain = run("forge.create", source='forgedown 1\npart "Caja" {\n  c = add box [10, 10, 10] mm at [0, 0, 0]\n}')["part"]
    assert run("forge.routes", part=plain) == {"routes": []}
    res = rt.bus.execute("forge.glimpse", {"part": plain, "route": {"closed": True}}, actor="human")
    assert not res.ok and "recorrido" in res.error["message"]


def test_pulleys_and_stripes(rt, run):
    from pathlib import Path

    from agent3d.core.runtime import REPO

    here = Path(REPO) / "examples" / "forgedown"
    belt = Bench(rt, run, (here / "banda_poleas.forge").read_text(encoding="utf-8"), "banda")
    assert belt.route["locked"] == "around" and [p["kind"] for p in belt.route["points"]] == ["around", "around"]
    assert belt.drag(sizes={"wide": 8})["sizes"]["wide"]["value"] == [8]
    watch = Bench(rt, run, (here / "correa_reloj.forge").read_text(encoding="utf-8"), "franja")
    assert watch.route["locked"] == "along" and watch.route["points"] == [] and watch.drag(sizes={"d": 1})["sizes"]["d"]["value"] == [1]


def test_a_copy_inside_another_assembly(rt, run):
    source = """forgedown 1
assembly brazo {
  piece asa "Asa" { material petg
    s = add strand round d 6 mm through [[0, 0, 0], [30, 0, 20], [60, 0, 0]] mm }
  place asa at [0, 0, 0]
}
assembly "Dos brazos" {
  use uno = brazo
  use dos = brazo
  place uno at [0, 0, 0]
  place dos at [0, 40, 0] mm
}"""
    b = Bench(rt, run, source, "dos.asa")
    b.drag(points=keep(3, p1={"keep": 1, "at": [30, 5, 25]}))
    assert "[30, 5, 25]" in b.text
    b.part = b.ids["uno.asa"]
    assert b.route["points"][1]["at"] == [30, 5, 25]  # Es la misma pieza, dos veces


def test_crossing_another_piece_is_said_when_it_is_dropped(hose):
    got = hose.run("forge.glimpse", part=hose.part, route={"points": [{"keep": 0}, {"at": [60, 0, 60]}, {"at": [120, 0, 20]}, {"at": [180, 0, 60]}, {"keep": 2}]})
    res = hose.rt.bus.execute("forge.edit", {"part": hose.part, **got["change"]}, actor="human")
    assert res.ok and "se cortan" in res.result["overlaps"][0]["error"] and res.result["incomplete"], "se guarda y se marca, como cualquier choque al editar"
    assert next(iter(sets(hose.rt.project.document).values()))["pending"]["overlaps"]
    hose.run("project.undo")
    assert "pending" not in next(iter(sets(hose.rt.project.document).values()))
