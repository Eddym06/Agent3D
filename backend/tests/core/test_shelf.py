"""Lo guardado en disco se recupera igual, tiene límite y nunca estorba si está roto."""

import sqlite3

import pytest
from build123d import Cone, Pos, Sphere, Torus

from agent3d.core.runtime import Runtime
from agent3d.core.shelf import Shelf


def test_what_is_kept_comes_back_in_another_session(tmp_path):
    one = Shelf(tmp_path / "a.db")
    for i in range(300):
        one.put(f"n{i}", bytes([i % 256]) * i)
    assert one.get("n7") == b"\7" * 7, "se puede leer antes de que esté escrito"
    one.close()
    two = Shelf(tmp_path / "a.db")
    assert two.get("n299") == bytes([43]) * 299 and two.get("otra") is None and "n3" in two and "no" not in two
    assert two.known(["n1", "x", "n299"]) == {"n1", "n299"}
    two.close()


def test_the_least_used_goes_first(tmp_path):
    shelf = Shelf(tmp_path / "a.db", limit=10_000)
    for i in range(30):
        shelf.put(f"n{i}", bytes(1000))
        shelf.flush()
    assert shelf.get("n29") and shelf.get("n0") is None
    assert shelf._open().execute("SELECT TOTAL(size) FROM kept").fetchone()[0] <= 10_000
    shelf.put("enorme", bytes(9000))
    assert "enorme" not in shelf, "algo que se lo lleva todo no se guarda"
    shelf.close()


@pytest.mark.parametrize("how", ["basura", "vacío", "dato cambiado"])
def test_a_broken_file_is_ignored(tmp_path, how):
    file = tmp_path / "a.db"
    shelf = Shelf(file)
    shelf.put("a", b"hola")
    shelf.close()
    if how == "dato cambiado":
        with sqlite3.connect(file) as db:
            db.execute("UPDATE kept SET data = ?", (b"otra cosa",))
        db.close()
    else:
        file.write_bytes(b"nada que ver" * 900 if how == "basura" else b"")
    shelf = Shelf(file)
    assert shelf.get("a") is None
    shelf.put("b", b"nuevo")
    shelf.flush()
    if shelf.get("b") is None:  # Al ver que está rota la tira; la siguiente ya entra
        shelf.put("b", b"nuevo")
    shelf.close()
    again = Shelf(file)
    assert again.get("b") == b"nuevo"
    again.close()


def test_a_project_opens_the_same_from_the_shelf(tmp_path):
    rt = Runtime(tmp_path)
    parts = [Cone(5, 2, 9 + i) - Sphere(2 + i / 10) + Pos(0, 0, 12) * Torus(6, 1) for i in range(9)]

    def fill(doc):
        from agent3d.core.models import Part

        for i, x in enumerate(parts):
            g = rt.project.geometry.add(x, f"g{i}")
            doc.geometries[g.id] = g
            doc.parts[f"p_{i:08x}"] = Part(id=f"p_{i:08x}", name=f"P{i}", geometry=g.id)

    rt.edit("poner", fill)
    path = str(tmp_path / "proyectos" / "x.a3d")
    assert rt.bus.execute("project.save", {"path": path}).ok
    rt.shelf.close()

    def opened(shelf):
        rt.shelf = shelf
        out = rt.bus.execute("project.open", {"path": path, "discard": True})
        assert out.ok, out.error
        store, doc = rt.project.geometry, rt.project.document
        return {g: (m.model_dump(), store.mesh(g).positions.shape, store.mesh(g).faces, round(store.shape(g).volume, 6), [f.geom_type for f in store.shape(g).faces()]) for g, m in doc.geometries.items()}

    slow, fast = opened(None), opened(Shelf(tmp_path / "cache" / "formas.db"))
    assert slow.keys() == fast.keys()
    for g, a in slow.items():
        b = fast[g]
        assert [(f["id"], f["kind"]) for f in a[0]["faces"]] == [(f["id"], f["kind"]) for f in b[0]["faces"]]
        assert a[0]["volume"] == pytest.approx(b[0]["volume"], rel=1e-6) and a[3] == pytest.approx(b[3], rel=1e-6) and a[4] == b[4]
        assert [f[0] for f in a[2]] == [f[0] for f in b[2]]
    rt.close()
