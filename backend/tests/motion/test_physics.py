"""La física contra soluciones analíticas. `-s` imprime las cifras medidas y las teóricas."""

from __future__ import annotations

import math

import numpy as np
import pytest
from build123d import Box, Pos
from scipy.special import ellipk

from agent3d.plugins.motion.simulate import decode

G = 9.81


def series(rt, summary, joint, key):
    run = decode(rt.project.results[f"motion/{summary['run']}"])
    col = next(i for i, c in enumerate(run.head["channels"]) if c["joint"] == joint and c["key"] == key)
    return run.times.astype(float), run.series[:, col].astype(float)


def poses(rt, summary, pid):
    run = decode(rt.project.results[f"motion/{summary['run']}"])
    return run.times.astype(float), run.poses[:, run.head["parts"].index(pid)].astype(float)


def report(name, measured, expected, unit):
    print(f"\n{name}: medido {measured:.6g} {unit}, analítico {expected:.6g} {unit}, error {abs(measured / expected - 1) * 100:.3f} %")


def test_free_fall(rt, add, sim):
    add("p_a", Box(20, 20, 20), pos=(0, 0, 3000))
    s = sim(duration=0.7)
    t, p = poses(rt, s, "p_a")
    drop, expected = 3000 - p[-1, 2], 0.5 * G * t[-1] ** 2 * 1000
    report("Caída libre 0,7 s", drop, expected, "mm")
    assert drop == pytest.approx(expected, rel=2e-3)
    assert s["parts"][0]["turned_deg"] < 0.01


def pendulum(run, add, length=200.0, degrees=0.0, **joint):
    """Barra esbelta que gira por un extremo; arranca a `degrees` de la vertical."""
    add("p_bar", Pos(0, 0, -length / 2) * Box(10, 10, length))
    out = run("joints.create", type="revolute", child="p_bar", origin=[0, 0, 0], axis=[0, 1, 0], **joint)["joint"]
    if degrees:
        run("joints.set_value", joint=out["id"], value=degrees)
    # I respecto al pivote de un prisma: m(L²/3 + a²/12), con L en m
    return out["id"], (length**2 / 3 + 10**2 / 12) / (length / 2) / 1000


@pytest.mark.parametrize("amplitude", [3.0, 60.0])
def test_pendulum_period(rt, run, add, sim, amplitude):
    jid, equivalent = pendulum(run, add, degrees=amplitude)
    s = sim(duration=6, floor=False, fps=240)
    t, q = series(rt, s, jid, "value")
    down = np.where((q[:-1] > 0) & (q[1:] <= 0))[0]
    cross = t[down] + (t[down + 1] - t[down]) * q[down] / (q[down] - q[down + 1])
    period = float(np.diff(cross).mean())
    # Periodo exacto a cualquier amplitud, con la integral elíptica completa
    expected = 4 * math.sqrt(equivalent / G) * float(ellipk(math.sin(math.radians(amplitude) / 2) ** 2))
    report(f"Péndulo a {amplitude:g}°", period, expected, "s")
    assert period == pytest.approx(expected, rel=2e-3)


def test_energy_is_conserved_without_damping(rt, run, add, sim):
    pendulum(run, add, degrees=90)
    s = sim(duration=10, floor=False)
    _, e = series(rt, s, "", "energy")
    mass = 10 * 10 * 200 * 1e-9 * 7850
    swing = mass * G * 0.1  # energía que va y viene, J
    print(f"\nEnergía: deriva máxima {np.abs(e - e[0]).max():.3e} J de {swing:.3e} J ({np.abs(e - e[0]).max() / swing * 100:.3f} %)")
    assert np.abs(e - e[0]).max() < 0.005 * swing
    assert not any("ganó" in w for w in s["warnings"])


@pytest.mark.parametrize("angle", [15.0, 35.0])
def test_block_on_incline(rt, run, add, sim, angle):
    """Con mu = 0,5 el ángulo de rozamiento es 26,57°: a 15° se queda y a 35° baja con a = g (sen - mu cos)."""
    a = math.radians(angle)
    q = (0, math.sin(a / 2), 0, math.cos(a / 2))  # baja hacia +X
    normal = np.array([math.sin(a), 0, math.cos(a)])
    add("p_ramp", Box(2000, 200, 20), quat=q, material="steel")
    add("p_block", Box(40, 40, 20), pos=tuple(normal * 20.0), quat=q, material="steel")
    s = sim(duration=0.6, anchors=["p_ramp"], floor=False)
    t, p = poses(rt, s, "p_block")
    slid = float(np.linalg.norm(p[-1, :3] - p[0, :3]))
    if angle < 26.5:
        print(f"\nPlano a {angle:g}°: se mueve {slid:.4f} mm (analítico: 0)")
        assert slid < 0.3
        return
    expected = 0.5 * G * (math.sin(a) - 0.5 * math.cos(a)) * t[-1] ** 2 * 1000
    report(f"Plano a {angle:g}°, recorrido", slid, expected, "mm")
    assert slid == pytest.approx(expected, rel=0.01)


def test_static_torque_of_horizontal_arm(rt, run, add, sim):
    add("p_arm", Pos(100, 0, 0) * Box(200, 20, 10))
    jid = run("joints.create", type="revolute", child="p_arm", origin=[0, 0, 0], axis=[0, 1, 0],
              motor={"kind": "position", "target": 0})["joint"]["id"]
    s = sim(duration=1.5, floor=False)
    j = next(x for x in s["joints"] if x["id"] == jid)
    mass = 200 * 20 * 10 * 1e-9 * 7850
    torque, motor = mass * G * 0.1, j["end_torque_Nm"]
    report("Par estático del brazo", motor, torque, "N·m")
    report("Fuerza en el apoyo", j["end_force_N"], mass * G, "N")
    assert motor == pytest.approx(torque, rel=5e-3)
    assert j["end_force_N"] == pytest.approx(mass * G, rel=5e-3)
    _, effort = series(rt, s, jid, "motor")
    assert abs(effort[-1]) == pytest.approx(torque, rel=5e-3)
    assert abs(j["end"]) < 0.1  # el motor apenas cede


def test_external_load_and_simply_supported_beam(rt, run, add, sim):
    """Viga con dos apoyos (lazo cerrado): cada uno lleva la mitad del peso y la mitad de la carga centrada."""
    add("p_beam", Pos(150, 0, 0) * Box(300, 20, 20))
    a = run("joints.create", type="revolute", child="p_beam", origin=[0, 0, 0], axis=[0, 1, 0])["joint"]["id"]
    b = run("joints.create", type="pin_slot", child="p_beam", origin=[300, 0, 0], axis=[0, 1, 0], axis2=[1, 0, 0])["joint"]["id"]
    s = sim(duration=1, floor=False)
    weight = 300 * 20 * 20 * 1e-9 * 7850 * G
    ends = {j["id"]: j["end_force_N"] for j in s["joints"]}
    report("Reacción del apoyo A", ends[a], weight / 2, "N")
    report("Reacción del apoyo B (cierra el lazo)", ends[b], weight / 2, "N")
    assert ends[a] == pytest.approx(weight / 2, rel=0.01) and ends[b] == pytest.approx(weight / 2, rel=0.01)
    # Sin `point` la carga va al centro de masas y se reparte; sobre el apoyo A, la lleva entera ese apoyo.
    for extra, more_a, more_b in (({}, 25, 25), ({"point": [0, 0, 0]}, 50, 0)):
        s = sim(duration=1, floor=False, loads=[{"part": "p_beam", "force": [0, 0, -50], **extra}])
        ends = {j["id"]: j["end_force_N"] for j in s["joints"]}
        assert ends[a] == pytest.approx(weight / 2 + more_a, rel=0.01) and ends[b] == pytest.approx(weight / 2 + more_b, rel=0.01)


def test_viscous_and_dry_friction(rt, run, add, sim):
    """Carro horizontal lanzado a 500 mm/s: con amortiguamiento decae como exp(-ct/m); con fricción seca, a ritmo constante."""
    add("p_car", Box(50, 50, 50), density=8000)  # 1 kg
    jid = run("joints.create", type="slider", child="p_car", origin=[0, 0, 0], axis=[1, 0, 0], damping=2.0)["joint"]["id"]
    s = sim(duration=1, floor=False, initial=[{"joint": jid, "velocity": 500}])
    _, v = series(rt, s, jid, "velocity")
    report("Freno viscoso, v(1 s)", v[-1], 500 * math.exp(-2), "mm/s")
    assert v[-1] == pytest.approx(500 * math.exp(-2), rel=5e-3)
    run("joints.update", joint=jid, damping=0, friction=0.4)
    s = sim(duration=1, floor=False, initial=[{"joint": jid, "velocity": 500}])
    t, v = series(rt, s, jid, "velocity")
    report("Freno seco, v(1 s)", v[-1], 500 - 400 * t[-1], "mm/s")
    assert v[-1] == pytest.approx(100, abs=2)


def test_joint_limit_and_friction_mix(rt, run, add, sim):
    add("p_car", Box(20, 20, 20))
    jid = run("joints.create", type="slider", child="p_car", origin=[0, 0, 0], axis=[0, 0, 1],
              limits={"lower": -30, "upper": 10})["joint"]["id"]
    s = sim(duration=1, floor=False)
    j = next(x for x in s["joints"] if x["id"] == jid)
    assert j["end"] == pytest.approx(-30, abs=0.05) and j["hit_limit"] == "lower"


def test_progress_names_the_part_being_prepared(rt, run, add, tmp_path):
    """La primera simulación calcula las formas de choque: se dice cuántas van, y la barra no retrocede."""
    rt.jobs.cache_dir = tmp_path / "vacia"
    add("p_ele", Box(40, 40, 10) - Pos(10, 10, 0) * Box(40, 40, 10), name="Escuadra")
    add("p_dado", Box(10, 10, 10), pos=(0, 0, 60), name="Dado")
    seen = []
    announce = rt.jobs.announce
    rt.jobs.announce = lambda info: (seen.append((info.progress, info.message)), announce(info))
    assert rt.jobs.wait(run("motion.simulate", duration=0.1).id, 120).status == "done"
    shapes = [m for _, m in seen if m.startswith("Formas de choque")]
    assert shapes[0].startswith("Formas de choque: 0 de 2 piezas") and any("1 de 2" in m and ("«Escuadra»" in m or "«Dado»" in m) for m in shapes)
    done = [f for f, _ in seen if f is not None]
    assert done == sorted(done)
