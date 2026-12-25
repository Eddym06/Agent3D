"""Contacto por la forma real: engranajes, cremallera, leva y trinquete sin acoples que los guíen."""

from __future__ import annotations

import math
import time

import pytest
from build123d import Box, Cylinder, Edge, Face, Location, Pos, Solid, Vector, Wire

from agent3d.core.runtime import REPO
from agent3d.plugins.motion.simulate import decode


def _without_couplings(text: str) -> str:
    return "\n".join(line for line in text.splitlines() if not line.strip().startswith("couple "))


def _values_at(rt, summary, t, joints):
    run = decode(rt.project.results[f"motion/{summary['run']}"])
    at = {(c["joint"], c["key"]): i for i, c in enumerate(run.head["channels"])}
    frame = int(abs(run.times - t).argmin())
    return {j.name: float(run.series[frame, at[(j.id, "value")]]) for j in joints}, float(run.times[frame])


def test_reducer_without_couplings_transmits_and_is_fast(rt, run, sim):
    """La reductora sin `couple` transmite por sus dientes en los dos sentidos, al invertir, y en vivo va rápida."""
    source = _without_couplings((REPO / "examples" / "forgedown" / "reductora.forge").read_text(encoding="utf-8"))
    begun = time.monotonic()
    made = run("forge.create", source=source)
    assert not rt.project.document.couplings
    parts = {x["piece"]: x["part"] for x in made["pieces"]}
    joints = {j.name: j for j in rt.project.document.joints.values()}
    # Preparar la reductora entera (geometría, partición y modelo) cuesta menos de 15 s.
    quick = sim(duration=0.1, anchors=[parts["base"]])
    assert time.monotonic() - begun < 15.0
    assert quick["stable"] and quick["contact_error_mm"] is not None and quick["contact_error_mm"] <= 0.01
    assert quick["approximate_contacts"] == []

    gap, module = 0.1, 2.0  # mm: holgura de cada diente y módulo del ejemplo
    juego = 2 * gap  # mm de juego circular entre dos dientes que engranan
    radius = module * 40 / 2  # mm: radio de paso de la rueda grande y de la salida

    points = [{"t": 0, "value": 0}, {"t": 0.8, "value": 60}, {"t": 1.6, "value": 60},
              {"t": 2.4, "value": -60}, {"t": 3.2, "value": -60}, {"t": 4.0, "value": 60}, {"t": 4.8, "value": 60}]
    s = sim(duration=5.0, anchors=[parts["base"]], targets=[
        {"joint": joints["g_entrada"].id, "kind": "position", "points": points, "max_force": 1.0}])
    assert s["stable"], s["warnings"]
    for t, ideal in ((1.5, {"g_inter": -30.0, "g_salida": 15.0}), (3.1, {"g_inter": 30.0, "g_salida": -15.0}),
                     (4.7, {"g_inter": -30.0, "g_salida": 15.0})):
        got, when = _values_at(rt, s, t, list(rt.project.document.joints.values()))
        assert got["g_entrada"] == pytest.approx(ideal["g_inter"] * -2, abs=0.5), when
        for name in ("g_inter", "g_salida"):
            error_mm = abs(math.radians(got[name] - ideal[name])) * radius
            print(f"\nReductora t={when:.2f}s {name}: {got[name]:.3f}°, error {error_mm:.4f} mm de {juego} mm de juego")
            assert error_mm < juego, (name, got[name], ideal[name], error_mm)

    job = run("motion.live_start", anchors=[parts["base"]])
    info = rt.jobs.wait(job.id, 120)
    assert info.status == "done", info.error
    try:
        run("motion.live_drive", joint=joints["g_entrada"].id, value=60, seconds=1.0, max_force=1.0)
        spent = time.monotonic()
        out = run("motion.live_read", seconds=0.5)
        spent = time.monotonic() - spent
        assert not out.get("broken") and spent < 1.0, spent  # 0,5 s simulados en menos de 1 s: más del doble de tiempo real
        got = {j["name"]: j["value"] for j in out["joints"]}
        assert abs(math.radians(got["g_inter"] + 30.0)) * radius < juego
        assert abs(math.radians(got["g_salida"] - 15.0)) * radius < juego
    finally:
        run("motion.live_control", action="stop")


RACK = """forgedown 1
assembly "Piñón y cremallera" {
  material pla
  let modulo = 2 mm
  let d_pinon = 20
  let d_crema = 20
  let ancho = 6 mm
  let holgura = 0.1 mm
  piece base "Base" { p = add box [160, 120, 3] mm at [0, 0, 0] }
  piece pinon "Piñón" { r = add gear module modulo teeth d_pinon h ancho gap holgura bore 5 mm at [0, 0, 0] }
  piece crema "Cremallera" { r = add gear module modulo teeth d_crema h ancho gap holgura rack at [0, 0, 0] }
  place base at [0, 0, -5 mm]
  place pinon at [0, 0, 0]
  mesh malla = pinon.r crema.r
  joint g_pinon = revolute base pinon on pinon.r.bore limits -180 deg to 180 deg motor torque 1 Nm speed 60 deg/s
  joint g_crema = slider base crema axis y at [0, 0, 0] limits -50 mm to 50 mm
}"""


def test_pinion_and_rack_advance_by_pitch_radius(run, sim):
    """Sin acople, el piñón mueve la cremallera `m·z/2·θ`, con el juego de los dientes como tolerancia."""
    made = run("forge.create", source=RACK)
    assert not run("joints.list").get("couplings")
    parts = {x["piece"]: x["part"] for x in made["pieces"]}
    joints = {j["name"]: j["id"] for j in run("joints.list")["joints"]}
    module, teeth, gap = 2.0, 20, 0.1
    juego = 2 * gap
    for target in (60.0, -60.0):
        s = sim(duration=1.5, anchors=[parts["base"]], targets=[
            {"joint": joints["g_pinon"], "kind": "position", "value": target, "max_force": 1.0}])
        assert s["stable"], s["warnings"]
        end = {j["name"]: j["end"] for j in s["joints"]}
        ideal = module * teeth / 2 * math.radians(target)
        error_mm = abs(end["g_crema"] - ideal)
        print(f"\nPiñón y cremallera a {target:g}°: {end['g_crema']:.3f} mm, ideal {ideal:.3f} mm, error {error_mm:.4f} mm")
        assert error_mm < juego and end["g_pinon"] == pytest.approx(target, abs=0.5)


def test_eccentric_cam_moves_follower_and_gravity_returns_it(add, run, sim):
    """Leva excéntrica de radio 12 y eje a 4 mm: la carrera es 2·4 = 8 mm; el seguidor baja por gravedad."""
    cam = add("p_cam", Pos(4, 0, 0) * Cylinder(12, 6))
    follow = add("p_fol", Box(10, 20, 6), pos=(21, 0, 0))
    run("joints.create", type="revolute", child=cam, origin=[0, 0, 0], axis=[0, 0, 1], name="giro")
    run("joints.create", type="slider", child=follow, origin=[0, 0, 0], axis=[1, 0, 0], name="avance")
    joints = {j["name"]: j["id"] for j in run("joints.list")["joints"]}
    stroke = 2 * 4.0  # mm: diferencia entre el radio máximo y el mínimo de la leva
    s = sim(duration=2.0, floor=False, gravity=(-9.81, 0, 0), targets=[
        {"joint": joints["giro"], "kind": "position", "value": 180, "max_force": 2.0}])
    assert s["stable"], s["warnings"]
    end = {j["name"]: j["end"] for j in s["joints"]}
    assert end["avance"] == pytest.approx(-stroke, abs=0.2)
    assert any({c["a"], c["b"]} == {"p_cam", "p_fol"} for c in s["contacts"])
    back = sim(duration=2.0, floor=False, gravity=(-9.81, 0, 0), targets=[
        {"joint": joints["giro"], "kind": "position", "value": 0, "max_force": 2.0}])
    assert back["stable"]
    assert {j["name"]: j["end"] for j in back["joints"]}["avance"] == pytest.approx(0, abs=0.2)


def _ratchet_shapes():
    teeth, step, root, tip = 6, 2 * math.pi / 6, 9.0, 14.0
    phase = math.pi / 2 - 0.40 * step - math.radians(20)
    points = []
    for i in range(teeth):
        a = phase + i * step
        for fraction, radius in ((-0.30, root), (0.05, tip), (0.10, root), (0.40, root)):
            angle = a + fraction * step
            points.append((radius * math.cos(angle), radius * math.sin(angle)))
    edges = [Edge.make_line(Vector(*points[i], 0), Vector(*points[(i + 1) % len(points)], 0)) for i in range(len(points))]
    face = Face(Wire(edges))
    face = face if face.normal_at().Z > 0 else -face
    wheel = Solid.extrude(face, Vector(0, 0, 6))
    pawl = Box(4, 11.95, 6).moved(Location((0, 17.975, 3)))
    return wheel, pawl, 23.95


def test_ratchet_turns_one_way_and_blocks_the_other(add, run, sim):
    """Un trinquete de 6 dientes: el resorte del gatillo lo hace subir por la rampa y lo clava en la cara dura."""
    wheel, pawl, pivot = _ratchet_shapes()
    w = add("p_wheel", wheel)
    p = add("p_pawl", pawl)
    run("joints.create", type="revolute", child=w, origin=[0, 0, 0], axis=[0, 0, 1], name="rueda")
    run("joints.create", type="revolute", child=p, origin=[0, pivot, 0], axis=[0, 0, 1],
        limits={"lower": -40, "upper": 0},
        motor={"kind": "position", "target": 0, "stiffness": 0.02, "max_force": 0.05}, name="gatillo")
    joints = {j["name"]: j["id"] for j in run("joints.list")["joints"]}
    free = sim(duration=2.0, floor=False, gravity=(0, 0, -9.81), targets=[
        {"joint": joints["rueda"], "kind": "position", "value": 90, "max_force": 1.0}])
    assert free["stable"], free["warnings"]
    turned = {j["name"]: j["end"] for j in free["joints"]}["rueda"]
    assert turned > 80
    blocked = sim(duration=2.0, floor=False, gravity=(0, 0, -9.81), targets=[
        {"joint": joints["rueda"], "kind": "position", "value": -90, "max_force": 1.0}])
    assert blocked["stable"], blocked["warnings"]
    held = {j["name"]: j["end"] for j in blocked["joints"]}["rueda"]
    print(f"\nTrinquete: gira {turned:.1f}° en un sentido y se queda en {held:.1f}° en el otro")
    assert abs(held) < 15


def test_overlapping_parts_are_warned_not_silent(add, run, sim):
    """Si dos piezas del mecanismo empiezan metidas, se dice qué pareja no se empujará por ahí."""
    add("p_a", Box(20, 20, 10))
    add("p_b", Box(20, 20, 10), pos=(10, 0, 0))
    for pid in ("p_a", "p_b"):
        run("joints.create", type="revolute", child=pid, origin=[0, 0, 0], axis=[0, 0, 1])
    s = sim(duration=0.2, floor=False)
    assert any("empiezan metidas" in w for w in s["warnings"]) or not s["stable"]
