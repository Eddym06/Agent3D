"""joints.reach contra cuentas hechas a mano: ley de cosenos, corredera, lazo cerrado, topes, acoples, camino y choques."""

from __future__ import annotations

import math
import os
import time

import numpy as np
import pytest
from build123d import Box

from agent3d.plugins.motion.kinematics import pose_matrix

SLOW = 5 if os.environ.get("CI") else 1  # Las máquinas de GitHub son varias veces más lentas que un PC de trabajo


def arm2(rt, run, add):
    """Brazo plano de dos eslabones de 100 mm, ejes en Z. Devuelve ids de juntas."""
    add("p_base", Box(20, 20, 10))
    run("joints.create", type="fixed", child="p_base")
    add("p_link1", Box(100, 6, 6), pos=(50, 0, 0))
    add("p_link2", Box(100, 6, 6), pos=(150, 0, 0))
    j1 = run("joints.create", type="revolute", parent="p_base", child="p_link1", origin=[0, 0, 0], axis=[0, 0, 1])["joint"]["id"]
    j2 = run("joints.create", type="revolute", parent="p_link1", child="p_link2", origin=[100, 0, 0], axis=[0, 0, 1])["joint"]["id"]
    return j1, j2


def test_two_link_law_of_cosines_finds_both_elbows(rt, run, add):
    j1, j2 = arm2(rt, run, add)
    out = run("joints.reach", part="p_link2", point=[50, 0, 0], target=[100, 100, 0], preview=True)
    assert out["solutions"] == 2
    assert out["error_mm"] == pytest.approx(0.0, abs=1e-3)
    # (q1, q2) = (0, 90) y (90, -90); la actual es (0, 0), así que elige la primera.
    assert out["values"][j1] == pytest.approx(0, abs=0.05) and out["values"][j2] == pytest.approx(90, abs=0.05)
    assert out["chosen"]["why"] == "closest_to_current"
    # Y el resultado es repetible.
    again = run("joints.reach", part="p_link2", point=[50, 0, 0], target=[100, 100, 0], preview=True)
    assert again["values"] == out["values"] and again["solutions"] == out["solutions"]


def test_limit_removes_one_of_the_two_solutions(rt, run, add):
    j1, j2 = arm2(rt, run, add)
    run("joints.update", joint=j2, limits={"lower": 0, "upper": 180})
    out = run("joints.reach", part="p_link2", point=[50, 0, 0], target=[100, 100, 0], preview=True)
    assert out["solutions"] == 1
    assert out["values"][j1] == pytest.approx(0, abs=0.05) and out["values"][j2] == pytest.approx(90, abs=0.05)
    assert out["error_mm"] == pytest.approx(0.0, abs=1e-3)


def test_out_of_reach_reports_closest_point_and_geometric_limit(rt, run, add, fail):
    j1, j2 = arm2(rt, run, add)
    err = fail("joints.reach", part="p_link2", point=[50, 0, 0], target=[300, 0, 0], preview=True)
    assert err["code"] == "reach_unreachable"
    details = err["details"]
    assert details["closest_point"] == pytest.approx([200, 0, 0], abs=0.05)
    assert details["error_mm"] == pytest.approx(100, abs=0.05)
    assert details["blocked_by"] == []


def test_out_of_reach_by_a_limit_names_the_limit(rt, run, add, fail):
    j1, j2 = arm2(rt, run, add)
    run("joints.update", joint=j2, limits={"lower": 0, "upper": 60})
    err = fail("joints.reach", part="p_link2", point=[50, 0, 0], target=[100, 100, 0], preview=True)
    assert err["code"] == "reach_unreachable"
    limits = err["details"]["blocked_by"]
    assert any(x["joint"] == j2 and x["side"] == "upper" for x in limits)


def test_slider_goes_to_the_exact_millimetres(rt, run, add):
    add("p_base", Box(20, 20, 10))
    run("joints.create", type="fixed", child="p_base")
    add("p_slide", Box(20, 20, 10), pos=(0, 0, 0))
    j = run("joints.create", type="slider", parent="p_base", child="p_slide", origin=[0, 0, 0], axis=[1, 0, 0],
            limits={"lower": -100, "upper": 100})["joint"]["id"]
    out = run("joints.reach", part="p_slide", point=[0, 0, 0], target=[40, 0, 0], preview=True)
    assert out["solutions"] == 1 and out["values"][j] == pytest.approx(40.0, abs=1e-3)
    assert out["error_mm"] == pytest.approx(0.0, abs=1e-4)


def fourbar(rt, run, add):
    """Cuadrilátero articulado en paralelogramo: base 100, bielas de 60, acoplador de 100."""
    add("p_base", Box(10, 10, 5), pos=(50, 0, -10))
    run("joints.create", type="fixed", child="p_base")
    add("p_crank", Box(60, 6, 4), pos=(30, 0, 0))
    add("p_rocker", Box(60, 6, 4), pos=(130, 0, 0))
    add("p_coupler", Box(100, 6, 4), pos=(110, 0, 5))
    a = run("joints.create", type="revolute", parent="p_base", child="p_crank", origin=[0, 0, 0], axis=[0, 0, 1])["joint"]["id"]
    d = run("joints.create", type="revolute", parent="p_base", child="p_rocker", origin=[100, 0, 0], axis=[0, 0, 1])["joint"]["id"]
    b = run("joints.create", type="revolute", parent="p_crank", child="p_coupler", origin=[60, 0, 0], axis=[0, 0, 1])["joint"]["id"]
    c = run("joints.create", type="revolute", parent="p_rocker", child="p_coupler", origin=[160, 0, 0], axis=[0, 0, 1])["joint"]["id"]
    return a, d, b, c


def test_four_bar_closes_its_loop_and_reaches_by_hand(rt, run, add):
    a, d, b, c = fourbar(rt, run, add)
    target = [50 + 60 * math.cos(math.radians(90)), 60 * math.sin(math.radians(90)), 5]
    out = run("joints.reach", part="p_coupler", point=[0, 0, 0], target=target, preview=True)
    assert out["error_mm"] == pytest.approx(0.0, abs=0.02)
    assert out["point"] == pytest.approx(target, abs=0.02)
    assert out["values"][a] == pytest.approx(90, abs=0.5)
    # El lazo queda cerrado: ninguna junta queda separada después de aplicar la solución.
    run("joints.reach", part="p_coupler", point=[0, 0, 0], target=target)
    assert all("detached" not in j for j in run("joints.list")["joints"])


def test_coupling_is_respected(rt, run, add):
    add("p_base", Box(20, 20, 10))
    run("joints.create", type="fixed", child="p_base")
    add("p_a", Box(20, 6, 6), pos=(0, 100, 0))
    add("p_b", Box(100, 6, 6), pos=(50, 0, 0))
    ja = run("joints.create", type="revolute", parent="p_base", child="p_a", origin=[0, 100, 0], axis=[0, 0, 1])["joint"]["id"]
    jb = run("joints.create", type="revolute", parent="p_base", child="p_b", origin=[0, 0, 0], axis=[0, 0, 1])["joint"]["id"]
    run("joints.couple", first=ja, second=jb, ratio=-0.5)
    target = [100 * math.cos(math.radians(60)), 100 * math.sin(math.radians(60)), 0]
    out = run("joints.reach", part="p_b", point=[50, 0, 0], target=target, preview=True)
    assert out["error_mm"] == pytest.approx(0.0, abs=0.02)
    assert out["values"][jb] == pytest.approx(60, abs=0.1)
    assert out["values"][ja] == pytest.approx(-120, abs=0.1)


def test_orientation_is_respected(rt, run, add):
    add("p_base", Box(20, 20, 10))
    run("joints.create", type="fixed", child="p_base")
    add("p_bar", Box(100, 6, 6), pos=(50, 0, 0))
    j = run("joints.create", type="revolute", parent="p_base", child="p_bar", origin=[0, 0, 0], axis=[0, 0, 1])["joint"]["id"]
    angle = math.radians(30)
    target = [100 * math.cos(angle), 100 * math.sin(angle), 0]
    quat = [0.0, 0.0, math.sin(angle / 2), math.cos(angle / 2)]
    out = run("joints.reach", part="p_bar", point=[50, 0, 0], target=target, orientation=quat, preview=True)
    assert out["values"][j] == pytest.approx(30, abs=0.05)
    assert out["error_mm"] < 0.01 and out["error_deg"] < 0.01


def test_rotated_piece_and_home_orientation(rt, run, add):
    add("p_base", Box(20, 20, 10))
    run("joints.create", type="fixed", child="p_base")
    half = math.radians(90) / 2
    add("p_bar", Box(100, 6, 6), quat=(0, 0, math.sin(half), math.cos(half)))
    j = run("joints.create", type="revolute", parent="p_base", child="p_bar", origin=[0, 0, 0], axis=[0, 0, 1])["joint"]["id"]
    # El punto local [50, 0, 0] está en el mundo en (0, 50) por el giro de montaje de la pieza.
    angle = math.radians(30)
    target = [50 * math.cos(math.radians(90) + angle), 50 * math.sin(math.radians(90) + angle), 0]
    quat = [0, 0, math.sin((math.radians(90) + angle) / 2), math.cos((math.radians(90) + angle) / 2)]
    out = run("joints.reach", part="p_bar", point=[50, 0, 0], target=target, orientation=quat, preview=True)
    assert out["values"][j] == pytest.approx(30, abs=0.05)
    assert out["error_mm"] < 0.01 and out["error_deg"] < 0.01


def test_single_axis_path_with_orientation_is_continuous(rt, run, add):
    add("p_base", Box(20, 20, 10))
    run("joints.create", type="fixed", child="p_base")
    add("p_bar", Box(100, 6, 6), pos=(50, 0, 0))
    run("joints.create", type="revolute", parent="p_base", child="p_bar", origin=[0, 0, 0], axis=[0, 0, 1])
    path = []
    for angle in (15, 45, 75):
        a = math.radians(angle)
        path.append({"target": [100 * math.cos(a), 100 * math.sin(a), 0],
                     "orientation": [0, 0, math.sin(a / 2), math.cos(a / 2)]})
    out = run("joints.reach", part="p_bar", point=[50, 0, 0], path=path, preview=True)
    assert out["continuous"] and out["jumps"] == [], out["jumps"]
    assert out["error_mm"] < 0.01 and out["error_deg"] < 0.01


def test_path_collision_is_checked_along_the_way(rt, run, add):
    add("p_base", Box(10, 10, 10))
    run("joints.create", type="fixed", child="p_base")
    add("p_link1", Box(90, 6, 6), pos=(55, 0, 0))  # de x=10 a x=100, para no solapar la base en reposo
    add("p_link2", Box(100, 6, 6), pos=(150, 0, 0))
    run("joints.create", type="revolute", parent="p_base", child="p_link1", origin=[0, 0, 0], axis=[0, 0, 1])
    run("joints.create", type="revolute", parent="p_link1", child="p_link2", origin=[100, 0, 0], axis=[0, 0, 1])
    add("p_mid", Box(10, 10, 10), pos=(35, 35, 0))
    run("joints.create", type="fixed", child="p_mid")
    # De (100, 100) a (-100, 100): los extremos no tocan el obstáculo, pero el brazo pasa por (35, 35) hacia el medio.
    out = run("joints.reach", part="p_link2", point=[50, 0, 0], path=[[100, 100, 0], [-100, 100, 0]],
              preview=True, avoid=True)
    assert out["collision_check"]["checked"] and out["collision_check"]["approximate"]
    assert out["path"][0]["collisions"] == []
    assert out["collisions"] and out["collisions"][0]["index"] == 1
    assert 0.2 < out["collisions"][0]["fraction"] < 0.8, out["collisions"][:3]


def test_face_center_is_followed(rt, run, add):
    j1, j2 = arm2(rt, run, add)
    face = next(f for f in rt.project.document.geometries[rt.project.document.parts["p_link2"].geometry].faces
                if f.kind == "plane" and f.normal and f.normal[0] > 0.9)
    out = run("joints.reach", part="p_link2", face=face.id, target=[100, 100, 0], preview=True)
    # La cara x+ tiene centro [50, 0, 0] local, igual que el punto de la prueba principal.
    assert out["error_mm"] == pytest.approx(0.0, abs=1e-3)
    out2 = run("joints.reach", part="p_link2", face={"part": "p_link2", "face": face.id}, target=[100, 100, 0], preview=True)
    assert out2["error_mm"] == pytest.approx(0.0, abs=1e-3)
    out3 = run("joints.reach", face={"part": "p_link2", "face": face.id}, target=[100, 100, 0], preview=True)
    assert out3["error_mm"] == pytest.approx(0.0, abs=1e-3)


def test_preview_does_not_move_and_default_moves_like_set_value(rt, run, add):
    j1, j2 = arm2(rt, run, add)
    before = rt.project.document.parts["p_link2"].pose.model_dump()
    out = run("joints.reach", part="p_link2", point=[50, 0, 0], target=[100, 100, 0], preview=True)
    assert out["moved_parts"] == [] and out["would_move"]
    assert rt.project.document.parts["p_link2"].pose.model_dump() == before
    out2 = run("joints.reach", part="p_link2", point=[50, 0, 0], target=[100, 100, 0])
    assert "p_link2" in out2["moved_parts"]
    assert rt.project.document.joints[j1].value == pytest.approx(0, abs=0.05)
    assert rt.project.document.joints[j2].value == pytest.approx(90, abs=0.05)
    assert rt.project.document.parts["p_link2"].pose.position == pytest.approx((100, 50, 0), abs=0.05)


def test_path_follows_without_jumps(rt, run, add):
    j1, j2 = arm2(rt, run, add)
    path = [[100, 100, 0], [100, -100, 0]]
    out = run("joints.reach", part="p_link2", point=[50, 0, 0], path=path, preview=True)
    assert out["continuous"] and out["jumps"] == [] and out["count"] == 2
    for row in out["path"]:
        assert row["error_mm"] < 0.05
    assert out["path"][0]["chosen"]["why"] == "closest_to_current"
    assert out["path"][1]["chosen"]["why"] == "continuous_from_previous"


def test_path_without_preview_leaves_the_last_point(rt, run, add):
    j1, j2 = arm2(rt, run, add)
    out = run("joints.reach", part="p_link2", point=[50, 0, 0], path=[[100, 100, 0], [100, -100, 0]])
    assert out["preview"] is False and out["moved_parts"]
    # El estado final es exactamente el último destino.

    part = rt.project.document.parts["p_link2"]
    p = (pose_matrix(part.pose) @ np.array([50.0, 0, 0, 1.0]))[:3]
    assert p == pytest.approx([100, -100, 0], abs=0.05)


def test_path_reports_a_jump(rt, run, add):
    add("p_base", Box(20, 20, 10))
    run("joints.create", type="fixed", child="p_base")
    add("p_bar", Box(100, 6, 6), pos=(50, 0, 0))
    run("joints.create", type="revolute", parent="p_base", child="p_bar", origin=[0, 0, 0], axis=[0, 0, 1],
        limits={"lower": -170, "upper": 170})
    a1, a2 = math.radians(160), math.radians(-160)
    p1, p2 = [100 * math.cos(a1), 100 * math.sin(a1), 0], [100 * math.cos(a2), 100 * math.sin(a2), 0]
    out = run("joints.reach", part="p_bar", point=[50, 0, 0], path=[p1, p2], preview=True)
    assert out["jumps"] and out["jumps"][0]["index"] == 1 and not out["continuous"]
    assert out["path"][1]["error_mm"] < 0.05


def test_avoid_finds_the_solution_without_collision(rt, run, add):
    j1, j2 = arm2(rt, run, add)
    add("p_obstacle", Box(20, 20, 20), pos=(100, 50, 0))
    run("joints.create", type="fixed", child="p_obstacle")
    plain = run("joints.reach", part="p_link2", point=[50, 0, 0], target=[100, 100, 0], preview=True)
    assert plain["solutions"] == 2
    clean = run("joints.reach", part="p_link2", point=[50, 0, 0], target=[100, 100, 0], preview=True, avoid=True)
    assert clean["chosen"]["why"] == "closest_to_current_without_collision"
    assert clean["collisions"] == []
    assert clean["values"][j1] == pytest.approx(90, abs=0.5)
    assert clean["collision_check"]["checked"] and clean["collision_check"]["approximate"]


def test_six_axis_arm_is_fast(rt, run, add):
    add("p_base", Box(10, 10, 10))
    run("joints.create", type="fixed", child="p_base")
    axes = [[0, 0, 1], [0, 1, 0], [0, 0, 1], [0, 1, 0], [0, 0, 1], [0, 1, 0]]
    parent = "p_base"
    joints = []
    x = 0.0
    for i in range(6):
        add(f"p_l{i}", Box(40, 4, 4), pos=(x + 20, 0, 0))
        j = run("joints.create", type="revolute", parent=parent, child=f"p_l{i}", origin=[x, 0, 0], axis=axes[i],
                limits={"lower": -170, "upper": 170})["joint"]["id"]
        joints.append(j)
        parent, x = f"p_l{i}", x + 40
    # Un destino conocido: se mueve a una configuración y se pide volver al punto desde cero.
    for j, value in zip(joints, [15, -25, 35, -20, 10, 40], strict=True):
        run("joints.set_value", joint=j, value=value)

    doc = rt.project.document
    part = doc.parts["p_l5"]
    m = pose_matrix(part.pose)
    point = m[:3, :3] @ np.array([20.0, 0, 0]) + m[:3, 3]
    run("joints.reset")
    elapsed = math.inf
    for _ in range(3):  # La mejor de tres: otra tarea del equipo no debe contar como lentitud del buscador
        start = time.monotonic()
        out = run("joints.reach", part="p_l5", point=[20, 0, 0], target=point.tolist(), preview=True)
        elapsed = min(elapsed, time.monotonic() - start)
    assert out["error_mm"] < 0.05 and elapsed < 0.5 * SLOW, (elapsed, out["error_mm"], out["values"])


def test_bad_inputs_are_explained(rt, run, add, fail):
    arm2(rt, run, add)
    assert fail("joints.reach", part="p_link2", target=[0, 0, 0])["code"] == "params_invalid"
    assert fail("joints.reach", part="p_link2", point=[0, 0, 0], face="x", target=[0, 0, 0])["code"] == "params_invalid"
    assert fail("joints.reach", part="p_link2", point=[0, 0, 0])["code"] == "params_invalid"
    assert fail("joints.reach", part="p_link2", point=[0, 0, 0], target=[0, 0, 0], path=[[1, 0, 0]])["code"] == "params_invalid"
    assert fail("joints.reach", part="p_link2", point=[0, 0, 0], target=[0, 0, 0], orientation=[0, 0, 0, 0])["code"] == "params_invalid"
    assert fail("joints.reach", part="p_base", point=[0, 0, 0], target=[1, 0, 0])["code"] in ("reach_fixed", "params_invalid")


def test_random_arms_go_back_where_they_were(add, run, rt):
    """Brazos de 2 a 7 juntas al azar: se mueven, se apunta dónde quedó un punto, vuelven a cero y tienen que saber regresar.
    El resultado se mide en la pose de la pieza, no con lo que dice el buscador."""
    rng = np.random.default_rng(5)
    local = np.array([30.0, 5.0, -7.0])
    for arm in range(8):
        if arm:
            run("project.new", discard=True)
        last, at = add(f"base{arm}", Box(10, 10, 10)), np.zeros(3)
        run("joints.create", type="fixed", child=last)
        for i in range(int(rng.integers(2, 8))):
            at = at + rng.uniform(-60, 60, 3)
            part = add(f"a{arm}_{i}", Box(8, 8, 8), pos=tuple(at))
            slide, axis = rng.random() < 0.25, rng.normal(size=3)
            reach = 60 if slide else 150
            run("joints.create", type="slider" if slide else "revolute", parent=last, child=part, origin=at.tolist(),
                axis=(axis / np.linalg.norm(axis)).tolist(), limits={"lower": -reach, "upper": reach})
            last = part
        joints = [j for j in rt.project.document.joints.values() if j.type != "fixed"]
        for oriented in (False, True):
            for j in joints:
                run("joints.set_value", joint=j.id, value=float(rng.uniform(j.limits.lower, j.limits.upper)))
            goal = pose_matrix(rt.project.document.parts[last].pose)
            target = goal[:3, :3] @ local + goal[:3, 3]
            quat = list(rt.project.document.parts[last].pose.quat)
            run("joints.reset")
            run("joints.reach", part=last, point=local.tolist(), target=target.tolist(), **({"orientation": quat} if oriented else {}))
            got = pose_matrix(rt.project.document.parts[last].pose)
            assert np.linalg.norm(got[:3, :3] @ local + got[:3, 3] - target) < 0.06, (arm, oriented)
            assert not oriented or np.abs(got[:3, :3] - goal[:3, :3]).max() < 2e-3, arm
            assert all(j.limits.lower - 1e-6 <= rt.project.document.joints[j.id].value <= j.limits.upper + 1e-6 for j in joints)
            run("joints.reset")
