from __future__ import annotations

import numpy as np
import pytest

from agent3d.core.models import Pose


def fails(rt, name, **params) -> str:
    res = rt.bus.execute(name, params)
    assert not res.ok
    return res.error["code"]


def test_visibilidad(prensa, run):
    parts = prensa.project.document.parts
    run("view.select", parts=["p_base", "p_rod"])
    run("parts.set_visible", parts=["p_base"], visible=False)
    assert not prensa.project.document.parts["p_base"].visible and parts["p_base"].visible
    assert prensa.project.session.selection.parts == ["p_rod"]
    assert run("parts.isolate", groups=["g_husillo"]) == {"visible": 4, "hidden": 10}
    assert run("parts.show_all") == {"shown": 10}
    assert fails(prensa, "parts.isolate") == "nothing_given"
    assert fails(prensa, "parts.isolate", groups=["g_x"]) == "group_not_found"


def test_nombre_material_y_color(prensa, run):
    assert run("parts.rename", part="p_rod", name=" Base ")["name"] == "Base (2)"
    run("parts.set_color", parts=["p_rod"], color="#ABCDEF")
    run("parts.set_density", parts=["p_rod"], density=500)
    run("parts.set_material", parts=["p_rod"], material="brass")
    rod = prensa.project.document.parts["p_rod"]
    assert (rod.material, rod.color, rod.density) == ("brass", None, None)
    assert fails(prensa, "parts.set_material", parts=["p_rod"], material="queso") == "material_not_found"
    assert fails(prensa, "parts.set_color", parts=["p_rod"], color="rojo") == "params_invalid"
    run("parts.set_color", parts=["p_rod"], color=None)
    run("parts.set_finish", parts=["p_rod"], finish="mirror")
    rod = prensa.project.document.parts["p_rod"]
    assert (rod.finish, rod.material, rod.color) == ("mirror", "brass", None)
    assert fails(prensa, "parts.set_finish", parts=["p_rod"], finish="espejo") == "params_invalid"
    assert fails(prensa, "parts.set_finish", parts=["p_no"], finish="gloss") == "part_not_found"
    run("project.undo")
    assert prensa.project.document.parts["p_rod"].finish is None


def test_medir(prensa, run):
    r = run("parts.inspect", parts=["p_rod"])
    # Cilindro de 5,9 × 80 mm de inoxidable.
    volume = np.pi * 2.95**2 * 80
    assert r["parts"][0]["volume"] == pytest.approx(volume, rel=1e-4)
    assert r["total"]["mass"] == pytest.approx(volume * 7930e-9, rel=1e-4)
    assert r["total"]["size"] == pytest.approx([5.9, 80, 5.9], abs=0.05)
    whole = run("parts.inspect")
    assert whole["total"]["count"] == 14 and whole["without_mass"] == []


def test_eliminar_arrastra_dependencias(prensa, run):
    run("annotations.add", text="hola", anchor={"part": "p_rod"})
    run("view.select", parts=["p_rod", "p_base"])
    r = run("parts.delete", parts=["p_rod"])
    assert r == {"deleted": 1, "joints": 3, "annotations": 1, "steps": 1}
    assert prensa.project.session.selection.parts == ["p_base"]
    run("project.undo")
    assert len(prensa.project.document.joints) == 13 and len(prensa.project.document.steps) == 12


def test_posar_todo_conserva_el_encaje(prensa, run):
    doc = prensa.project.document
    before = np.subtract(doc.joints["j_jaw"].origin, doc.parts["p_moving"].home.position)

    def lift(d):
        for p in d.parts.values():
            p.pose = p.home = Pose(position=(p.pose.position[0], p.pose.position[1], p.pose.position[2] + 25), quat=p.pose.quat)
        for j in d.joints.values():
            j.origin = (j.origin[0], j.origin[1], j.origin[2] + 25)

    prensa.edit("subir", lift)
    assert run("parts.drop_to_plane", center=True)["moved"] == 14
    doc = prensa.project.document
    assert run("parts.inspect")["total"]["bounds"]["min"][2] == pytest.approx(0, abs=1e-4)
    np.testing.assert_allclose(np.subtract(doc.joints["j_jaw"].origin, doc.parts["p_moving"].home.position), before, atol=1e-9)
    assert all(p.pose == p.home for p in doc.parts.values())
    assert run("parts.drop_to_plane")["moved"] == 0


def test_posar_una_no_cambia_su_montaje(prensa, run):
    run("parts.drop_to_plane", parts=["p_rod", "p_plate_f"], each=True)
    doc = prensa.project.document
    for pid in ("p_rod", "p_plate_f"):
        assert run("parts.inspect", parts=[pid])["total"]["bounds"]["min"][2] == pytest.approx(0, abs=1e-4)
        assert doc.parts[pid].pose != doc.parts[pid].home


def test_grupos(prensa, run):
    gid = run("groups.create", name="Tornillería", parts=["p_screw_1", "p_screw_2"], parent="g_cuerpo")["id"]
    doc = prensa.project.document
    assert doc.groups[gid].parent == "g_cuerpo" and doc.parts["p_screw_1"].parent == gid
    assert run("parts.isolate", groups=["g_cuerpo"])["visible"] == 8
    run("groups.rename", group=gid, name="Tornillos")
    assert fails(prensa, "groups.move", groups=["g_cuerpo"], parent=gid) == "document_invalid"
    assert run("groups.dissolve", group=gid) == {"released": 2}
    assert prensa.project.document.parts["p_screw_1"].parent == "g_cuerpo"


def test_vistas(prensa, run):
    top = run("view.look", view="top", projection="orthographic")
    assert top["position"][2] > 200 and top["projection"] == "orthographic"
    near = run("view.look", view="front", parts=["p_knob_1"])
    assert np.linalg.norm(np.subtract(near["position"], near["target"])) < 100
    assert near["target"][1] == pytest.approx(40, abs=5)
    assert prensa.project.session.camera.target == tuple(near["target"])


def test_seccion(prensa, run):
    s = run("view.section", axis="y")
    assert s["enabled"] and tuple(s["normal"]) == (0, 1, 0) and s["offset"] == pytest.approx(0, abs=0.1)
    s = run("view.section", axis="z", offset=30, flip=True)
    assert s["normal"][2] == -1 and s["offset"] == -30
    assert not run("view.section", enabled=False)["enabled"]
    assert fails(prensa, "view.section", normal=(0, 0, 0)) == "normal_invalid"
    assert fails(prensa, "view.set", environment="playa") == "params_invalid"


def test_seleccion_de_caras(prensa, run):
    doc = prensa.project.document
    f = [{"part": "p_rod", "face": x.id} for x in doc.geometries[doc.parts["p_rod"].geometry].faces]
    assert len(run("view.select", faces=[f[0], f[0]])["faces"]) == 1
    assert len(run("view.select", faces=f[:2], op="toggle")["faces"]) == 1
    assert run("view.select") == {"parts": [], "faces": []}


def test_round_stretches_tell_the_shank_from_the_head(prensa, run):
    """El husillo mide 20 por la cabeza, pero lo que entra en la mandíbula es de 12."""
    rows = {r["id"]: r.get("round", []) for r in run("parts.inspect")["parts"]}
    shafts = [r for r in rows["p_spindle"] if r["kind"] == "shaft"]
    assert shafts[0]["diameter"] == 12 and shafts[0]["length"] == pytest.approx(78) and 20 in [r["diameter"] for r in shafts]
    assert [(r["kind"], r["diameter"]) for r in rows["p_moving"]] == [("hole", 12.2)], "sin contar los redondeos"
    assert {r["diameter"] for r in rows["p_spindle"] if r["kind"] == "hole"} == {6}
