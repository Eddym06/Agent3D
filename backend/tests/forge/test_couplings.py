"""Uniones ball y cylindrical, motores, engranes colocados y acoples entre uniones."""

from __future__ import annotations

import math
import pathlib

import numpy as np
import pytest
from build123d import Face, Location, Plane, Shape, Wire
from nanocct.BRepAlgoAPI import BRepAlgoAPI_Common

from agent3d.core.errors import A3DError
from agent3d.plugins.forge import engine, helping, with_params
from agent3d.plugins.forge.ops import gears
from agent3d.plugins.forge.registry import FUNCS
from agent3d.plugins.forge.units import LENGTH, Q

ROOT = pathlib.Path(__file__).parents[3]
PI = math.pi
BASE = '''  piece base "Base" { p = add box [20, 20, 3] mm at [0, 0, 0] }
  place base at [0, 0, -10 mm]
'''


def make(body: str, params=None, **more):
    return engine.make_assembly(f'forgedown 1\nassembly "Prueba" {{\n{body}\n}}', params, **more)


def fails(body: str, **more) -> A3DError:
    with pytest.raises(A3DError) as caught:
        make(body, **more)
    return caught.value


def sample(name: str) -> str:
    return (ROOT / "examples/forgedown" / f"{name}.forge").read_text(encoding="utf-8")


def common_area(a, b) -> float:
    job = BRepAlgoAPI_Common(a.wrapped, b.wrapped)
    job.Build()
    shape = Shape.cast(job.Shape())
    return float(sum(f.area for f in shape.faces())) if shape is not None else 0.0


def gear_profile(gear: engine.GearOut) -> Face:
    """La sección plana exacta del engranaje en sus propios ejes (sin agujero, que no cambia el contorno de fuera)."""
    if gear.kind == "wheel":
        return Face(gears.outline(gears.wheel(gear.module, gear.teeth, gear.pressure, gear.gap, gear.shift)))
    if gear.kind == "rack":
        return Face(gears.rack_outline(gears.rack(gear.module, gear.teeth, gear.pressure, gear.gap, 2 * gear.module if gear.back is None else gear.back)))
    crown = gears.ring(gear.module, gear.teeth, gear.pressure, gear.gap, float(gear.outer))
    hole = Face(gears.ring_outline(crown))
    outer = Face(Wire.make_circle(crown.outer / 2, Plane((0, 0, 0))))
    return Face(outer.outer_wire(), [hole.outer_wire()])


def poly_of_face(face: Face) -> np.ndarray:
    """Polígono que sigue el borde de la sección: la de fuera o, en una corona, la de su hueco dentado."""
    wires = list(face.inner_wires()) or [face.outer_wire()]
    wire = wires[0]
    pts = []
    for edge in wire.edges():
        n = 2 if edge.geom_type.name == "LINE" else 5
        for k in range(n):
            p = edge.position_at(k / n)
            pts.append((float(p.X), float(p.Y)))
    return np.array(pts, float)


def gear_profiles(out: engine.AssemblyResult) -> list[tuple[str, engine.GearOut, Face, np.ndarray, np.ndarray]]:
    rows = []
    for piece in out.pieces:
        for gear in piece.gears:
            frame = np.array(gear.frames[0], float).reshape(4, 4)
            face = gear_profile(gear)
            rows.append((piece.name, gear, face, piece.matrix @ frame, poly_of_face(face)))
    return rows


def placed_profile(base: np.ndarray, move: np.ndarray, face: Face) -> Face:
    m = move @ base
    flat = np.eye(4)
    flat[:3, :3], flat[:3, 3] = m[:3, :3], (m[0, 3], m[1, 3], 0.0)
    return face.moved(Location(engine.transform(flat)))


def _inside(poly: np.ndarray, point: np.ndarray) -> bool:
    x, y = point
    x2, y2 = poly[:, 0], poly[:, 1]
    nx, ny = np.roll(x2, -1), np.roll(y2, -1)
    crosses = ((y2 > y) != (ny > y)) & (x < (nx - x2) * (y - y2) / np.where(ny == y2, 1e-30, ny - y2) + x2)
    return bool(np.count_nonzero(crosses) % 2)


def polygons_cross(a: np.ndarray, b: np.ndarray) -> bool:
    """¿Se cruzan de verdad los bordes de dos polígonos? Tocar en un punto no cuenta."""
    a0, a1 = a, np.roll(a, -1, axis=0)
    b0, b1 = b, np.roll(b, -1, axis=0)
    d1 = (a1 - a0)[:, None, :]
    d2 = (b1 - b0)[None, :, :]
    cross = lambda u, v: u[..., 0] * v[..., 1] - u[..., 1] * v[..., 0]  # noqa: E731
    den = cross(d1, d2)
    diff = b0[None, :, :] - a0[:, None, :]
    t = cross(diff, d2) / np.where(np.abs(den) < 1e-15, 1e-15, den)
    u = cross(diff, d1) / np.where(np.abs(den) < 1e-15, 1e-15, den)
    hit = (np.abs(den) > 1e-12) & (t > 1e-9) & (t < 1 - 1e-9) & (u > 1e-9) & (u < 1 - 1e-9)
    return bool(hit.any())


def assert_profiles_do_not_overlap(profiles, moves: dict[str, np.ndarray], pairs: list[tuple[str, str]] | None = None,
                                   tolerance: float = 1e-4, exact: bool = False) -> float:
    """Corta las secciones planas de los engranajes: dos extrusores de la misma altura se cortan si sus secciones se pisan.
    `exact` hace el corte booleano de las caras; si no, sigue sus bordes muestreados, más rápido."""
    worst = 0.0
    chosen = [(i, j) for i in range(len(profiles)) for j in range(i + 1, len(profiles))
              if profiles[i][0] != profiles[j][0] and (pairs is None or (profiles[i][0], profiles[j][0]) in pairs or (profiles[j][0], profiles[i][0]) in pairs)]
    for i, j in chosen:
        pi, gi, fi, bi, polyi = profiles[i]
        pj, gj, fj, bj, polyj = profiles[j]
        ma, mb = moves.get(pi, np.eye(4)) @ bi, moves.get(pj, np.eye(4)) @ bj
        za = sorted((ma[2, 3], ma[2, 3] + ma[2, 2] * gi.height))
        zb = sorted((mb[2, 3], mb[2, 3] + mb[2, 2] * gj.height))
        if min(za[1], zb[1]) - max(za[0], zb[0]) <= 1e-6:
            continue
        if exact:
            fa = placed_profile(bi, moves.get(pi, np.eye(4)), fi)
            fb = placed_profile(bj, moves.get(pj, np.eye(4)), fj)
            ba, bb = fa.bounding_box(), fb.bounding_box()
            if ba.max.X <= bb.min.X or bb.max.X <= ba.min.X or ba.max.Y <= bb.min.Y or bb.max.Y <= ba.min.Y:
                continue
            shared = common_area(fa, fb)
            worst = max(worst, shared)
            assert shared < tolerance, f"«{pi}.{gi.step}» y «{pj}.{gj.step}» se cortan: {shared:g} mm²"
        else:
            ra, rb = ma[:2, :2], mb[:2, :2]
            ta, tb = ma[:2, 3], mb[:2, 3]
            pa, pb = polyi @ ra.T + ta, polyj @ rb.T + tb
            if pa[:, 0].max() <= pb[:, 0].min() or pb[:, 0].max() <= pa[:, 0].min() or pa[:, 1].max() <= pb[:, 1].min() or pb[:, 1].max() <= pa[:, 1].min():
                continue
            hit = polygons_cross(pa, pb)
            if not hit and gi.kind != "ring" and gj.kind != "ring":
                hit = _inside(pa, pb[0]) or _inside(pb, pa[0])
            assert not hit, f"«{pi}.{gi.step}» y «{pj}.{gj.step}» se cortan en su sección"
    return worst


def rotate_about(origin, axis, degrees: float) -> np.ndarray:
    a = np.asarray(axis, float)
    a = a / np.linalg.norm(a)
    th = math.radians(degrees)
    k = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]], float)
    r = np.eye(3) + math.sin(th) * k + (1 - math.cos(th)) * (k @ k)
    m = np.eye(4)
    o = np.asarray(origin, float)
    m[:3, :3], m[:3, 3] = r, o - r @ o
    return m


def joint_matrix(joints: list[engine.JointOut], child: str, value: float) -> np.ndarray:
    joint = next(j for j in joints if j.child == child)
    if joint.type == "slider":
        m = np.eye(4)
        m[:3, 3] = np.asarray(joint.axis, float) * value
        return m
    return rotate_about(joint.origin, joint.axis, value)


def placed_shape(piece, joints: list[engine.JointOut], value: float = 0.0):
    """La forma de una pieza con su unión movida `value` (grados o mm) alrededor de su eje en el conjunto."""
    return piece.body.shape.moved(Location(engine.transform(joint_matrix(joints, piece.name, value) @ piece.matrix)))


# --- Uniones ball y cylindrical, con sus topes ------------------------------------------------


def test_ball_and_cylindrical_keep_limits_and_motor():
    body = BASE + '''  piece a "A" { c = add cylinder d 8 mm h 10 mm at [0, 0, 0] }
  piece b "B" { c = add cylinder d 8 mm h 10 mm at [0, 0, 0] }
  place a at [0, 0, 0]
  place b at [20 mm, 0, 0]
  joint r = ball base a at [0, 0, 5 mm] limits -30 deg to 40 deg
  joint c = cylindrical base b axis z at [20 mm, 0, 0] limits -90 deg to 90 deg slide -2 mm to 6 mm motor torque 1.5 Nm speed 45 deg/s
'''
    out = make(body)
    ball, cyl = out.joints
    assert ball.type == "ball" and ball.limits == (-30.0, 40.0) and ball.limits2 is None and ball.motor is None
    assert ball.origin == pytest.approx((0, 0, 5))
    assert cyl.type == "cylindrical" and cyl.limits == (-90.0, 90.0) and cyl.limits2 == (-2.0, 6.0)
    assert cyl.motor is not None and cyl.motor.kind == "velocity"
    assert cyl.motor.target == pytest.approx(45.0) and cyl.motor.max_force == pytest.approx(1.5)
    assert out.pieces[1].body.volume == pytest.approx(PI * 4**2 * 10)
    assert out.pieces[2].body.volume == pytest.approx(PI * 4**2 * 10)


def test_slider_motor_is_a_force_and_speed_in_mm():
    body = BASE + '''  piece a "A" { c = add box [5, 5, 5] mm at [0, 0, 0] }
  piece b "B" { c = add box [5, 5, 5] mm at [0, 0, 0] }
  place a at [0, 0, 0]
  place b at [20 mm, 0, 0]
  joint s = slider base a axis x at [0, 0, 0] limits 0 mm to 5 mm motor force 20 N speed 30 mm/s
'''
    joint = make(body).joints[0]
    assert joint.motor.kind == "velocity" and joint.motor.target == pytest.approx(30.0)
    assert joint.motor.max_force == pytest.approx(20.0)


def test_new_joints_refuse_what_does_not_fit():
    base = BASE + '''  piece a "A" { c = add box [5, 5, 5] mm at [0, 0, 0] }
  piece b "B" { c = add box [5, 5, 5] mm at [0, 0, 0] }
  place a at [0, 0, 0]
  place b at [20 mm, 0, 0]
  @j@
'''
    assert "no admite motor" in fails(base.replace("@j@", "joint x = ball a b at [0, 0, 0] motor torque 1 Nm speed 10 deg/s")).message
    assert "no admite topes" in fails(base.replace("@j@", "joint x = fixed a b limits 0 mm to 1 mm")).message
    assert "solo una unión cylindrical" in fails(base.replace("@j@", "joint x = revolute a b axis z at [0, 0, 0] slide 0 mm to 5 mm")).message
    assert "tope de abajo" in fails(base.replace("@j@", "joint x = cylindrical a b axis z at [0, 0, 0] slide 5 mm to 1 mm")).message
    assert "necesita su eje" in fails(base.replace("@j@", "joint x = cylindrical a b at [0, 0, 0]")).message
    assert "necesita su punto" in fails(base.replace("@j@", "joint x = ball a b")).message
    assert "torque, no force" in fails(base.replace("@j@", "joint x = revolute a b axis z at [0, 0, 0] motor force 2 N speed 10 deg/s")).message
    assert "falta su velocidad" in fails(base.replace("@j@", "joint x = revolute a b axis z at [0, 0, 0] motor torque 2 Nm")).message
    assert "par en Nm" in fails(base.replace("@j@", "joint x = revolute a b axis z at [0, 0, 0] motor torque 2 N speed 10 deg/s")).message


def test_project_keeps_limits2_and_motor(rt, run):
    source = '''forgedown 1
assembly "Cilindro" {
  piece base "Base" { p = add box [20, 20, 3] mm at [0, 0, 0] }
  piece a "A" { c = add cylinder d 8 mm h 10 mm at [0, 0, 0] }
  place base at [0, 0, -10 mm]
  place a at [0, 0, 0]
  joint c = cylindrical base a axis z at [0, 0, 0] limits -45 deg to 45 deg slide 0 mm to 4 mm motor torque 2 Nm speed 90 deg/s
}'''
    run("project.new", name="p")
    made = run("forge.create", source=source)
    joint = rt.project.document.joints[made["joint_ids"]["c"]]
    assert joint.type == "cylindrical" and (joint.limits.lower, joint.limits.upper) == (-45, 45)
    assert (joint.limits2.lower, joint.limits2.upper) == (0, 4)
    assert joint.motor is not None and joint.motor.target == pytest.approx(90) and joint.motor.max_force == pytest.approx(2)


# --- Acoples y sus lazos ----------------------------------------------------------------------


def test_gear_couplings_signs_and_a_three_wheel_train():
    body = BASE + '''  piece a "A" { r = add gear module 1 mm teeth 20 h 4 mm bore 3 mm at [0, 0, 0] }
  piece b "B" { r = add gear module 1 mm teeth 30 h 4 mm bore 3 mm at [0, 0, 0] }
  piece c "C" { r = add gear module 1 mm teeth 40 h 4 mm bore 3 mm at [0, 0, 0] }
  place a at [0, 0, 0]
  mesh m1 = a.r b.r
  mesh m2 = b.r c.r
  joint ja = revolute base a on a.r.bore
  joint jb = revolute base b on b.r.bore
  joint jc = revolute base c on c.r.bore
  couple c1 = gear ja a.r jb b.r
  couple c2 = gear jb b.r jc c.r
'''
    out = make(body)
    assert [c.ratio for c in out.couplings] == pytest.approx([-20 / 30, -30 / 40])
    assert out.couplings[0].ratio * out.couplings[1].ratio == pytest.approx(20 / 40)


def test_a_loop_whose_ratios_do_not_close_is_refused():
    # Dos engranes devuelven el sentido de giro; una correa cruzada entre la primera y la última pide lo contrario.
    body = BASE + '''  piece a "A" { r = add gear module 1 mm teeth 20 h 4 mm bore 3 mm at [0, 0, 0] }
  piece b "B" { r = add gear module 1 mm teeth 20 h 4 mm bore 3 mm at [0, 0, 0] }
  piece c "C" { r = add gear module 1 mm teeth 20 h 4 mm bore 3 mm at [0, 0, 0] }
  place a at [0, 0, 0]
  mesh m1 = a.r b.r
  mesh m2 = b.r c.r
  joint ja = revolute base a on a.r.bore
  joint jb = revolute base b on b.r.bore
  joint jc = revolute base c on c.r.bore
  couple c1 = gear ja a.r jb b.r
  couple c2 = gear jb b.r jc c.r
  couple c3 = belt jc ja ratio @r@
'''
    assert len(make(body.replace("@r@", "1")).couplings) == 3
    body = body.replace("@r@", "-1")
    error = fails(body)
    assert "se contradicen en un lazo" in error.message and "producto" in error.message


def test_screw_belt_and_manual_ratio_are_data():
    body = BASE + '''  piece a "A" { r = add cylinder d 10 mm h 10 mm at [0, 0, 0] }
  piece b "B" { r = add cylinder d 10 mm h 10 mm at [0, 0, 0] }
  piece c "C" { r = add cylinder d 10 mm h 10 mm at [0, 0, 0] }
  place a at [0, 0, 0]
  place b at [20 mm, 0, 0]
  place c at [40 mm, 0, 0]
  joint ja = revolute base a axis z at [0, 0, 0]
  joint jb = slider base b axis x at [0, 0, 0]
  joint jc = revolute base c axis z at [40 mm, 0, 0]
  couple s = screw ja jb pitch 2 mm
  couple h = ratio ja jc 2
  couple m = belt jc ja ratio 0.5
'''
    out = make(body)
    kinds = {c.name: c for c in out.couplings}
    assert kinds["s"].kind == "screw" and kinds["s"].pitch == pytest.approx(2.0)
    assert kinds["s"].ratio == pytest.approx(2 / 360)
    assert kinds["h"].ratio == pytest.approx(2.0)
    assert kinds["m"].ratio == pytest.approx(0.5)
    assert "se contradicen" in fails(body.replace("ratio 0.5", "ratio 2")).message


def test_couplings_refuse_bad_roles_modules_and_self_loops():
    base = BASE + '''  piece a "A" { r = add gear module 1 mm teeth 20 h 4 mm bore 3 mm at [0, 0, 0] }
  piece b "B" { r = add gear module 2 mm teeth 20 h 4 mm bore 3 mm at [0, 0, 0] }
  place a at [0, 0, 0]
  place b at [40 mm, 0, 0]
  joint ja = revolute base a on a.r.bore
  joint jb = revolute base b on b.r.bore
  @c@
'''
    assert "módulos distintos" in fails(base.replace("@c@", "couple c = gear ja a.r jb b.r")).message
    assert "consigo misma" in fails(base.replace("@c@", "couple c = gear ja a.r ja a.r")).message
    no_gear = BASE + '''  piece a "A" { r = add box [6, 6, 6] mm at [0, 0, 0] }
  piece b "B" { r = add box [6, 6, 6] mm at [0, 0, 0] }
  place a at [0, 0, 0]
  place b at [20 mm, 0, 0]
  joint ja = revolute base a axis z at [0, 0, 0]
  joint jb = revolute base b axis z at [0, 0, 0]
  couple c = gear ja jb
'''
    assert "no tiene ningún engranaje" in fails(no_gear).message


# --- Colocar engranes engranados ---------------------------------------------------------------


def test_mesh_computes_axis_distance_and_first_turn():
    body = BASE + '''  piece a "A" { r = add gear module 2 mm teeth 20 h 6 mm bore 3 mm at [0, 0, 0] }
  piece b "B" { r = add gear module 2 mm teeth 40 h 6 mm bore 3 mm at [0, 0, 0] }
  place a at [0, 0, 0]
  mesh m = a.r b.r
'''
    out = make(body)
    assert out.meshes[0].distance == pytest.approx(60.0) and out.meshes[0].rotation_deg == pytest.approx(4.5)
    assert out.pieces[2].matrix[:3, 3] == pytest.approx((60, 0, 0))
    body2 = body.replace("  mesh m = a.r b.r\n", "  place b on gear a.r\n")
    out2 = make(body2)
    assert out2.pieces[2].matrix == pytest.approx(out.pieces[2].matrix)
    assert out2.meshes[0].distance == pytest.approx(60.0)


def test_mesh_with_internal_ring_and_profile_shift():
    ring = BASE + '''  piece p "P" { r = add gear module 2 mm teeth 36 h 6 mm bore 3 mm at [0, 0, 0] }
  piece k "K" { r = add gear module 2 mm teeth 48 h 6 mm internal outer 120 mm at [0, 0, 0] }
  place p at [0, 0, 0]
  mesh m = p.r k.r
'''
    assert make(ring).meshes[0].distance == pytest.approx(12.0)
    shifted = BASE + '''  piece a "A" { r = add gear module 2 mm teeth 12 shift 0.3 h 6 mm bore 3 mm at [0, 0, 0] }
  piece b "B" { r = add gear module 2 mm teeth 24 shift 0.3 h 6 mm bore 3 mm at [0, 0, 0] }
  place a at [0, 0, 0]
  mesh m = a.r b.r
'''
    want = FUNCS["axis_distance"].run(Q(2.0, LENGTH), Q(12.0), Q(24.0), Q(0.3), Q(0.3)).v
    assert make(shifted).meshes[0].distance == pytest.approx(want)
    internal_shift = BASE + '''  piece p "P" { r = add gear module 2 mm teeth 18 shift 0.3 h 6 mm gap 0.1 mm bore 3 mm at [0, 0, 0] }
  piece k "K" { r = add gear module 2 mm teeth 48 h 6 mm gap 0.1 mm internal outer 120 mm at [0, 0, 0] }
  place p at [0, 0, 0]
  mesh m = p.r k.r
'''
    closer = make(internal_shift)
    assert 29.0 < closer.meshes[0].distance < 30.0


def test_mesh_refuses_what_cannot_engage():
    two_rings = BASE + '''  piece a "A" { r = add gear module 2 mm teeth 48 h 4 mm internal outer 120 mm at [0, 0, 0] }
  piece b "B" { r = add gear module 2 mm teeth 52 h 4 mm internal outer 130 mm at [0, 0, 0] }
  place a at [0, 0, 0]
  mesh m = a.r b.r
'''
    assert "dos coronas" in fails(two_rings).message
    different = BASE + '''  piece a "A" { r = add gear module 2 mm teeth 20 h 4 mm bore 3 mm at [0, 0, 0] }
  piece b "B" { r = add gear module 3 mm teeth 20 h 4 mm bore 3 mm at [0, 0, 0] }
  place a at [0, 0, 0]
  mesh m = a.r b.r
'''
    assert "módulos distintos" in fails(different).message
    ambiguous = BASE + '''  piece a "A" { r = add gear module 2 mm teeth 20 h 4 mm bore 3 mm at [0, 0, 0] }
  piece b "B" {
    g1 = add gear module 2 mm teeth 30 h 4 mm bore 3 mm at [0, 0, 0]
    g2 = add gear module 2 mm teeth 40 h 4 mm bore 3 mm at [0, 0, 0]
  }
  place a at [0, 0, 0]
  place b at [70 mm, 0, 0]
  joint ja = revolute base a on a.r.bore
  joint jb = revolute base b on b.g1.bore
  couple c = gear ja jb
'''
    assert "tiene 2 engranajes" in fails(ambiguous).message and "b.g1" in fails(ambiguous).hint


# --- Las tres piezas que se dan por buenas ----------------------------------------------------


def test_two_stage_reducer_meshes_through_a_turn():
    source = sample("reductora")
    out = engine.make_assembly(source)
    joint = {j.name: j for j in out.joints}
    ratio = (40 * 40) / (20 * 20)
    assert out.couplings[0].ratio * out.couplings[1].ratio == pytest.approx(1 / ratio)
    # Cambiar los dientes cambia la relación y las distancias a la vez.
    changed = engine.make_assembly(with_params(source, {"d_ent": 24, "d_sal": 30}))
    assert changed.couplings[0].ratio * changed.couplings[1].ratio == pytest.approx(24 * 20 / (40 * 30))
    assert changed.meshes[0].distance == pytest.approx(2 * (24 + 40) / 2)
    profiles = gear_profiles(out)
    worst = 0.0
    for k in range(25):
        turn = k * 360 / 24
        one = out.couplings[0].ratio * turn
        two = out.couplings[0].ratio * out.couplings[1].ratio * turn
        moves = {"entrada": joint_matrix(out.joints, "entrada", turn), "intermedio": joint_matrix(out.joints, "intermedio", one),
                 "salida": joint_matrix(out.joints, "salida", two)}
        worst = max(worst, assert_profiles_do_not_overlap(profiles, moves, exact=k % 6 == 0))
    assert worst < 1e-4, f"la reductora se corta {worst:g} mm²"
    assert joint["g_entrada"].motor is not None


def test_planetary_meshes_through_a_turn():
    source = sample("planetario")
    out = engine.make_assembly(source)
    ratios = {(c.first, c.second): c.ratio for c in out.couplings}
    assert ratios[("g_sol", "g_p1")] == pytest.approx(-18 / 18)
    assert ratios[("g_p1", "g_corona")] == pytest.approx(18 / 54)
    assert abs(ratios[("g_sol", "g_p1")] * ratios[("g_p1", "g_corona")]) == pytest.approx(18 / 54)
    profiles = gear_profiles(out)
    worst = 0.0
    for k in range(25):
        turn = k * 360 / 18
        planet = ratios[("g_sol", "g_p1")] * turn
        crown = ratios[("g_sol", "g_p1")] * ratios[("g_p1", "g_corona")] * turn
        moves = {"sol": joint_matrix(out.joints, "sol", turn), "p1": joint_matrix(out.joints, "p1", planet),
                 "p2": joint_matrix(out.joints, "p2", planet), "p3": joint_matrix(out.joints, "p3", planet), "corona": joint_matrix(out.joints, "corona", crown)}
        worst = max(worst, assert_profiles_do_not_overlap(profiles, moves, [("sol", "p1"), ("p1", "corona")], exact=k % 6 == 0))
        if k == 0:
            worst = max(worst, assert_profiles_do_not_overlap(profiles, moves, [("sol", "p2"), ("p2", "corona"), ("sol", "p3"), ("p3", "corona")], exact=True))
    assert worst < 1e-4, f"el planetario se corta {worst:g} mm²"


def test_rack_pinion_gripper_opens_both_sides_at_once():
    source = sample("pinza_cremalleras")
    out = engine.make_assembly(source)
    by = {p.name: p for p in out.pieces}
    assert out.couplings[0].ratio == pytest.approx(out.couplings[1].ratio)
    profiles = gear_profiles(out)
    gaps = []
    for k in range(25):
        turn = -30 + 60 * k / 24
        slide = out.couplings[0].ratio * turn
        moves = {"pinon": joint_matrix(out.joints, "pinon", turn), "derecha": joint_matrix(out.joints, "derecha", slide),
                 "izquierda": joint_matrix(out.joints, "izquierda", slide)}
        assert_profiles_do_not_overlap(profiles, moves, [("pinon", "derecha"), ("pinon", "izquierda")], exact=k % 6 == 0)
        # Las dos mordazas están en x opuestas y avanzan lo mismo y al revés; su holgura no se cierra.
        world1 = moves["derecha"] @ by["derecha"].matrix
        world2 = moves["izquierda"] @ by["izquierda"].matrix
        jaw1 = world1[:3, :3] @ np.array([22.0, 0, 0]) + world1[:3, 3]
        jaw2 = world2[:3, :3] @ np.array([22.0, 0, 0]) + world2[:3, 3]
        assert jaw1[0] == pytest.approx(-jaw2[0], abs=1e-6)
        gaps.append(jaw2[0] - jaw1[0] - 6.0)
        assert gaps[-1] > 0.0
    assert gaps[0] < gaps[-1], "al girar el piñón la pinza abre de los dos lados"


def test_the_coupled_help_topic_exists_and_is_named():
    text = helping.overview()
    assert "tema coupled" in text and len(text) < 10_000
    assert "motor torque" in helping.topic("coupled") and "couple" in helping.topic("coupled")


PAIR = """
  piece base "Base" { p = add box [200, 100, 3] mm at [0, 0, 0] }
  piece brazo "Brazo" { p = add box [90, 8, 2] mm at [30, 0, 0] mm }
  piece a "A" { r = add gear module 2 mm teeth 20 h 6 mm gap 0.1 mm bore 6 mm at [0, 0, 0] }
  piece b "B" { r = add gear module 2 mm teeth 40 h 6 mm gap 0.1 mm bore 6 mm at [0, 0, 0] }
  place base at [0, 0, -6] mm
  place brazo at [0, 0, 8] mm
  place a at [0, 0, 0]
  @b@
  joint jx = revolute base brazo axis z at [0, 0, 0]
  joint ja = revolute @pa@ a @ea@
  joint jb = revolute @pb@ b on b.r.bore
  couple c = gear ja jb
"""


def paired(b="mesh m = a.r b.r", pa="base", pb="base", ea="on a.r.bore"):
    return PAIR.replace("@b@", b).replace("@pa@", pa).replace("@pb@", pb).replace("@ea@", ea)


def test_gears_that_do_not_really_mesh_are_not_coupled():
    assert make(paired()).couplings[0].ratio == pytest.approx(-0.5)
    assert "deberían estar a 60 mm" in fails(paired("place b at [100, 0, 0] mm")).message
    assert "misma altura" in fails(paired("place b at [60, 0, 20] mm")).message
    assert "no gira sobre el centro" in fails(paired(ea="axis z at [7, 0, 0] mm")).message


def test_a_tooth_ratio_is_measured_from_one_same_piece():
    """Con la rueda sobre un brazo que gira, el giro de la unión no es el de los dientes."""
    assert "misma pieza" in fails(paired(pb="brazo")).message
    assert make(paired(pa="brazo", pb="brazo")).couplings[0].ratio == pytest.approx(-0.5)


def test_a_declared_motor_does_not_start_by_itself(rt, run):
    run("project.new", name="Motor")
    text = 'forgedown 1\nassembly "M" {' + paired().replace("on b.r.bore", "on b.r.bore motor torque 1 Nm speed 30 deg/s") + "}"
    part = run("forge.create", source=text)["pieces"][0]["part"]
    motor = lambda: next(j for j in rt.project.document.joints.values() if j.motor)  # noqa: E731
    assert not motor().motor.enabled
    run("joints.update", joint=motor().id, motor=motor().motor.model_dump() | {"enabled": True})
    run("forge.edit", part=part, source=text.replace("speed 30", "speed 40"))
    assert motor().motor.enabled and motor().motor.target == pytest.approx(40), "encenderlo es cosa del proyecto y se conserva"


def test_in_the_project_one_joint_moves_the_other_and_the_text_rules(rt, run):
    run("project.new", name="Pinza")
    text = sample("pinza_cremalleras")
    made = run("forge.create", source=text)
    doc = lambda: rt.project.document  # noqa: E731
    assert len(doc().couplings) == 2 and not any("couplings" in w for w in made["warnings"])
    by = {j.name: j for j in doc().joints.values()}
    out = run("joints.set_value", joint=by["g_pinon"].id, value=30)["other_joints"]
    assert out[by["g_der"].id] == pytest.approx(out[by["g_izq"].id]) and abs(out[by["g_der"].id]) == pytest.approx(20 * 3.14159265 / 6, abs=1e-3)
    ids = set(doc().couplings)
    run("forge.edit", part=made["pieces"][0]["part"], params={"modulo": 1.5})
    assert set(doc().couplings) == ids and abs(next(iter(doc().couplings.values())).ratio) == pytest.approx(15 * 3.14159265 / 180, abs=1e-6)
    run("forge.edit", part=made["pieces"][0]["part"], source=text.replace("  couple c_izq = rack g_pinon pinon.r g_izq izquierda.r\n", ""))
    assert len(doc().couplings) == 1


def test_a_rack_can_be_declared_by_its_radius_without_gears():
    """Para una cremallera comprada o dibujada a mano, sin pasos `gear`."""
    body = """
  piece base { b = add box [60, 60, 5] mm at [0, 0, 0] }
  piece rueda { r = add cylinder d 10 mm h 5 mm at [0, 0, 0] }
  piece barra { b = add box [40, 5, 5] mm at [0, 0, 0] }
  place base at [0, 0, 0]
  place rueda at [0, 0, 6] mm
  place barra at [0, 10, 6] mm
  joint giro = revolute base rueda on rueda.r.side
  joint avance = slider base barra axis x at [0, 10, 6] mm
"""
    c = make(body + "  couple c = rack giro avance radius 7 mm").couplings[0]
    assert (c.kind, c.first, c.second) == ("rack", "giro", "avance") and c.ratio == pytest.approx(7 * 3.14159265 / 180)
    assert make(body + "  couple c = rack avance giro radius -7 mm").couplings[0].ratio == pytest.approx(-7 * 3.14159265 / 180)
    assert "radius" in fails(body + "  couple c = ratio giro avance 2").hint
