"""Verificación geométrica: lo que encuentra, dónde lo señala y con qué precisión."""

from __future__ import annotations

import math

import numpy as np
import pytest
from build123d import Box, Cylinder, Polyline, Pos, Rot, extrude, make_face

from agent3d.core.geometry import MeshData
from agent3d.core.models import Joint, Part, Pose
from agent3d.plugins.verify.walls import thin_walls, walls_of


@pytest.fixture
def add(rt):
    def _add(pid, shape, pos=(0, 0, 0), quat=(0, 0, 0, 1), material="steel", name=None):
        geo = rt.project.geometry.add(shape, pid)

        def put(doc):
            doc.geometries[geo.id] = geo
            pose = Pose(position=pos, quat=quat)
            doc.parts[pid] = Part(id=pid, name=name or pid, geometry=geo.id, material=material, pose=pose, home=pose)

        rt.edit("Añadir", put)
        return geo

    return _add


@pytest.fixture
def verify(rt, run):
    def _verify(**params):
        info = rt.jobs.wait(run("verify.run", **params).id, 120)
        assert info.status == "done", info.error
        return info.result

    return _verify


def test_shaft_clearance_is_exact_and_placed(rt, add, verify):
    """Un eje de Ø10 en un agujero de Ø10,3, girados: 0,15 mm por lado, exactos, y el punto está en la pared del agujero."""
    s = math.sin(math.radians(20))
    quat = (s, 0, 0, math.cos(math.radians(20)))
    add("p_buje", Box(30, 30, 20) - Cylinder(5.15, 30), pos=(5, 6, 7), quat=quat)
    add("p_eje", Cylinder(5, 60), pos=(5, 6, 7), quat=quat)
    r = verify(min_clearance=0.2)
    (f,) = r["findings"]
    assert f["kind"] == "clearance" and f["value"] == pytest.approx(0.15, abs=1e-6) and f["accuracy"] == 0
    axis = np.array([0, -math.sin(math.radians(40)), math.cos(math.radians(40))])
    arm = np.array(f["point"]) - [5, 6, 7]
    assert np.linalg.norm(np.cross(axis, arm)) == pytest.approx(5.15, abs=1e-3)
    assert {x["part"] for x in f["faces"]} == {"p_buje", "p_eje"} and "Ø10 " in f["message"] and "Ø10,3" in f["message"]
    assert verify(min_clearance=0.1)["findings"] == []


def test_off_centre_shaft_leaves_less_on_one_side(add, verify):
    add("p_buje", Box(30, 30, 20) - Cylinder(5.3, 30))
    add("p_eje", Cylinder(5, 60), pos=(0.2, 0, 0))
    (f,) = verify(min_clearance=0.25)["findings"]
    assert f["value"] == pytest.approx(0.1, abs=1e-6) and f["point"][0] == pytest.approx(5.3, abs=1e-3)


def test_press_fit_is_interference_until_accepted(rt, run, add, verify):
    add("p_buje", Box(30, 30, 20) - Cylinder(4.95, 30))
    add("p_eje", Cylinder(5.05, 60))
    (f,) = verify()["findings"]
    assert f["kind"] == "interference" and f["value"] == pytest.approx(0.1, abs=1e-6) and "no entra" in f["message"]
    assert run("verify.get_report")["report"]["open"] == 1
    run("verify.accept", finding=f["id"], reason="A presión")
    # Se recuerda al volver a verificar y se puede deshacer.
    again = verify()
    assert again["open"] == 0 and again["findings"][0]["reason"] == "A presión"
    run("project.undo")
    assert run("verify.get_report")["report"]["open"] == 1


def test_blocks_that_overlap_touch_or_almost(add, verify):
    add("p_a", Box(20, 20, 10))
    add("p_b", Box(20, 20, 10), pos=(0, 0, 9))  # se mete 1 mm
    add("p_c", Box(20, 20, 10), pos=(0, 0, -10))  # apoyada: normal
    add("p_d", Box(20, 20, 10), pos=(20.1, 0, 0))  # a 0,1 mm
    r = verify()
    kinds = {(f["kind"], *sorted(f["parts"])): f for f in r["findings"]}
    assert set(kinds) == {("interference", "p_a", "p_b"), ("clearance", "p_a", "p_d"), ("clearance", "p_b", "p_d")}
    assert kinds["interference", "p_a", "p_b"]["value"] == pytest.approx(1, abs=0.01) and r["findings"][0]["kind"] == "interference"
    near = kinds["clearance", "p_a", "p_d"]
    assert near["value"] == pytest.approx(0.1, abs=1e-5) and near["accuracy"] == 0 and near["point"][0] == pytest.approx(10.05, abs=1e-3)


def test_thin_wall_says_where(add, verify):
    """Caja con una pared de 0,6 mm: un solo hallazgo con sus dos caras y el punto dentro de ella."""
    add("p_caja", Box(40, 30, 20) - Pos(-0.7, 0, 2) * Box(37.4, 26, 20), pos=(100, 0, 0), material="pla")
    r = verify()
    (f,) = r["findings"]
    assert f["kind"] == "thin_wall" and f["value"] == pytest.approx(0.6, abs=1e-3) and f["limit"] == 0.8
    # Va de x = 80 a x = 80,6: el punto señalado está en medio.
    assert len(f["faces"]) == 2 and f["point"][0] == pytest.approx(80.3, abs=1e-3) and "boquilla" in f["fix"]
    assert verify(min_wall=0.5)["findings"] == []


def test_thin_floor_away_from_the_centre():
    """Una chapa gruesa con un rebaje en una esquina: el punto señalado cae en el rebaje, no en el centro de la cara."""
    from agent3d.core.geometry import GeometryStore

    store = GeometryStore()
    geo = store.add(Box(100, 60, 5) - Pos(40, 20, 1) * Box(12, 12, 4), "chapa")
    walls, least = thin_walls(store.mesh(geo.id), 2)
    assert least == pytest.approx(1.5, abs=1e-3) and len(walls) == 1
    x, y, _ = walls[0].point
    assert 33 < x < 47 and 13 < y < 27


def _walls(shape, limit):
    from agent3d.core.geometry import GeometryStore

    store = GeometryStore()
    return walls_of(store, store.add(shape, "x").id, limit)


def test_the_edge_where_two_faces_meet_is_not_a_wall():
    """Una cuña de 40° acaba en cero en su filo, y eso no es una pared. Un surco de 90° que casi atraviesa una chapa sí la deja fina, con el mismo ángulo entre caras."""
    wedge = extrude(make_face(Polyline((0, 0), (40, 0), (0, 33.56), (0, 0))), 20)
    walls, least = _walls(wedge, 0.8)
    assert walls == [] and least > 0.8
    walls, least = _walls(Box(60, 40, 4) - Pos(0, 0, 2) * Rot(0, 45, 0) * Box(5, 60, 5), 0.8)
    assert walls and 0.46 < least < 0.7


def test_a_curved_wall_measures_what_the_exact_shape_says():
    """La malla va por cuerdas: este tubo de 1 mm salía de 0,94 y no cumplía un mínimo de 1."""
    from agent3d.core.geometry import GeometryStore

    tube, store = Cylinder(30, 60) - Cylinder(29, 60), GeometryStore()
    assert thin_walls(store.mesh(store.add(tube, "t").id), 1)[1] < 0.97, "si la malla ya acierta, esta prueba no prueba nada"
    walls, least = _walls(tube, 1)
    assert walls == [] and least == pytest.approx(1, abs=1e-4)
    walls, least = _walls(Box(60, 40, 10) - Pos(0, 14.5, 0) * Cylinder(5, 10), 0.8)  # Un agujero a medio milímetro del borde
    assert walls and least == pytest.approx(0.5, abs=0.1)


def test_report_travels_and_goes_stale(rt, run, add, verify, tmp_path):
    add("p_a", Box(20, 20, 10))
    add("p_b", Box(20, 20, 10), pos=(20.1, 0, 0))
    verify()
    file = tmp_path / "home" / "proyectos" / "v.a3d"
    run("project.save", path=str(file))
    run("project.open", path=str(file))
    report = run("verify.get_report")["report"]
    assert report["counts"]["clearance"] == 1 and not report["stale"]
    run("parts.move", parts=["p_b"], translate=[5, 0, 0])
    assert run("verify.get_report")["report"]["stale"]


def test_mesh_parts_are_checked_and_open_ones_are_declared(rt, add, verify):
    """Una malla se mide con su error; una superficie abierta no tiene espesor y se dice."""
    add("p_a", Box(20, 20, 10))
    add("p_b", Rot(0, 0, 0) * Box(20, 20, 10), pos=(20.1, 0, 0))
    store = rt.project.geometry
    solid = store.mesh(rt.project.document.parts["p_b"].geometry)
    faces = rt.project.document.geometries[rt.project.document.parts["p_b"].geometry].faces
    closed = store.add_mesh(MeshData(solid.positions + 0.0, solid.normals, solid.indices, solid.edges, solid.faces), "malla", faces=faces)
    rt.edit("Malla", lambda doc: (doc.geometries.update({closed.id: closed}), setattr(doc.parts["p_b"], "geometry", closed.id)))
    r = verify()
    assert r["findings"][0]["value"] == pytest.approx(0.1, abs=0.01) and r["findings"][0]["accuracy"] > 0
    half = store.add_mesh(MeshData(solid.positions, solid.normals, solid.indices[:-6], solid.edges, solid.faces[:-1]), "rota", faces=faces[:-1], closed=False)
    rt.edit("Rota", lambda doc: (doc.geometries.update({half.id: half}), setattr(doc.parts["p_b"], "geometry", half.id)))
    assert verify()["skipped"][0]["part"] == "p_b"


def test_joined_parts_are_less_urgent(rt, add, verify):
    add("p_a", Box(20, 20, 10))
    add("p_b", Box(20, 20, 10), pos=(20.1, 0, 0))
    rt.edit("Unir", lambda doc: doc.joints.update(j=Joint(id="j", name="Pegada", type="fixed", parent="p_a", child="p_b", origin=(10, 0, 0))))
    assert verify()["findings"][0]["level"] == "low"


def test_sample_press(prensa, verify):
    """La prensa de ejemplo se revisa entera en poco tiempo, y nunca se dice que está bien."""
    r = verify()
    assert len(r["checked"]) == len(prensa.project.document.parts) and r["seconds"] < 60
    assert "no certifica" in r["note"]


def test_faces_almost_touching_count_as_resting(add, verify):
    add("p_a", Box(20, 20, 10))
    add("p_b", Box(20, 20, 10), pos=(0, 0, 10.005))
    assert verify(min_clearance=0.5)["findings"] == []
    add("p_c", Box(20, 20, 10), pos=(0, 0, -10.1))
    (f,) = verify(min_clearance=0.5)["findings"]
    assert f["value"] == pytest.approx(0.1, abs=1e-3)


def test_the_ai_gets_equal_findings_in_one_row(rt, add, verify):
    add("p_placa", Box(100, 30, 10) - Pos(-30, 0, 0) * Cylinder(3.05, 20) - Pos(30, 0, 0) * Cylinder(3.05, 20))
    pin = add("p_1", Cylinder(3, 30), pos=(-30, 0, 0))
    rt.edit("Otro igual", lambda doc: doc.parts.update(p_2=doc.parts["p_1"].model_copy(update={"id": "p_2", "geometry": pin.id, "pose": Pose(position=(30, 0, 0)), "home": Pose(position=(30, 0, 0))})))
    person, ai = verify(), verify(actor="agent")
    assert len(person["findings"]) == 2
    assert len(ai["findings"]) == 1 and len(ai["findings"][0]["same"]) == 1 and ai["checked"] == 3
    assert rt.bus.execute("verify.run", {"min_clearance": 20}).error["code"] == "params_invalid"


def test_bought_parts_and_gear_teeth_do_not_flood_the_report(rt, run):
    text = """forgedown 1
assembly "Caja" {
  material petg
  piece base "Base" {
    b = add box [60, 20, 4] at [20, 0, -10]
    p = add cylinder d 5 mm h 6 mm at [[0, 0, -6], [45, 0, -6]]
  }
  piece a "A" { r = add gear module 1.25 mm teeth 18 h 10 mm gap 0.1 mm bore 5.6 mm at [0, 0, 0.2] }
  piece b "B" { r = add gear module 1.25 mm teeth 54 h 10 mm gap 0.1 mm bore 5.6 mm at [0, 0, 0.2] }
  piece i "Inserto" { supply buy
    i = add insert M3 at [0, 0, 0] }
  place base at [0, 0, 0]
  place a at [0, 0, 0]
  mesh m = a.r b.r
  place i at [20, 30, 0]
  joint ga = revolute base a on a.r.bore
  joint gb = revolute base b on b.r.bore
  couple k = gear ga a.r gb b.r
}"""
    run("forge.create", source=text)
    job = run("verify.run")
    report = rt.jobs.wait(job.id, 60).result
    teeth = [f for f in report["findings"] if "engranan" in f["message"]]
    assert len(teeth) == 1 and teeth[0]["level"] == "low"
    assert not [f for f in report["findings"] if f["kind"] == "thin_wall"], "la pared de un inserto comprado no es cosa de quien diseña"
    assert len(report["findings"]) <= 4


def test_a_bought_screw_in_its_bought_insert_is_not_a_finding(rt, run):
    run("forge.create", source='forgedown 1\nassembly "X" {\n  piece i "Inserto" { supply buy\n    i = add insert M3 at [0, 0, 0] }\n'
        '  piece t "Tornillo" { supply buy\n    t = add screw M3 length 8 mm head flat tapped at [0, 0, 0] }\n  place i at [0, 0, 0]\n  place t at [0, 0, 3 mm]\n  joint f = fixed i t\n}')
    assert rt.jobs.wait(run("verify.run").id, 60).result["findings"] == []


def test_a_drum_around_another_is_not_a_press_fit(add, verify):
    """La cara de fuera del tambor es mayor que el agujero del que lleva dentro, pero no está metida en él."""
    add("p_out", Cylinder(55, 60) - Cylinder(52, 70), name="Tambor")
    add("p_in", Cylinder(50.5, 40) - Cylinder(49, 50), name="Corona")
    assert not [f for f in verify()["findings"] if f["kind"] in ("interference", "clearance")]
    add("p_solid", Cylinder(51, 20) - Cylinder(49, 30), pos=(0, 0, 200), name="Aro")
    add("p_plug", Cylinder(50, 10), pos=(0, 0, 200), name="Tapón")
    assert [f for f in verify()["findings"] if f["kind"] == "interference" and {"p_solid", "p_plug"} == set(f["parts"])]
