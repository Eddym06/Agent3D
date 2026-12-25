"""Del movimiento a la resistencia: cuentas a mano, equilibrio, caras reales y casos límite."""

from __future__ import annotations

import json
import math
import struct
import time

import numpy as np
import pytest
from build123d import Box, Pos

from agent3d.core.geometry import MeshData
from agent3d.core.models import Face, Part, Pose
from agent3d.core.runtime import Runtime
from agent3d.plugins.print.check import rotation

pytestmark = pytest.mark.usefixtures("_tools")


@pytest.fixture(autouse=True)
def _release_meshes():
    yield
    from agent3d.plugins.fea import fast, run

    run._meshes.clear()
    fast.forget()


def _job(rt, name: str, **params):
    res = rt.bus.execute(name, params)
    assert res.ok, res.error
    info = rt.jobs.wait(res.job.id, 600)
    assert info.status == "done", info.error
    return info.result


def _bar(rt, pid: str, material: str = "steel", name: str | None = None, length: float = 180.0, width: float = 20.0, height: float = 10.0):
    geo = rt.project.geometry.add(Pos(length / 2, 0, 0) * Box(length, width, height), name or pid)

    def put(doc):
        doc.geometries[geo.id] = geo
        doc.parts[pid] = Part(id=pid, name=name or pid, geometry=geo.id, material=material, pose=Pose(), home=Pose())

    rt.edit("Añadir", put)
    return geo


def _steel(rt) -> float:
    return float(rt.project.document.materials["steel"].density)


def test_horizontal_bar_with_500g_at_the_tip(rt, run, add, job):
    """La raíz lleva el momento (M·L + m·L/2)·g y la viga lejos de la sujeción la tensión de viga."""
    length, width, height = 180.0, 20.0, 10.0
    add(Pos(length / 2, 0, 0) * Box(length, width, height), pid="p_bar", material="steel", name="Barra")
    run("joints.create", type="revolute", child="p_bar", origin=[0, 0, 0], axis=[0, 1, 0],
        motor={"kind": "position", "target": 0})
    tip = 0.5 * 9.81
    sim = job("motion.simulate", duration=1.2, floor=False,
              loads=[{"part": "p_bar", "force": [0, 0, -tip], "point": [length, 0, 0]}])
    out = job("fea.from_motion", run=sim["run"], parts=["p_bar"], instants=1, quality="draft")
    e = out["parts"][0]
    assert e["complete"] and e["result"] and e["factor"]
    assert e["equilibrium_error_percent"] < 0.1
    assert e["instant"]["kind"] == "sostenido"
    assert any(x["kind"] == "junta" for x in e["faces_used"])
    assert any(x["kind"] == "carga" for x in e["faces_used"])
    mass = length * width * height * 1e-9 * _steel(rt)
    moment = tip * length + mass * 9.81 * length / 2  # N·mm
    section = width * height**2 / 6  # mm³
    want = moment / section  # MPa
    got = e["max_von_mises"]["value"]
    print(f"\nBarra con 500 g: {got:.4g} MPa frente a {want:.4g} MPa ({100 * abs(got - want) / want:.2f} %)")
    assert abs(got - want) / want < 0.10
    # Lejos de la sujeción, a media barra, el momento es el de la parte que queda a la derecha.
    mid = run("fea.probe", result=e["result"], points=[[length / 2, 0, height / 2]])["points"][0]["values"]["von_mises"]
    moment_mid = tip * (length / 2) + mass * 9.81 * (length / 8)
    want_mid = moment_mid / section
    print(f"Barra a media luz: {mid:.4g} MPa frente a {want_mid:.4g} MPa ({100 * abs(mid - want_mid) / want_mid:.2f} %)")
    assert abs(mid - want_mid) / want_mid < 0.10


def test_rotating_bar_without_gravity(rt, run, add, job):
    """Gira a velocidad constante sin peso: tracción en la raíz ρ·ω²·L²/2."""
    length, width, height = 180.0, 20.0, 10.0
    omega = 180.0  # rad/s
    add(Pos(length / 2, 0, 0) * Box(length, width, height), pid="p_bar", material="steel", name="Barra")
    jid = run("joints.create", type="revolute", child="p_bar", origin=[0, 0, 0], axis=[0, 1, 0])["joint"]["id"]
    sim = job("motion.simulate", duration=0.1, floor=False, gravity=[0, 0, 0], fps=40,
              initial=[{"joint": jid, "velocity": math.degrees(omega)}])
    out = job("fea.from_motion", run=sim["run"], parts=["p_bar"], instants=1, quality="draft")
    e = out["parts"][0]
    assert e["complete"] and e["result"]
    assert e["equilibrium_error_percent"] < 0.1
    want = _steel(rt) * omega**2 * (length / 1000) ** 2 / 2 / 1e6  # MPa
    got = e["max_von_mises"]["value"]
    print(f"\nBarra girando: {got:.4g} MPa frente a {want:.4g} MPa ({100 * abs(got - want) / want:.2f} %)")
    assert abs(got - want) / want < 0.10


def test_free_fall_has_almost_no_stress(rt, add, job):
    add(Box(20, 20, 20), pid="p_caja", material="steel", pose=Pose(position=(0, 0, 3000)), name="Caja")
    sim = job("motion.simulate", duration=0.25, floor=False, fps=30)
    out = job("fea.from_motion", run=sim["run"], parts=["p_caja"], instants=1, quality="draft")
    e = out["parts"][0]
    assert e["complete"] and e["result"]
    assert e["max_von_mises"]["value"] < 1e-3
    assert e["factor"] is None and any("caída libre" in w for w in e["warnings"])
    assert e["equilibrium_error_percent"] < 0.1


def test_fixed_joint_force_between_two_parts(rt, run, add, job):
    """Dos barras unidas por una junta fija: la fuerza entre ellas es el peso y la carga de la hija."""
    _ = add(Pos(50, 0, 0) * Box(100, 20, 10), pid="p_a", material="steel", name="A")
    add(Pos(150, 0, 0) * Box(100, 20, 10), pid="p_b", material="steel", name="B")
    run("joints.create", type="revolute", parent=None, child="p_a", origin=[0, 0, 0], axis=[0, 1, 0],
        motor={"kind": "position", "target": 0})
    run("joints.create", type="fixed", parent="p_a", child="p_b", origin=[100, 0, 0])
    tip = 0.5 * 9.81
    sim = job("motion.simulate", duration=1.0, floor=False,
              loads=[{"part": "p_b", "force": [0, 0, -tip], "point": [200, 0, 0]}])
    out = job("fea.from_motion", run=sim["run"], parts=["p_a", "p_b"], instants=1, quality="draft")
    by = {e["part"]: e for e in out["parts"]}
    assert by["p_a"]["complete"] and by["p_b"]["complete"]
    mass_b = 100 * 20 * 10 * 1e-9 * _steel(rt)
    want = tip + mass_b * 9.81
    fixed_b = next(x for x in by["p_b"]["loads"] if x["kind"] == "fixed_joint")
    fixed_a = next(x for x in by["p_a"]["loads"] if x["kind"] == "fixed_joint")
    got = fixed_b["magnitude_N"]
    print(f"\nFuerza entre las dos piezas: {got:.4g} N frente a {want:.4g} N ({100 * abs(got - want) / want:.2f} %)")
    assert abs(got - want) / want < 0.10
    assert fixed_a["magnitude_N"] == pytest.approx(got, rel=0.02)
    assert by["p_a"]["equilibrium_error_percent"] < 0.1 and by["p_b"]["equilibrium_error_percent"] < 0.1


def _rotated_scene(tmp_path, name, quat, shift, gravity):
    rt = Runtime(tmp_path / name)
    geo = rt.project.geometry.add(Pos(90, 0, 0) * Box(180, 20, 10), "Barra")
    pose = Pose(position=tuple(shift), quat=quat)

    def put(doc):
        doc.geometries[geo.id] = geo
        doc.parts["p_bar"] = Part(id="p_bar", name="Barra", geometry=geo.id, material="steel", pose=pose, home=pose)

    rt.edit("Añadir", put)
    r = rotation(quat)
    origin = tuple((r @ np.array([0.0, 0.0, 0.0]) + np.array(shift)).tolist())
    axis = tuple((r @ np.array([0.0, 1.0, 0.0])).tolist())
    rt.bus.execute("joints.create", {"type": "revolute", "child": "p_bar", "origin": origin, "axis": axis,
                                     "motor": {"kind": "position", "target": 0}})
    point = tuple((r @ np.array([180.0, 0.0, 0.0]) + np.array(shift)).tolist())
    force = tuple((r @ np.array([0.0, 0.0, -0.5 * 9.81])).tolist())
    gf = tuple((r @ np.asarray(gravity, float)).tolist())
    sim = _job(rt, "motion.simulate", duration=1.0, floor=False, gravity=list(gf),
               loads=[{"part": "p_bar", "force": list(force), "point": list(point)}])
    out = _job(rt, "fea.from_motion", run=sim["run"], parts=["p_bar"], instants=1, quality="draft")
    rt.close()
    return out["parts"][0]


def test_same_result_with_the_whole_assembly_rotated(tmp_path):
    base = _rotated_scene(tmp_path, "base", (0, 0, 0, 1), (0, 0, 0), (0, 0, -9.81))
    axis = np.array([1.0, 2.0, 3.0])
    axis /= np.linalg.norm(axis)
    half = math.radians(37.0) / 2
    quat = tuple((axis * math.sin(half)).tolist()) + (math.cos(half),)
    rotated = _rotated_scene(tmp_path, "girada", quat, (123.0, -45.0, 67.0), (0, 0, -9.81))
    assert rotated["complete"] and base["complete"]
    assert rotated["equilibrium_error_percent"] < 0.1
    assert rotated["max_von_mises"]["value"] == pytest.approx(base["max_von_mises"]["value"], rel=0.05)
    assert rotated["factor"] == pytest.approx(base["factor"], rel=0.05)
    assert rotated["max_displacement"]["value"] == pytest.approx(base["max_displacement"]["value"], rel=0.08)


def test_three_parts_and_the_weak_one_comes_first(rt, run, add, job):
    add(Pos(40, 0, 0) * Box(80, 20, 10), pid="p_fuerte", material="steel", name="Fuerte")
    add(Pos(120, 0, 0) * Box(80, 20, 4), pid="p_debil", material="steel", name="Débil")
    add(Pos(200, 0, 0) * Box(80, 20, 10), pid="p_punta", material="steel", name="Punta")
    motor = {"kind": "position", "target": 0}
    run("joints.create", type="revolute", parent=None, child="p_fuerte", origin=[0, 0, 0], axis=[0, 1, 0], motor=motor)
    run("joints.create", type="revolute", parent="p_fuerte", child="p_debil", origin=[80, 0, 0], axis=[0, 1, 0], motor=motor)
    run("joints.create", type="revolute", parent="p_debil", child="p_punta", origin=[160, 0, 0], axis=[0, 1, 0], motor=motor)
    sim = job("motion.simulate", duration=1.0, floor=False,
              loads=[{"part": "p_punta", "force": [0, 0, -1.0], "point": [240, 0, 0]}])
    out = job("fea.from_motion", run=sim["run"], instants=1, quality="draft")
    assert out["parts"][0]["part"] == "p_debil"
    assert out["parts"][0]["factor"] < out["parts"][1]["factor"] < out["parts"][2]["factor"]
    # Quedan puestas las tres a la vez, con la más débil delante.
    now = rt.project.session.ext["fea"]
    assert now["all"] is True and now["result"] == out["parts"][0]["result"]
    assert len({r["batch"] for r in run("fea.list_results")}) == 1


def _grid_box(x0, x1, y0, y1, z0, z1, cell):
    coordinates, index, triangles, ranges, faces = [], {}, [], [], []
    start = 0

    def vertex(point):
        key = tuple(round(float(v), 6) for v in point)
        if key not in index:
            index[key] = len(coordinates)
            coordinates.append(key)
        return index[key]

    def panel(name, origin, u, v, normal):
        nonlocal start
        u, v, origin, normal = (np.asarray(x, float) for x in (u, v, origin, normal))
        nu, nv = max(1, int(round(np.linalg.norm(u) / cell))), max(1, int(round(np.linalg.norm(v) / cell)))
        du, dv = u / nu, v / nv
        grid = [[vertex(origin + du * i + dv * j) for j in range(nv + 1)] for i in range(nu + 1)]
        local = []
        for i in range(nu):
            for j in range(nv):
                a, b, c, d = grid[i][j], grid[i + 1][j], grid[i + 1][j + 1], grid[i][j + 1]
                one, two = [a, b, c], [a, c, d]
                p0, p1, p2 = (np.array(coordinates[k]) for k in one)
                if float(np.dot(np.cross(p1 - p0, p2 - p0), normal)) < 0:
                    one, two = one[::-1], two[::-1]
                local += [one, two]
        triangles.extend(local)
        count = len(local) * 3
        ranges.append((name, start, count))
        start += count
        area = sum(float(np.linalg.norm(np.cross(np.array(coordinates[t[1]]) - np.array(coordinates[t[0]]),
                                                 np.array(coordinates[t[2]]) - np.array(coordinates[t[0]]))) / 2) for t in local)
        center = origin + du * nu / 2 + dv * nv / 2
        faces.append(Face(id=name, kind="plane", area=area, center=tuple(center.tolist()), normal=tuple(normal.tolist())))

    panel("f_x-", (x0, y0, z0), (0, y1 - y0, 0), (0, 0, z1 - z0), (-1, 0, 0))
    panel("f_x+", (x1, y0, z0), (0, y1 - y0, 0), (0, 0, z1 - z0), (1, 0, 0))
    panel("f_y-", (x0, y0, z0), (x1 - x0, 0, 0), (0, 0, z1 - z0), (0, -1, 0))
    panel("f_y+", (x0, y1, z0), (x1 - x0, 0, 0), (0, 0, z1 - z0), (0, 1, 0))
    panel("f_z-", (x0, y0, z0), (x1 - x0, 0, 0), (0, y1 - y0, 0), (0, 0, -1))
    panel("f_z+", (x0, y0, z1), (x1 - x0, 0, 0), (0, y1 - y0, 0), (0, 0, 1))
    positions = np.array(coordinates, np.float32)
    indices = np.array(triangles, np.uint32).ravel()
    return MeshData(positions, np.zeros_like(positions), indices, np.zeros((0, 6), np.float32), ranges), faces


def test_mesh_part_is_a_draft_with_a_warning(rt, run, job):
    mesh, faces = _grid_box(0, 80, -5, 5, -5, 5, 4.0)
    geo = rt.project.geometry.add_mesh(mesh, "Viga de malla", faces=faces, closed=True)

    def put(doc):
        doc.geometries[geo.id] = geo
        doc.parts["p_malla"] = Part(id="p_malla", name="Viga de malla", geometry=geo.id, material="steel", pose=Pose(), home=Pose())

    rt.edit("Añadir malla", put)
    run("joints.create", type="revolute", child="p_malla", origin=[0, 0, 0], axis=[0, 1, 0],
        motor={"kind": "position", "target": 0})
    sim = job("motion.simulate", duration=0.6, floor=False,
              loads=[{"part": "p_malla", "force": [0, 0, -5.0], "point": [80, 0, 0]}])
    out = job("fea.from_motion", run=sim["run"], parts=["p_malla"], instants=1, quality="draft")
    e = out["parts"][0]
    assert e["complete"] and e["result"] and e["draft"]
    assert e.get("draft_reason") and "malla" in e["draft_reason"].lower()
    assert any("malla" in w.lower() for w in e["warnings"])


def test_part_without_material_is_a_warning_not_an_invention(rt, add, job):
    add(Box(20, 20, 20), pid="p_sin", material=None, name="Sin material", pose=Pose(position=(0, 0, 500)))
    sim = job("motion.simulate", duration=0.1, floor=False, fps=20)
    out = job("fea.from_motion", run=sim["run"], parts=["p_sin"], instants=1, quality="draft")
    e = out["parts"][0]
    assert not e["complete"] and e["result"] is None and e["factor"] is None
    assert any("no tiene material" in w for w in e["warnings"])


def test_repeated_parts_and_names_do_not_mix(rt, add, job):
    add(Box(20, 20, 20), pid="p_a", material="steel", name="Igual", pose=Pose(position=(0, 0, 500)))
    add(Box(20, 20, 20), pid="p_b", material="steel", name="Igual", pose=Pose(position=(100, 0, 500)))
    sim = job("motion.simulate", duration=0.1, floor=False, fps=20)
    out = job("fea.from_motion", run=sim["run"], parts=["p_a", "p_a", "p_b"], instants=1, quality="draft")
    assert any("repetida" in w for w in out["warnings"])
    assert any("mismo nombre" in w for w in out["warnings"])
    assert any("comparten geometría" in w for w in out["warnings"])
    assert len(out["parts"]) == 2 and {e["part"] for e in out["parts"]} == {"p_a", "p_b"}
    assert all(e["complete"] for e in out["parts"])


def test_a_joint_without_a_matching_face_is_said_not_placed(rt, run, add, job):
    # Junta en el centro de un cubo: no hay ninguna cara del cubo que pase por ese punto.
    add(Box(40, 40, 40), pid="p_cubo", material="steel", name="Cubo")
    run("joints.create", type="revolute", child="p_cubo", origin=[0, 0, 0], axis=[0, 0, 1],
        motor={"kind": "position", "target": 0})
    sim = job("motion.simulate", duration=0.3, floor=False, gravity=[0, 0, 0],
              loads=[{"part": "p_cubo", "force": [0, 0, -5.0], "point": [20, 0, 0]}])
    out = job("fea.from_motion", run=sim["run"], parts=["p_cubo"], instants=1, quality="draft")
    e = out["parts"][0]
    assert not e["complete"] and e["result"] is None and e["factor"] is None
    assert any("No se encontró" in w and "cara" in w for w in e["warnings"])


def test_old_simulation_is_refused_and_asks_to_repeat(rt, add):
    add(Box(20, 20, 20), pid="p_caja", material="steel", name="Caja")
    head = {"id": "run_old0001", "title": "Vieja", "design": "x", "created": 0.0, "params": {}, "times": 2,
            "parts": ["p_caja"], "channels": [], "summary": {"stable": True, "draft": False, "duration_s": 0.1}}
    text = json.dumps(head, ensure_ascii=False, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    raw = b"".join([b"A3DS", struct.pack("<II", 1, len(text)), text,
                    np.zeros(2, "<f4").tobytes(), np.zeros((2, 1, 7), "<f4").tobytes(), np.zeros((2, 0), "<f4").tobytes()])
    rt.project.results["motion/run_old0001"] = raw
    res = rt.bus.execute("fea.from_motion", {"run": "run_old0001"})
    assert res.ok and res.job
    info = rt.jobs.wait(res.job.id, 30)
    assert info.status == "failed" and info.error["code"] == "run_old"
    assert "Repite la simulación" in info.error["hint"]
    assert rt.bus.execute("motion.list_runs").result[0]["run"] == "run_old0001"
    assert rt.bus.execute("motion.get_result", {"run": "run_old0001"}).ok


def test_calculix_agrees_with_the_hand_calculation(rt, run, add, job, monkeypatch):
    """El mismo caso con CalculiX de verdad, no solo con el solucionador en memoria."""
    from agent3d.plugins.fea import fast

    length, width, height = 180.0, 20.0, 10.0
    add(Pos(length / 2, 0, 0) * Box(length, width, height), pid="p_bar", material="steel", name="Barra")
    run("joints.create", type="revolute", child="p_bar", origin=[0, 0, 0], axis=[0, 1, 0],
        motor={"kind": "position", "target": 0})
    sim = job("motion.simulate", duration=1.0, floor=False,
              loads=[{"part": "p_bar", "force": [0, 0, -0.5 * 9.81], "point": [length, 0, 0]}])

    def fail(*_args, **_kwargs):
        raise fast.NotConverged("forzar CalculiX")

    monkeypatch.setattr(fast, "solve", fail)
    out = job("fea.from_motion", run=sim["run"], parts=["p_bar"], instants=1, quality="draft")
    e = out["parts"][0]
    assert e["complete"] and e["solver"] == "calculix"
    mass = length * width * height * 1e-9 * _steel(rt)
    want = (0.5 * 9.81 * length + mass * 9.81 * length / 2) / (width * height**2 / 6)
    got = e["max_von_mises"]["value"]
    assert abs(got - want) / want < 0.10 and e["equilibrium_error_percent"] < 0.1


def test_six_piece_arm_in_draft_under_a_minute(rt, run, job):
    for i in range(6):
        geo = rt.project.geometry.add(Pos(i * 60 + 30, 0, 0) * Box(60, 16, 8), f"Eslabón {i + 1}")

        def put(doc, i=i, geo=geo):
            doc.geometries[geo.id] = geo
            doc.parts[f"p_eslabon{i}"] = Part(id=f"p_eslabon{i}", name=f"Eslabón {i + 1}", geometry=geo.id,
                                              material="pla", pose=Pose(), home=Pose())

        rt.edit("Añadir eslabón", put)
    run("joints.create", type="revolute", parent=None, child="p_eslabon0", origin=[0, 0, 0], axis=[0, 1, 0],
        motor={"kind": "position", "target": 0})
    for i in range(1, 6):
        run("joints.create", type="revolute", parent=f"p_eslabon{i - 1}", child=f"p_eslabon{i}",
            origin=[i * 60, 0, 0], axis=[0, 1, 0])
    sim = job("motion.simulate", duration=0.6, floor=False, draft=True)
    started = time.monotonic()
    out = job("fea.from_motion", run=sim["run"], instants=2, quality="draft")
    elapsed = time.monotonic() - started
    assert elapsed < 60.0, f"Tardó {elapsed:.1f} s"
    assert len(out["parts"]) == 6 and all(e["complete"] for e in out["parts"])
    print(f"\nBrazo de seis piezas en borrador: {elapsed:.2f} s")


def _force(entry, words):
    return next(x["magnitude_N"] for x in entry["loads"] if words in x["name"])


def test_a_joint_declared_backwards_gives_the_same_forces(run, add, job):
    """La pieza fija es la «hija»: la fuerza de la junta no puede salir con el signo cambiado."""
    add(Box(20, 20, 20), pid="p_pie", material="steel", name="Pie")
    add(Pos(100, 0, 0) * Box(180, 20, 10), pid="p_bar", material="steel", name="Barra")
    run("joints.create", type="fixed", child="p_pie")
    run("joints.create", type="revolute", parent="p_bar", child="p_pie", origin=[10, 0, 0], axis=[0, 1, 0], motor={"kind": "position", "target": 0})
    sim = job("motion.simulate", duration=1.0, floor=False, loads=[{"part": "p_bar", "force": [0, 0, -4.905], "point": [190, 0, 0]}])
    e = job("fea.from_motion", run=sim["run"], parts=["p_bar"], instants=1, quality="draft")["parts"][0]
    assert e["complete"] and e["factor"] and e["equilibrium_error_percent"] < 0.1


def test_a_closed_loop_shares_the_load_between_its_sides(run, add, job):
    add(Pos(0, 0, 50) * Box(8, 8, 100), pid="p_izq", material="steel", name="Izquierda")
    add(Pos(50, 8, 100) * Box(108, 8, 8), pid="p_viga", material="steel", name="Viga")
    add(Pos(100, 0, 50) * Box(8, 8, 100), pid="p_der", material="steel", name="Derecha")
    run("joints.create", type="revolute", child="p_izq", origin=[0, 0, 0], axis=[0, 1, 0], motor={"kind": "position", "target": 0})
    run("joints.create", type="revolute", parent="p_izq", child="p_viga", origin=[0, 4, 100], axis=[0, 1, 0], name="A")
    run("joints.create", type="revolute", parent="p_viga", child="p_der", origin=[100, 4, 100], axis=[0, 1, 0], name="B")
    run("joints.create", type="revolute", child="p_der", origin=[100, 0, 0], axis=[0, 1, 0])
    sim = job("motion.simulate", duration=0.8, floor=False, loads=[{"part": "p_viga", "force": [0, 0, -20], "point": [50, 8, 104]}])
    e = job("fea.from_motion", run=sim["run"], parts=["p_viga"], instants=1, quality="draft")["parts"][0]
    assert e["complete"] and e["equilibrium_error_percent"] < 0.1
    assert _force(e, "A") == pytest.approx(10.27, rel=0.03) and _force(e, "B") == pytest.approx(10.27, rel=0.03)


def test_the_force_goes_through_what_touches_not_through_the_drawn_joint(run, add, job):
    """Dos placas unidas en el dibujo por una junta fija, pero que solo se tocan a través de dos barras: la carga pasa por las barras, a partes iguales."""
    add(Pos(0, 0, 0) * Box(100, 20, 6), pid="p_abajo", material="steel", name="Placa de abajo")
    add(Pos(0, 0, 46) * Box(100, 20, 6), pid="p_arriba", material="steel", name="Placa de arriba")
    for x, name in ((-40, "uno"), (40, "dos")):
        add(Pos(x, 0, 23) * Box(10, 10, 40), pid=f"p_{name}", material="steel", name=f"Barra {name}")
    run("joints.create", type="revolute", child="p_abajo", origin=[0, 0, -3], axis=[0, 0, 1])
    for child in ("p_arriba", "p_uno", "p_dos"):
        run("joints.create", type="fixed", parent="p_abajo", child=child, origin=[0, 0, 0])
    sim = job("motion.simulate", duration=0.4, floor=False, loads=[{"part": "p_arriba", "force": [0, 0, -100], "point": [0, 0, 49]}])
    out = {e["part"]: e for e in job("fea.from_motion", run=sim["run"], instants=1, quality="draft")["parts"]}
    top = 100 + 100 * 20 * 6 * 1e-9 * 7850 * 9.81
    assert all(e["complete"] and e["equilibrium_error_percent"] < 0.1 for e in out.values())
    assert _force(out["p_arriba"], "Barra uno") == pytest.approx(top / 2, rel=0.03) and _force(out["p_arriba"], "Barra dos") == pytest.approx(top / 2, rel=0.03)
    assert not any("Placa" in x["name"] for x in out["p_arriba"]["loads"])
    assert any("varios caminos" in w for w in out["p_arriba"]["warnings"])


def test_one_piece_that_cannot_be_meshed_does_not_stop_the_rest(run, add, job, monkeypatch):
    from agent3d.core.errors import A3DError
    from agent3d.plugins.fea import from_motion as module

    add(Pos(40, 0, 0) * Box(80, 20, 10), pid="p_a", material="steel", name="A")
    add(Pos(120, 0, 0) * Box(80, 21, 10), pid="p_b", material="steel", name="B")
    run("joints.create", type="revolute", child="p_a", origin=[0, 0, 0], axis=[0, 1, 0], motor={"kind": "position", "target": 0})
    run("joints.create", type="fixed", parent="p_a", child="p_b", origin=[80, 0, 0])
    sim = job("motion.simulate", duration=0.5, floor=False)
    mesh, bad = module._mesh, []

    def picky(gmsh, ctx, geo, *rest):
        if geo.id == ctx.doc.parts["p_b"].geometry:
            bad.append(rest[2])
            raise A3DError("mesh_failed", "Gmsh no pudo mallar la pieza.")
        return mesh(gmsh, ctx, geo, *rest)

    monkeypatch.setattr(module, "_mesh", picky)
    out = {e["part"]: e for e in job("fea.from_motion", run=sim["run"], instants=1, quality="draft")["parts"]}
    assert out["p_a"]["complete"] and not out["p_b"]["complete"] and "Gmsh" in out["p_b"]["warnings"][0]
    assert len(bad) == 2 and bad[1] < bad[0], "antes de rendirse prueba con elementos más finos"
