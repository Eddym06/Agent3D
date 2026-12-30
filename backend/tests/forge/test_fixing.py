"""Reparar: la búsqueda sola, con cuentas de juguete, y un diseño de verdad en su copia."""

from __future__ import annotations

import pytest

from agent3d.plugins.fea import tools
from agent3d.plugins.forge.fixing import Hunt, Seen, dial


def hunt(rules, *params):
    """`rules`: nombre → función que da cuánto falta (0 o menos = cumple)."""
    dials = {d.name: d for d in map(dial, params)}
    seen: list[dict] = []

    def measure(point, keys):
        seen.append(point)
        now = {k: point.get(k, d.now) for k, d in dials.items()}
        return {k: Seen(rules[k](now) <= 0, max(rules[k](now), 0)) for k in keys}

    bad = [k for k, f in rules.items() if f({n: d.now for n, d in dials.items()}) > 0]
    return Hunt(dials, bad, [k for k in rules if k not in bad], measure), seen


def par(name, value, low, high, unit="mm"):
    return {"name": name, "value": value, "min": low, "max": high, "unit": unit}


def test_steps_are_round_and_keep_both_ends():
    d = dial(par("e", 3.07, 2, 8))
    up, down = d.sides
    assert up[0] == 3.1 and up[-1] == 8 and down[0] == 3.05 and down[-1] == 2
    assert dial(par("n", 4, 2, 9, "")).sides == [[5, 6, 7, 8, 9], [3, 2]]
    assert dial({"name": "f", "value": 3, "min": 1, "max": 5, "unit": "mm", "formula": True}) is None


def test_the_smallest_change_of_one_measure_with_few_trials():
    """Falta rigidez (e³·b): crecer el espesor sale más corto que el ancho, y la longitud no sirve."""
    h, seen = hunt({"rígida": lambda x: 1 - x["e"] ** 3 * x["b"] / 2000, "ligera": lambda x: x["e"] * x["b"] / 200 - 1},
                   par("b", 20, 10, 40), par("e", 4, 2, 10), par("color", 1, 0, 5))
    best = h.run()[0]
    assert best == {"e": pytest.approx(4.65)}, "la raíz cúbica de 100 es 4,642"
    assert len(seen) < 45
    assert "falla igual" in h.moves["color"][0]


def test_two_measures_when_one_is_not_enough():
    h, _ = hunt({"suma": lambda x: (15 - x["a"] - x["b"]) / 15}, par("a", 2, 0, 9), par("b", 2, 0, 9))
    best = h.run()[0]
    assert set(best) == {"a", "b"} and 15 <= sum(best.values()) < 15.3


def test_what_already_passed_is_not_broken():
    h, _ = hunt({"fuerte": lambda x: (6 - x["e"]) / 6, "cabe": lambda x: x["e"] - 5}, par("e", 4, 2, 10))
    assert h.run() == []


BRACKET = """forgedown 1
part "Escuadra" {
  material petg
  param ancho = 30 mm in 20..60 "Ancho"
  param grueso = 4 mm in 2..12 "Grueso"
  placa = add box [ancho, 50 mm, grueso] at [0, 0, 0]
  must mass > 11.43 g "que pese"
  must size.x < 35 mm "que quepa"
}"""


@pytest.fixture
def fix(rt, run):
    def _fix(**params):
        info = rt.jobs.wait(run("forge.fix", **params).id, 170)
        assert info.status == "done", info.error
        return info.result

    return _fix


def test_a_real_design_is_fixed_in_one_undoable_step(rt, run, fix):
    pid = run("forge.create", source=BRACKET)["part"]
    before = rt.project.revision
    out = fix(apply=False)
    assert out["status"] == "fixed" and not out["applied"] and rt.project.revision == before
    out = fix()
    # 30 × 50 × 6 mm de PETG (1,27) son 11,43 g justos y no basta: el siguiente escalón es 6,1
    assert out["params"] == {"grueso": pytest.approx(6.1)} and out["applied"] and rt.project.revision == before + 1
    read = run("forge.read", part=pid)
    assert all(c["ok"] for c in read["checks"]) and "param grueso = 6.1 mm in 2..12" in read["source"]
    assert fix()["status"] == "nothing"
    run("project.undo")
    assert "param grueso = 4 mm" in run("forge.read", part=pid)["source"]
    out = fix(only=["ancho"])
    assert out["status"] == "not_found" and not out["applied"] and "estropea" in " ".join(out["moves"]["ancho"])


def test_strength_is_confirmed_with_the_real_calculation(rt, run, fix):
    """Una ménsula de 60 × 20 con 60 N en la punta: σ = 6·F·L/(b·h²) → con 4 mm, 67 MPa. El grueso que pide factor 2 sale de la misma cuenta."""
    if not all(tools.find(rt.home, n) for n in ("gmsh", "ccx")):
        pytest.skip("Faltan Gmsh o CalculiX")
    pid = run("forge.create", source='forgedown 1\npart "M" {\n  material petg\n  param grueso = 4 mm in 3..14 "Grueso"\n  b = add box [60 mm, 20 mm, grueso] at [0, 0, 0]\n}')["part"]
    faces = run("forge.read", part=pid, faces=True)["face_ids"]
    study = run("fea.create_study", part=pid)["id"]
    ends = {f.id: f.center[0] for f in rt.project.document.geometries[rt.project.document.parts[pid].geometry].faces if abs(f.center[0]) > 29}
    run("fea.set_fixture", study=study, faces=[min(ends, key=ends.get)])
    run("fea.set_load", study=study, kind="force", faces=[max(ends, key=ends.get)], value=60, direction="-z")
    run("checks.add", rule={"kind": "strength", "study": study, "min_factor": 2})
    out = fix(minutes=2.5)
    assert out["status"] == "fixed", out
    limit = rt.project.document.materials["petg"].yield_strength
    ideal = (6 * 60 * 60 / 20 / (limit / 2)) ** 0.5
    assert faces and ideal * 0.85 < out["params"]["grueso"] < ideal * 1.25
    assert "borrador" not in out["after"][0]["after"]


def test_a_clash_on_the_way_is_fixed(rt, run, fix):
    """Un brazo que al girar se lleva por delante un poste: hay que acortarlo hasta que pase."""
    run("forge.create", source="""forgedown 1
assembly "Brazo" {
  material petg
  param largo = 50 mm in 20..60 "Largo del brazo"
  piece base "Base" {
    suelo = add box [140, 140, 4] mm at [0, 0, -4] mm
    eje = add cylinder d 6 mm h 10 mm at [0, 0, 0]
    poste = add cylinder d 8 mm h 10 mm at [0, 45, 0] mm
  }
  piece brazo "Brazo" {
    b = add box [largo, 8 mm, 4 mm] at [largo/2 - 6 mm, 0, 2 mm]
    paso = cut cylinder d 6.6 mm h 10 mm at [0, 0, 0]
  }
  place base at [0, 0, 0]
  place brazo at [0, 0, 0]
  joint giro = revolute base brazo on base.eje.side limits 0 deg to 180 deg
  clear barrido = time 5 s
}""")
    out = fix(minutes=2.5)
    assert out["status"] == "fixed", out
    tip = out["params"]["largo"] - 6
    assert (tip**2 + 4**2) ** 0.5 <= 41 and tip > 39.5, "la esquina de la punta pasa rozando el poste, sin acortar de más"


def test_the_copy_waits_for_the_next_job_and_does_not_remember_the_last_design(rt, run, monkeypatch):
    """Abrir otro Agent3D son segundos: el segundo arreglo usa el que ya estaba abierto, con el proyecto de ahora."""
    from agent3d.core import memory
    from agent3d.plugins.team import bench as benches

    monkeypatch.setattr(memory, "free", lambda: 8.0)
    text = 'forgedown 1\npart "P" {{\n  material petg\n  param alto = {} mm in 4..12 "Alto"\n  b = add box [60 mm, 40 mm, alto] at [0, 0, 0]\n  must mass < 20 g\n}}'
    part = run("forge.create", source=text.format(8))["part"]
    look = lambda: rt.jobs.wait(run("forge.fix", part=part, apply=False).id, 90).result  # noqa: E731
    first = look()
    waiting = benches.ready(rt).bench
    pid = waiting.proc.pid
    assert first["status"] == "fixed" and look()["params"] == first["params"]
    run("forge.edit", part=part, source=text.format(12))
    again = look()
    assert again["after"][0]["before"] != first["after"][0]["before"], "lee el diseño de ahora"
    assert benches.ready(rt).bench.proc.pid == pid
    monkeypatch.setattr(memory, "free", lambda: 1.0)
    look()
    assert benches.ready(rt).bench is None and waiting.proc is None, "sin memoria de sobra no se queda esperando"
