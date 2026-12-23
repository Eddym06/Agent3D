from __future__ import annotations

import numpy as np
import pytest
from build123d import Box, Cylinder, Face, Pos
from scipy.spatial.transform import Rotation

from agent3d.core.models import Joint, Part, Pose


def fails(rt, name, **params) -> str:
    res = rt.bus.execute(name, params)
    assert not res.ok
    return res.error["code"]


@pytest.fixture
def scene(rt):
    """Crea un proyecto con formas sueltas: scene(a=Box(...), b=(Cylinder(...), Pose(...)))."""

    def build(**shapes):
        store = rt.project.geometry

        def fill(doc):
            for pid, item in shapes.items():
                shape, pose = item if isinstance(item, tuple) else (item, Pose())
                geo = store.add(shape, pid)
                doc.geometries[geo.id] = geo
                doc.parts[pid] = Part(id=pid, name=pid, geometry=geo.id, pose=pose, home=pose)

        rt.edit("escena", fill)
        return rt

    return build


def face(rt, pid, kind, normal=None, radius=None):
    doc = rt.project.document
    for f in doc.geometries[doc.parts[pid].geometry].faces:
        if f.kind == kind and (normal is None or np.allclose(f.normal, normal, atol=1e-6)) and (radius is None or abs(f.radius - radius) < 1e-6):
            return {"part": pid, "face": f.id}
    raise AssertionError("sin esa cara")


def pose(rt, pid):
    return rt.project.document.parts[pid].pose


def collide(rt, run, **params):
    job = run("parts.check_collisions", **params)
    info = rt.jobs.wait(job.id, 60)
    assert info.status == "done", info.error
    return info.result


# --- Mover ---


def test_mover_y_girar_en_un_solo_paso(scene, run):
    rt = scene(a=Box(10, 10, 10), b=(Box(10, 10, 10), Pose(position=(20, 0, 0))))
    r = run("parts.move", parts=["a", "b"], rotate_axis=[0, 0, 2], rotate_deg=90, pivot=[0, 0, 0], translate=[0, 0, 5])
    np.testing.assert_allclose(pose(rt, "b").position, [0, 20, 5], atol=1e-9)
    assert r["moved"] == 2 and r["bounds"]["max"][1] == pytest.approx(25)
    run("project.undo")
    assert pose(rt, "b").position == (20, 0, 0) and pose(rt, "a").position == (0, 0, 0)


def test_ejes_locales_y_pivote_por_defecto(scene, run):
    turned = Pose(position=(0, 0, 0), quat=tuple(Rotation.from_euler("z", 90, degrees=True).as_quat()))
    rt = scene(a=(Pos(5, 0, 0) * Box(10, 10, 10), turned))
    run("parts.move", parts=["a"], translate=[10, 0, 0], space="local")
    np.testing.assert_allclose(pose(rt, "a").position, [0, 10, 0], atol=1e-9)
    before = run("parts.inspect")["total"]["bounds"]
    run("parts.move", parts=["a"], rotate_axis=[1, 0, 0], rotate_deg=180)
    after = run("parts.inspect")["total"]["bounds"]
    np.testing.assert_allclose(before["min"], after["min"], atol=1e-5)


def test_poses_absolutas_y_errores(prensa, run):
    r = run("parts.move", poses={"p_rod": {"position": [1, 2, 3]}})
    assert pose(prensa, "p_rod").position == (1, 2, 3) and len(r["separated_joints"]) == 3
    assert fails(prensa, "parts.move", parts=["nada"]) == "part_not_found"
    assert fails(prensa, "parts.move", poses={"nada": {}}) == "part_not_found"
    assert fails(prensa, "parts.move", poses={}) == "nothing_given"
    assert fails(prensa, "parts.move") == "nothing_given"
    assert fails(prensa, "parts.move", parts=["p_rod"], rotate_deg=10) == "params_invalid"
    assert fails(prensa, "parts.move", parts=["p_rod"], rotate_deg=10, rotate_axis=[0, 0, 0]) == "axis_invalid"
    assert fails(prensa, "parts.move", parts=["p_rod"], poses={"p_rod": {}}) == "params_invalid"


def test_bloqueadas(prensa, run):
    run("parts.set_locked", parts=["p_rod"])
    assert fails(prensa, "parts.move", parts=["p_rod"], translate=[1, 0, 0]) == "part_locked"
    run("parts.set_locked", parts=["p_rod"], locked=False)
    run("parts.move", parts=["p_rod"], translate=[1, 0, 0])


# --- Encajar ---


def test_cara_con_cara(scene, run):
    rt = scene(base=Box(40, 40, 10), tapa=(Box(10, 10, 4), Pose(position=(7, 3, 50), quat=tuple(Rotation.from_euler("x", 25, degrees=True).as_quat()))))
    args = {"moving": face(rt, "tapa", "plane", (0, 0, -1)), "target": face(rt, "base", "plane", (0, 0, 1))}
    preview = run("parts.snap_preview", **args)
    assert pose(rt, "tapa").position[2] == 50
    r = run("parts.snap", **args)
    assert r["poses"] == preview["poses"] and r["rotated_deg"] == pytest.approx(25)
    b = run("parts.inspect", parts=["tapa"])["total"]["bounds"]
    assert b["min"][2] == pytest.approx(5, abs=1e-5) and b["max"][2] == pytest.approx(9, abs=1e-5)
    assert (b["min"][0] + b["max"][0]) / 2 == pytest.approx(7, abs=1e-5)  # No se desliza de lado.
    run("parts.snap", **args, center=True, offset=2)
    np.testing.assert_allclose(pose(rt, "tapa").position, [0, 0, 9], atol=1e-6)
    run("parts.snap", **args, flip=True)
    b = run("parts.inspect", parts=["tapa"])["total"]["bounds"]
    assert b["max"][2] == pytest.approx(5, abs=1e-5)


def test_eje_en_agujero_y_despues_apoyo(scene, run):
    rt = scene(base=Pos(12, 0, 0) * (Box(40, 40, 10) - Cylinder(3.2, 10)),
               eje=(Cylinder(3, 30), Pose(position=(-30, 8, 40), quat=tuple(Rotation.from_euler("y", 80, degrees=True).as_quat()))))
    r = run("parts.snap", moving=face(rt, "eje", "cylinder"), target=face(rt, "base", "cylinder"))
    assert r["diameters"]["difference"] == pytest.approx(0.4) and r["rotated_deg"] == pytest.approx(80, abs=1e-3)
    np.testing.assert_allclose(pose(rt, "eje").position[:2], [12, 0], atol=1e-6)
    r = run("parts.snap", moving=face(rt, "eje", "plane", (0, 0, -1)), target=face(rt, "base", "plane", (0, 0, -1)), flip=True)
    np.testing.assert_allclose(pose(rt, "eje").position, [12, 0, 10], atol=1e-6)  # Enrasado abajo y todavía en el eje.
    assert collide(rt, run)["overlaps"] == 0


def test_encajes_imposibles(prensa, scene, run):
    cyl, plane = face(prensa, "p_rod", "cylinder"), face(prensa, "p_base", "plane")
    assert fails(prensa, "parts.snap", moving=cyl, target=plane) == "snap_mismatch"
    assert fails(prensa, "parts.snap", moving=cyl, target=cyl) == "snap_same_part"
    assert fails(prensa, "parts.snap", moving={"part": "p_rod", "face": "f_no"}, target=plane) == "face_not_found"
    sphere = face(prensa, "p_knob_1", "sphere")
    assert fails(prensa, "parts.snap", moving=sphere, target=plane) == "snap_unsupported"


# --- Montaje ---


def test_volver_al_montaje(prensa, run):
    run("parts.move", parts=["p_rod", "p_base"], translate=[0, 0, 40])
    assert run("parts.reset_pose", parts=["p_rod"])["parts"] == ["p_rod"]
    assert run("parts.reset_pose")["moved"] == 1
    assert run("parts.reset_pose")["moved"] == 0
    assert all(p.pose == p.home for p in prensa.project.document.parts.values())


def test_fijar_montaje_lleva_las_juntas(scene, run):
    rt = scene(a=Box(10, 10, 10), b=Pos(0, 0, 10) * Box(10, 10, 10), c=Pos(0, 0, 30) * Box(5, 5, 5))
    rt.edit("junta", lambda d: d.joints.update(j=Joint(id="j", name="Giro", type="revolute", parent="a", child="b", origin=(0, 0, 5), axis=(1, 0, 0))))
    run("parts.move", parts=["a", "b"], rotate_axis=[0, 0, 1], rotate_deg=90, pivot=[0, 0, 0], translate=[3, 0, 0])
    assert run("parts.set_home")["changed"] == 2
    j = rt.project.document.joints["j"]
    np.testing.assert_allclose(j.origin, [3, 0, 5], atol=1e-9)
    np.testing.assert_allclose(j.axis, [0, 1, 0], atol=1e-9)
    run("parts.move", parts=["b"], translate=[0, 0, 9])
    assert fails(rt, "parts.set_home", parts=["b"]) == "joint_would_break"
    assert run("parts.reset_pose")["moved"] == 1


# --- Choques ---


def test_choque_contacto_y_libre(scene, run):
    rt = scene(a=Box(10, 10, 10), b=(Box(10, 10, 10.5), Pose(position=(0, 0, 9.25))), c=(Box(10, 10, 9), Pose(position=(10, 0, 0))),
               d=(Box(2, 2, 2), Pose(position=(50, 0, 0))), e=Pos(0, 0, -2) * Box(1, 1, 1))
    r = collide(rt, run)
    by = {frozenset((x["a"], x["b"])): x for x in r["pairs"]}
    ab = by[frozenset("ab")]
    assert ab["kind"] == "overlap" and ab["volume"] == pytest.approx(100, rel=1e-3) and ab["depth"] == pytest.approx(1, abs=0.01)
    assert by[frozenset("ac")]["kind"] == "contact"
    assert by[frozenset("ae")]["volume"] == pytest.approx(1, rel=1e-3)  # Una dentro de otra, sin que se crucen superficies.
    assert not any("d" in k for k in by)
    assert r["pairs"][0]["kind"] == "overlap"
    only = collide(rt, run, parts=["c"], contacts=False)
    assert only["pairs"] == [] and only["contacts"] >= 1
    failed = rt.jobs.wait(run("parts.check_collisions", parts=["x"]).id, 30)
    assert failed.status == "failed" and failed.error["code"] == "part_not_found"


def test_ajuste_exacto_no_es_choque(scene, run):
    hole = Cylinder(12, 20) - Cylinder(5, 20)
    rt = scene(casquillo=hole, eje=Cylinder(5, 40), giro=(Cylinder(5, 10), Pose(position=(0, 0, 60), quat=tuple(Rotation.from_euler("z", 7, degrees=True).as_quat()))))
    r = collide(rt, run, parts=["casquillo"])
    assert r["overlaps"] == 0 and r["contacts"] == 1
    run("parts.move", parts=["eje"], translate=[0.4, 0, 0])
    r = collide(rt, run, parts=["casquillo"])
    assert r["overlaps"] == 1 and 0.1 < r["pairs"][0]["depth"] <= 0.45


def test_superficie_abierta_ocultas_y_cancelar(scene, run):
    rt = scene(a=Box(10, 10, 10), hoja=(Face.make_rect(30, 30), Pose()))
    assert collide(rt, run)["pairs"][0]["kind"] == "touching_surface"
    run("parts.set_visible", parts=["hoja"], visible=False)
    assert collide(rt, run)["checked_pairs"] == 0
    assert collide(rt, run, include_hidden=True)["checked_pairs"] == 1


def test_choques_de_la_prensa(prensa, run):
    r = collide(prensa, run)
    print([(x["a_name"], x["b_name"], x["kind"], x["depth"], x["volume"]) for x in r["pairs"] if x["kind"] != "contact"])
    assert r["checked_parts"] == 14


# --- Profundidad de choque con penetración conocida ---


def drilled():
    """Bloque de 80×60×20 con cuatro agujeros pasantes; su cara superior está en z = 10."""
    body = Box(80, 60, 20)
    for x in (-25, 25):
        for y in (-15, 15):
            body -= Pos(x, y, 0) * Cylinder(5, 30)
    return body


def grid():
    body = Box(60, 60, 20)
    for x in range(-27, 28, 6):
        body -= Pos(x, 0, 0) * Box(3, 50, 30)
    return body


RAIL = Box(80, 60, 20) + Pos(0, 0, 13) * Box(80, 14, 6)
SLIDER = Box(40, 50, 20) - Pos(0, 0, -7) * Box(40, 14.4, 6.2)
TILT = tuple(Rotation.from_euler("xyz", (20, 30, 0), degrees=True).as_quat().tolist())


@pytest.mark.parametrize(("a", "b", "expected", "error"), [
    (drilled(), (Box(60, 40, 20), Pose(position=(0, 0, 12.5))), 7.5, 0.02),
    (drilled(), (Box(60, 40, 20), Pose(position=(0, 0, 19.8))), 0.2, 0.005),
    (RAIL, (SLIDER, Pose(position=(0, 0, 18.5))), 1.5, 0.01),
    (grid(), (Box(60, 60, 20), Pose(position=(0, 0, 12.5))), 7.5, 0.02),
    ((Box(20, 20, 20), Pose(quat=TILT)), (Pos(0, 0, 18) * Box(12, 12, 20), Pose(quat=TILT)), 2.0, 0.01),
    (Cylinder(10.1, 30), Cylinder(20, 20) - Cylinder(10, 20), 0.1, 0.02),
    ((Cylinder(10, 30), Pose(position=(0.4, 0, 0))), Cylinder(20, 20) - Cylinder(10, 20), 0.4, 0.03),
    (Box(30, 30, 30), Box(4, 6, 8), 4.0, 0.01),
    ((Pos(0, 0, 9) * Cylinder(3, 60), Pose()), Box(40, 40, 40), 6.0, 0.1),
], ids=["agujeros", "agujeros-poco", "riel", "rejilla", "girados", "eje-en-anillo", "eje-desplazado", "dentro", "atravesado"])
def test_profundidad_conocida(scene, run, a, b, expected, error):
    pair = collide(scene(a=a, b=b), run)["pairs"][0]
    assert pair["kind"] == "overlap" and pair["depth"] == pytest.approx(expected, abs=error)


def test_mandibula_hundida_en_la_base(prensa, run):
    """Lo que hay que subirla para sacarla es justo lo que se bajó, aunque tenga agujeros y guía."""
    jaw = next(p.id for p in prensa.project.document.parts.values() if p.name == "Mandíbula móvil")
    base = next(p.id for p in prensa.project.document.parts.values() if p.name == "Base")
    run("parts.move", parts=[jaw], translate=(0, 0, -7.5))
    pair = collide(prensa, run, parts=[jaw], against=[base])["pairs"][0]
    assert pair["kind"] == "overlap" and pair["depth"] == pytest.approx(7.5, abs=0.02)
