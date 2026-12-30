"""Muchas copias: juntarlas sin booleanas da lo mismo, con las mismas caras y nombres, y dos piezas iguales se hacen una vez."""

from __future__ import annotations

import pytest

from agent3d.plugins.forge import engine

PLATE = "b = add box [80, 60, 8] mm at [0, 0, 0]\n"


def told(body):
    """Todo lo que se puede preguntar de un cuerpo: volumen, área y, de cada nombre, cuántas caras, dónde y de qué área."""
    return round(body.volume, 6), round(body.shape.area, 5), len(body.shape.faces()), len(body.shape.solids()), sorted(
        (tuple(sorted(r.names)), len(r.faces), tuple(round(c, 4) + 0.0 for c in r.center), round(sum(f.area for f in r.faces), 5)) for r in body.roots)


@pytest.mark.parametrize("steps", [
    PLATE + "h = hole M4 on b.top at grid([5, 4], [12 mm, 11 mm])",
    PLATE + "h = hole M4 counterbore on b.top at ring(20 mm, 8)\nr = round 0.4 mm edges h.side & b.bottom",
    PLATE + "p = add cylinder d 5 mm h 10 mm on b.top at grid([4, 3], [12 mm, 11 mm])\nr = round 0.5 mm edges p.end",
    PLATE + "p = cut slot length 14 mm width 5 mm on b.top at row([-20 mm, 0], [20 mm, 0], 5)",  # Se pisan: van una a una, como siempre
    PLATE + "p = cut cylinder d 6 mm on b.top at [[-20, 0], [-14, 0], [20, 0]] mm",  # Dos se rozan
    PLATE + "p = cut gear module 1 mm teeth 20 h 4 mm on b.top at [[-20, 0], [20, 0]] mm",
])
def test_gathered_copies_are_the_same_as_added_one_by_one(steps, monkeypatch):
    make = lambda: told(engine.make(f'forgedown 1\npart "P" {{\n{steps}\n}}', cache=engine.Cache()).body)  # noqa: E731
    fast = make()
    monkeypatch.setattr(engine, "gather", lambda _: None)
    assert make() == fast


def design(names, high="8 mm"):
    pieces = "\n".join(f'  piece {n} "Pieza {n}" {{\n    b = add box [80, 60, {high if n == "c" else "8 mm"}] at [0, 0, 0]\n    h = hole M4 on b.top at grid([5, 4], [12 mm, 11 mm])\n  }}' for n in names)
    return "forgedown 1\nassembly \"G\" {\n  material petg\n" + pieces.replace("[80, 60, ", "[80 mm, 60 mm, ") + "\n" + "\n".join(f"  place {n} at [{i * 90}, 0, 0] mm" for i, n in enumerate(names)) + "\n}"


def test_two_equal_pieces_are_made_once_and_keep_their_own_names(rt, run, monkeypatch):
    calls, real = [], engine.combine
    monkeypatch.setattr(engine, "combine", lambda *a, **k: calls.append(1) or real(*a, **k))
    monkeypatch.setattr(engine, "CACHE", engine.Cache())
    monkeypatch.setenv("AGENT3D_BUILDERS", "0")
    parts = [rt.project.document.parts[p] for p in run("forge.create", source=design("abcdef"))["parts"]]
    assert len(calls) == 1, "un solo corte para las seis"
    assert [p.name for p in parts] == [f"Pieza {n}" for n in "abcdef"] and len({p.geometry for p in parts}) == 1
    run("forge.edit", part=parts[0].id, source=design("abcdef", "9 mm"))
    kinds = [rt.project.document.parts[p.id].geometry for p in parts]
    assert len(calls) == 2 and len(set(kinds)) == 2 and kinds.count(kinds[2]) == 1, "cambiar una no toca a las demás"
