"""Las piezas hechas en otros procesos son las mismas que hechas aquí, con los mismos nombres y los mismos errores."""

import numpy as np
import pytest

from agent3d.core.errors import A3DError
from agent3d.core.geometry import GeometryStore
from agent3d.plugins.forge import builders, engine


def design(count=14, spoil=()):
    out = ['forgedown 1\ncomponent pata(l: 5 mm) {\n  c = add cylinder d 6 mm h l at [0, 0, 0]\n}\nassembly "Muchas" {\n  material petg\n  param alto = 8 mm\n']
    for i in range(count):
        out.append(f"""  piece p{i} "Pieza {i}" {{
    param ancho = {30 + i} mm
    b = add box [ancho, 30 mm, alto] at [0, 0, 0]
    r = round {40 if i in spoil else 2} mm edges b.top
    h = hole M4 on b.top at [[-6, 0], [6, 0]] mm
    u = pata l 6 mm on b.top at [0, 8] mm
    must ancho > 5 mm "que quepa"
  }}
""")
    out += [f"  place p{i} at [{i % 20 * 100}, {i // 20 * 50}, 0] mm\n" for i in range(count)]
    return "".join(out) + "}"


def seen(result):
    return [(p.name, p.label, p.settings, p.steps, p.checks, p.notes, p.params, round(p.body.volume, 6),
             sorted((sorted(r.names), len(r.faces), [round(c, 6) + 0.0 for c in r.center]) for r in p.body.roots)) for p in result.pieces]


@pytest.fixture
def eager(monkeypatch):
    """Que reparta aunque haya poco trabajo, y diga cuántas hizo cada reparto."""
    monkeypatch.setenv("AGENT3D_BUILDERS", "1")
    monkeypatch.setattr(builders, "COLD", 0.0)
    monkeypatch.setattr(builders, "WARM", 0.0)
    monkeypatch.setattr(builders, "MAX", 2)
    crews, share = [], builders.share

    def spy(*args):
        crews.append(share(*args))
        return crews[-1]

    monkeypatch.setattr(builders, "share", spy)
    yield crews
    if builders.HELPERS is not None:
        builders.HELPERS.clear()


def alone(monkeypatch, source):
    with monkeypatch.context() as m:
        m.setenv("AGENT3D_BUILDERS", "0")
        return engine.make(source, cache=engine.Cache())


def test_shared_pieces_are_the_same(monkeypatch, eager):
    source = design(60)
    expected = alone(monkeypatch, source)
    for _ in range(3):  # La primera vez puede acabar antes de que arranquen
        cache = engine.Cache()
        out = engine.make(source, cache=cache)
        assert seen(out) == seen(expected) and out.reused == expected.reused
    assert sum(c.made for c in eager if c) > 0, "nadie ayudó"
    # Cada forma llega medida, y medirla aquí da lo mismo
    name = next(p.name for p in out.pieces if "_a3d_ready" in p.body.shape.__dict__)
    a, b = (GeometryStore().add(next(p for p in r.pieces if p.name == name).body.shape) for r in (out, expected))
    assert a.volume == pytest.approx(b.volume, rel=1e-9) and a.area == pytest.approx(b.area, rel=1e-9) and a.triangles == b.triangles
    assert [(f.id, f.kind) for f in a.faces] == [(f.id, f.kind) for f in b.faces]
    # Con todo hecho no se encarga nada
    assert engine.make(source, cache=cache).reused > 0 and eager[-1] is None


def test_shared_pieces_fail_the_same(monkeypatch, eager):
    source = design(spoil=(3, 9))
    with pytest.raises(A3DError) as here:
        alone(monkeypatch, source)
    for _ in range(2):
        with pytest.raises(A3DError) as there:
            engine.make(source, cache=engine.Cache())
        assert str(there.value) == str(here.value) and there.value.details == here.value.details


def test_a_lost_helper_is_not_missed(monkeypatch, eager):
    """Si lo de un ayudante no llega, se hace aquí."""
    source = design()
    expected = alone(monkeypatch, source)
    monkeypatch.setattr(builders, "unpack", lambda got: 1 / 0)
    assert seen(engine.make(source, cache=engine.Cache())) == seen(expected)


def test_little_work_stays_here(monkeypatch):
    monkeypatch.setattr(builders, "HELPERS", None)
    engine.make(design(3), cache=engine.Cache())
    assert builders.HELPERS is None


SCULPTED = """forgedown 1
assembly "Dos bolas" {
  piece base "Base" { b = add box [80, 40, 4] mm at [0, 0, 0] }
  piece una "Una" { c = blob sphere d 20 mm at [0, 0, 0]
    d = blob sphere d 14 mm at [0, 0, 11 mm] soft 3 mm }
  piece otra "Otra" { c = blob sphere d 18 mm at [0, 0, 0]
    h = cut cylinder d 4 mm h 40 mm at [0, 0, -20 mm] }
  place base at [0, 0, 0]
  place una at [-20, 0, 20] mm
  place otra at [20, 0, 20] mm
}"""


def test_sculpted_pieces_travel_whole(monkeypatch, eager, tmp_path):
    """Una pieza de malla vuelve de otro proceso, y del disco, triángulo a triángulo igual."""
    from agent3d.core.shelf import Shelf
    from agent3d.plugins.forge.ops import sculpt

    expected = alone(monkeypatch, SCULPTED)
    arrays = {p.name: p.body.shape.arrays for p in expected.pieces if p.body.mesh}
    assert set(arrays) == {"una", "otra"}

    def check(out):
        assert seen(out) == seen(expected)
        for p in out.pieces:
            if p.body.mesh:
                assert all(np.array_equal(a, b) for a, b in zip(p.body.shape.arrays, arrays[p.name], strict=True))

    shelf = Shelf(tmp_path / "f.db")
    for _ in range(2):
        cache = engine.Cache()
        cache.shelf = shelf
        sculpt._MADE.clear()
        check(engine.make(SCULPTED, cache=cache))
        shelf.flush()
    shelf.close()
