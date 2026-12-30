"""forge.try reparte sus casos entre los ayudantes: da lo mismo que hacerlos aquí, y si no llega a todos dice cómo seguir."""

import json

import pytest

from agent3d.plugins.forge import builders, margins

BOX = """forgedown 1
part "x" {
  material pla
  param a = 10 mm in 3..30
  param b = 20 mm in 15..40
  b1 = add box [a, b, a] at [0, 0, 0]
  r = round 2 mm edges b1.top
  must mass < 20 g
}"""


@pytest.fixture
def helped(monkeypatch):
    monkeypatch.setenv("AGENT3D_BUILDERS", "1")
    for name, value in (("COLD", 0.0), ("WARM", 0.0), ("MAX", 2)):
        monkeypatch.setattr(builders, name, value)
    monkeypatch.setattr(margins, "HEAVY", 0.01)
    away, real = [], builders.errands

    def spy(*args, **kwargs):
        got = real(*args, **kwargs)
        away.append(got is not None)
        return got

    monkeypatch.setattr(builders, "errands", spy)
    yield away
    if builders.HELPERS is not None:
        builders.HELPERS.clear()


def test_helpers_say_the_same(run, helped, monkeypatch):
    shared = run("forge.try", source=BOX, count=16)
    assert helped == [True] and shared["tried"] == 16
    assert shared["failed"] and shared["rules_broken"], "hay de las dos clases: la que no se construye y la que pesa de más"
    monkeypatch.setenv("AGENT3D_BUILDERS", "0")
    assert json.dumps(run("forge.try", source=BOX, count=16)) == json.dumps(shared)


def test_a_helper_that_fails_leaves_its_case_to_us(run, helped, monkeypatch):
    monkeypatch.setattr(builders, "errands", lambda target, items, *a, **k: (x for x in [(i, None) for i in range(len(items))]))
    out = run("forge.try", source=BOX, count=8)
    assert out["tried"] == 8 and out["failed"]


def test_it_goes_on_where_it_stopped(rt, run, monkeypatch):
    monkeypatch.setenv("AGENT3D_BUILDERS", "0")
    whole = run("forge.try", source=BOX, count=10)
    parts = [run("forge.try", source=BOX, count=10, skip=k) for k in (0, 6)]
    assert parts[1]["tried"] == 4 and parts[0]["failed"] == whole["failed"]
    assert all(x in whole["failed"] for x in parts[1]["failed"])
    assert rt.bus.execute("forge.try", {"source": BOX, "count": 5, "skip": 5}).error["code"] == "nothing_left"

    monkeypatch.setattr(margins, "SECONDS", 0.0)
    short = run("forge.try", source=BOX, count=10)
    assert short["tried"] == 1 and "skip = 1." in short["note"]
