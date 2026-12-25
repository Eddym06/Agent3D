"""Choques en todo el movimiento y alcance de una cara en los conjuntos de ForgeDown."""

from __future__ import annotations

import math
import pathlib
import time

import pytest

from agent3d.core.errors import A3DError
from agent3d.plugins.forge import engine, with_params

ROOT = pathlib.Path(__file__).parents[3]
PI = math.pi


def make(body: str, params=None, **more):
    return engine.make_assembly(f'forgedown 1\nassembly "Prueba" {{\n{body}\n}}', params, **more)


def fails(body: str, **more) -> A3DError:
    with pytest.raises(A3DError) as e:
        make(body, **more)
    return e.value


# Brazo de tres giros; el eslabón 2 solo choca con el poste cuando giran j1 y j2 a la vez.
ARM = '''piece base "Base" { b = add box [20, 20, 5] mm at [0, 0, -5 mm] }
  piece l1 "Eslabón 1" { c = add box [70, 10, 5] mm at [35 mm, 0, 0] }
  piece l2 "Eslabón 2" { c = add box [65, 10, 5] mm at [117.5 mm, 0, 0] }
  piece l3 "Eslabón 3" { c = add box [50, 10, 5] mm at [195 mm, 0, 10 mm] }
  piece poste "Poste" { c = add cylinder d 16 mm h 10 mm at [-52 mm, 30 mm, 0] }
  place base at [0, 0, 0]
  place l1 at [0, 0, 0]
  place l2 at [0, 0, 0]
  place l3 at [0, 0, 0]
  place poste at [0, 0, 0]
  joint j1 = revolute base l1 axis z at [0, 0, 0] limits -120 deg to 120 deg
  joint j2 = revolute l1 l2 axis z at [80 mm, 0, 0] limits -120 deg to 120 deg
  joint j3 = revolute l2 l3 axis z at [160 mm, 0, 0] limits -45 deg to 45 deg
  joint jp = fixed base poste
  clear libre = time 10 s "el brazo gira sin chocar"'''


def test_clear_finds_two_joint_clash_at_hand_angle_and_no_false_positive():
    out = make(ARM)
    c = out.clears[0]
    assert not c.ok and not c.truncated and c.positions > 100
    assert "Aproximado" in c.note and "No encontrar un choque no demuestra que no exista" in c.note
    assert any(x["kind"] == "clear" and not x["ok"] for x in out.checks)
    # La colisión es entre el eslabón 2 y el poste fijo; no se inventa con los eslabones separados.
    hit = next(k for k in c.clashes if {k.a, k.b} == {"l2", "poste"})
    assert hit.confirmed and hit.volume_mm3 > 1e-4 and hit.depth_mm > 0.5
    v = hit.values
    assert abs(v["j1"]) > 5 and abs(v["j2"]) > 5, "hacen falta las dos uniones a la vez"
    # Cálculo a mano: el centro del poste (-52, 30) toca el lado del eslabón 2 cuando la recta
    # de su centro dista medio ancho + radio = 5 + 8 = 13 mm.
    phi = math.radians(v["j1"] + v["j2"])
    j1 = math.radians(v["j1"])
    px, py = 80 * math.cos(j1), 80 * math.sin(j1)
    nx, ny = -math.sin(phi), math.cos(phi)
    line_distance = abs(nx * (-52 - px) + ny * (30 - py))
    assert line_distance == pytest.approx(13.0, abs=0.15)
    # Se despeja j1 para el mismo giro total phi: n·(Q − 80·(cos j1, sen j1)) = 13.
    c_value = (nx * -52 + ny * 30 - 13) / 80
    base = math.atan2(ny, nx)
    options = [math.degrees(base + s * math.acos(c_value)) for s in (1, -1) if abs(c_value) <= 1]
    expected = min(options, key=lambda degrees: abs(((degrees - v["j1"] + 180) % 360) - 180))
    assert abs(expected - v["j1"]) < 0.5, (expected, v["j1"])
    # Con una sola unión movida no hay choque; con las dos sí. j3 no lo provoca.
    for fixed in ("j1", "j2"):
        variant = ARM
        for line in ARM.splitlines():
            if line.strip().startswith(f"joint {fixed} = revolute"):
                variant = variant.replace(line.strip(), line.strip().split("limits")[0] + "limits 0 deg to 0 deg")
        no_hit = make(variant).clears[0]
        assert no_hit.ok and not no_hit.clashes, fixed
    no_post = make(ARM.replace("at [-52 mm, 30 mm, 0]", "at [0, 250 mm, 0]"))
    correct = no_post.clears[0]
    assert correct.ok and not correct.clashes and correct.clearance is not None and correct.clearance > 0.5
    assert "No encontrar un choque no demuestra que no exista" in correct.note
    # Los nombres de las caras siguen valiendo después de añadir la regla.
    assert no_post.pieces[1].body.find("c", "right") and no_post.pieces[1].body.find("c", "top")


def test_clear_ignores_permanent_contact_but_checks_jointed_pairs():
    # Un eje dentro de su soporte, sin holgura radial: se tocan siempre y no son un choque.
    shaft = '''piece eje "Eje" { c = add cylinder d 6 mm h 30 mm at [0, 0, 0] }
  piece soporte "Soporte" { b = add box [20, 20, 10] mm at [0, 0, 0]
    h = cut cylinder d 6 mm h 12 mm at [0, 0, -1 mm] }
  place eje at [0, 0, 0]
  place soporte on axis eje.c.side
  joint giro = revolute soporte eje on eje.c.side limits -90 deg to 90 deg
  fit encaje = eje.c.side in soporte.h.side kind turn clearance 0 mm
  clear libre = time 5 s'''
    out = make(shaft)
    c = out.clears[0]
    assert c.ok and not c.clashes and c.positions > 1
    # Una tapa unida a la base que empieza tocándola y gira hasta meterse en ella: sí es choque.
    lid = '''piece base "Base" { b = add box [40, 20, 5] mm at [0, 0, 0] }
  piece tapa "Tapa" { c = add box [30, 10, 5] mm at [15 mm, 0, 5 mm] }
  place base at [0, 0, 0]
  place tapa at [0, 0, 0]
  joint giro = revolute base tapa axis x at [0, 0, 5 mm] limits 0 deg to 90 deg
  clear libre = time 5 s'''
    out = make(lid)
    c = out.clears[0]
    assert not c.ok
    hit = next(k for k in c.clashes if {k.a, k.b} == {"base", "tapa"})
    assert hit.confirmed and hit.depth_mm > 1
    assert 0 <= hit.values["giro"] <= 90


def test_clear_minimum_clearance_and_reach_on_the_sample():
    source = (ROOT / "examples/forgedown/palanca_tope.forge").read_text(encoding="utf-8")
    out = engine.make_assembly(source)
    c, reach = out.clears[0], out.reaches[0]
    assert c.ok and c.clearance == pytest.approx(1.0, abs=0.05)
    assert c.clearance_pair == ["base", "palanca"]
    assert c.clearance_point is not None and set(c.clearance_values) == {"giro", "fijo"}
    assert reach.reaches and reach.distance_mm < 0.01 and abs(reach.values["giro"] - 75) < 0.01
    angle = math.radians(75)
    assert reach.box_min == pytest.approx([80 * math.cos(angle) - 5 * math.sin(angle), -5, 0], abs=0.2)
    assert reach.box_max[0] == pytest.approx(math.hypot(80, 5), abs=0.2)
    assert reach.box_max[1] == pytest.approx(80 * math.sin(angle) + 5 * math.cos(angle), abs=0.2)
    assert reach.box_max[2] == pytest.approx(6, abs=0.05)
    # Todas las medidas del ejemplo, en sus extremos, siguen sin chocar y la punta llega.
    for param in out.params:
        for value in (param["min"], param["max"]):
            variant = engine.make_assembly(with_params(source, {param["name"]: value}))
            assert variant.clears[0].ok and variant.reaches[0].reaches, (param["name"], value)
    assert all(x["ok"] for x in out.checks)


def test_reach_box_cloud_and_point_against_hand_counts():
    body = '''piece base "Base" { b = add box [20, 20, 5] mm at [0, 0, -5 mm] }
  piece brazo "Brazo" { c = add box [80, 10, 10] mm at [40 mm, 0, 0] }
  place base at [0, 0, 0]
  place brazo at [0, 0, 0]
  joint giro = revolute base brazo axis z at [0, 0, 0] limits 0 deg to 90 deg
  reach punta = brazo.c.right box at [0, 80 mm, 5 mm] tolerance 0.05 mm "llega"
  reach nube = brazo.c.right cloud samples 60
  reach lejos = brazo.c.right box at [0, 100 mm, 5 mm] tolerance 0.5 mm'''
    out = make(body)
    punta, nube, lejos = out.reaches
    # La cara x = 80, y ∈ [−5, 5] barre un cuarto de corona: radio 80…√(80²+5²), z 0…10.
    radius = math.hypot(80, 5)
    for value, expected in zip(punta.box_min, [-5, -5, 0], strict=True):
        assert value == pytest.approx(expected, abs=0.25)
    assert punta.box_max[0] == pytest.approx(radius, abs=0.25)
    assert punta.box_max[1] == pytest.approx(radius, abs=0.25)
    assert punta.box_max[2] == pytest.approx(10, abs=0.1)
    assert punta.reaches and punta.distance_mm < 0.01 and abs(punta.values["giro"] - 90) < 0.05
    assert punta.ok and punta.positions > 10
    assert nube.mode == "cloud" and nube.target is None and nube.reaches is None and 0 < len(nube.points) <= 60
    for x, y, z in nube.points:
        assert 79.8 <= math.hypot(x, y) <= radius + 0.25
        assert -0.2 <= z <= 10.2
    assert not lejos.reaches and lejos.distance_mm > 5 and lejos.point is not None and not lejos.ok
    assert "no demuestra que no llegue" in lejos.note


def test_clear_cuts_by_time_and_refuses_impossible_cases():
    out = make(ARM + "\n  clear corto = min 0.01 mm time 0.000001 s")
    c = out.clears[-1]
    assert c.truncated and not c.ok and "Se cortó por tiempo" in c.note
    assert next(x for x in out.checks if x["name"] == "corto")["ok"] is False
    two = '''piece a "A" { b = add box [20, 20, 10] mm at [0, 0, 0] }
  piece b "B" { c = add box [20, 20, 10] mm at [30 mm, 0, 0] }
  piece c "C" { d = add box [20, 20, 10] mm at [60 mm, 0, 0] }
  place a at [0, 0, 0]
  place b at [0, 0, 0]
  place c at [60 mm, 0, 0]
  joint j1 = revolute a b axis z at [0, 0, 0] limits 0 deg to 90 deg
  joint j2 = revolute b c axis z at [30 mm, 0, 0] limits 0 deg to 90 deg
  joint j3 = fixed c a
  clear x = time 2 s'''
    assert "forman un ciclo" in fails(two).message
    base = '''piece a "A" { b = add box [20, 20, 10] mm at [0, 0, 0] }
  piece b "B" { c = add box [20, 20, 10] mm at [30 mm, 0, 0] }
  place a at [0, 0, 0]
  place b at [0, 0, 0]
  joint g = revolute a b axis z at [0, 0, 0] limits 0 deg to 90 deg
'''
    assert "no puede ser negativa" in fails(base + "clear x = min -1 mm").message
    assert "no sabe qué hacer" in fails(base + "clear x = shr 2 s").message
    assert "son 4 caras y aquí va una" in fails(base + "reach x = b.c.sides").message
    assert "elige box o cloud" in fails(base + "reach x = b.c.right cloud box").message
    assert "no puede ser negativa" in fails(base + "reach x = b.c.right tolerance -1 mm").message
    assert "solo vale dentro de un bloque assembly" in pytest.raises(A3DError, engine.make, 'forgedown 1\npart "P" {\n clear x = time 1 s\n}').value.message
    nested = '''forgedown 1
assembly pinza "Pinza" {
  piece a "A" { b = add box [10, 10, 10] mm at [0, 0, 0] }
  piece b "B" { c = add box [10, 10, 10] mm at [20 mm, 0, 0] }
  place a at [0, 0, 0]
  place b at [0, 0, 0]
  joint g = fixed a b
  clear x = time 1 s
}
assembly "Dos" {
  use u = pinza
  piece base "Base" { b = add box [10, 10, 10] mm at [0, 0, 0] }
  place base at [0, 0, 0]
  place u on base.b.top
}'''
    assert "no vale dentro del subconjunto" in pytest.raises(A3DError, engine.make_assembly, nested).value.message


def test_clear_and_reach_do_not_take_names_from_old_designs():
    part = engine.make('forgedown 1\npart "Vieja" {\n clear = add box [10, 10, 10] mm at [0, 0, 0]\n reach = cut box [2, 2, 20] mm at [0, 0, -1 mm]\n}')
    assert part.body.volume == pytest.approx(1000 - 40)
    source = '''forgedown 1
assembly "Nombres" {
  piece clear "A" { b = add box [10, 10, 10] mm at [0, 0, 0] }
  piece reach "B" { c = add box [10, 10, 10] mm at [20 mm, 0, 0] }
  place clear at [0, 0, 0]
  place reach at [0, 0, 0]
  joint g = fixed clear reach
  clear x = time 2 s
  reach y = reach.c.right box
}'''
    out = engine.make_assembly(source)
    assert [p.name for p in out.pieces] == ["clear", "reach"]
    assert out.clears[0].ok and out.reaches[0].box_min is not None


def test_thirty_pieces_and_six_joints_finish_under_twenty_seconds():
    lines = ['forgedown 1', 'assembly "Treinta" {', '  piece base "Base" { b = add box [400, 400, 4] mm at [0, 0, -4 mm] }']
    places = ['  place base at [0, 0, 0]']
    joints = []
    for i in range(6):
        x = 40 + i * 55
        lines.append(f'  piece r{i} "Rotor {i}" {{ c = add box [40, 8, 4] mm at [{x} mm, 0, 0] }}')
        places.append(f'  place r{i} at [0, 0, 0]')
        joints.append(f'  joint g{i} = revolute base r{i} axis z at [{x} mm, 0, 0] limits -90 deg to 90 deg')
    for k in range(23):
        x = 20 + (k % 8) * 45
        y = 100 + (k // 8) * 60
        lines.append(f'  piece p{k} "Poste {k}" {{ c = add box [12, 12, 10] mm at [{x} mm, {y} mm, 0] }}')
        places.append(f'  place p{k} at [0, 0, 0]')
        joints.append(f'  joint f{k} = fixed base p{k}')
    source = "\n".join(lines + places + joints + ['  clear libre = min 0.5 mm', '}']) + "\n"
    started = time.perf_counter()
    out = engine.make_assembly(source)
    elapsed = time.perf_counter() - started
    c = out.clears[0]
    assert elapsed < 20.0 and c.seconds < 20.0
    assert not c.truncated and c.ok and not c.clashes and c.positions > 100
    assert "Aproximado" in c.note


def _with(name: str, extra: str) -> str:
    text = (ROOT / "examples" / "forgedown" / f"{name}.forge").read_text("utf-8").rstrip()
    return f"{text[:text.rindex('}')]}{extra}\n}}\n"


def test_coupled_joints_move_together_and_gears_do_not_clash():
    """Cada unión por su cuenta metería unos dientes en otros. Acopladas giran como de verdad, y un estorbo real sí aparece."""
    free = engine.make_assembly(_with("pinza_cremalleras", "  clear libre = time 15 s")).clears[0]
    assert free.ok and not free.clashes and free.clearance == pytest.approx(2.0, abs=0.01), "la holgura es la de la base, no la de los dientes"
    text = _with("pinza_cremalleras", "  place estorbo at [0, 0, 0]\n  joint quieto = fixed base estorbo\n  clear libre = time 15 s")
    block = '  piece estorbo "Estorbo" {\n    a = add box [2, 60, 12] mm at [51, 0, 0] mm\n  }\n\n  place base'
    blocked = engine.make_assembly(text.replace("  place base", block, 1)).clears[0]
    hit = blocked.clashes[0]
    assert not blocked.ok and "estorbo" in (hit.a, hit.b)
    assert abs(hit.values["g_der"]) == pytest.approx(6, abs=0.1) and hit.values["g_der"] == pytest.approx(hit.values["g_izq"], abs=1e-3), "una posición posible del mecanismo"


def test_a_thin_post_is_found_in_a_full_turn_even_next_to_a_closer_one():
    """Dos postes en la misma pieza: uno casi roza al empezar y el otro, fino, se corta 160° más allá."""
    out = engine.make_assembly("""forgedown 1
assembly "Barra" {
  piece base "Base" { a = add box [20, 20, 4] mm at [0, 0, -6] mm }
  piece barra "Barra" { a = add box [50, 2, 4] mm at [25, 0, 0] mm }
  piece postes "Postes" {
    suelo = add box [90, 90, 2] mm at [0, 0, -12] mm
    cerca = add cylinder d 2 mm h 9.7 mm at [30, 0, -10] mm
    lejos = add cylinder d 2 mm h 16 mm at [40 * cos(163 deg), 40 * sin(163 deg), -10] mm
  }
  place base at [0, 0, 0]
  place barra at [0, 0, 0]
  place postes at [0, 0, 0]
  joint g = revolute base barra axis z at [0, 0, 0]
  joint f = fixed base postes
  clear libre = time 15 s
}""").clears[0]
    assert out.clashes and out.clashes[0].values["g"] == pytest.approx(163, abs=6)


def test_dragging_a_size_skips_the_search_and_says_so():
    out = engine.make_assembly(_with("pinza_cremalleras", "  clear libre = time 15 s"), quick=True)
    assert not out.clears and "clear libre" in out.skipped


def test_unchanged_travel_is_remembered_and_a_new_size_is_not():
    first, again = make(ARM), make(ARM)
    assert [c.to_dict() for c in first.clears] == [c.to_dict() for c in again.clears] and again.clears is not first.clears
    moved = make(ARM.replace("at [-52 mm, 30 mm, 0]", "at [-52 mm, 300 mm, 0]"))
    assert not first.clears[0].ok and moved.clears[0].ok, "con el poste lejos ya no choca: no se da el resultado viejo"


def test_resting_is_not_a_clash_but_a_hair_more_than_the_tolerance_is():
    """Apoyarse, o meterse menos que lo que se mide, se descarta sin calcular; un poco más, no."""
    import numpy as np
    from build123d import Box, Cylinder

    from agent3d.plugins.forge import travel

    box, pin = travel.mesh_of(Box(10, 10, 10)), travel.mesh_of(Cylinder(3, 10))
    for inside, only in ((0.0, True), (0.005, True), (0.05, False), (2.0, False)):
        worlds = np.array([np.eye(4), np.eye(4)])
        worlds[1, 2, 3] = 10 - inside
        for pair in ((box, box), (box, pin)):
            a, b = travel.placed_objects(list(pair), worlds)
            assert travel.only_touching(*pair, a, b) is only, (inside, pair is None)


def test_one_clash_is_enough_when_only_the_answer_matters():
    """Al probar márgenes se para en el primer choque confirmado: la misma respuesta, sin acotarlo. Lo breve no se confunde con lo completo."""
    from agent3d.plugins.forge import travel

    token = travel.ONE_CLASH.set(True)
    try:
        brief = make(ARM).clears[0]
        free = make(ARM.replace("[-52 mm, 30 mm, 0]", "[-52 mm, 230 mm, 0]")).clears[0]
    finally:
        travel.ONE_CLASH.reset(token)
    whole = make(ARM).clears[0]
    assert not brief.ok and len(brief.clashes) == 1 and brief.positions < whole.positions
    assert not whole.ok and whole.clashes[0].volume_mm3 > 1e-4
    assert free.ok and free.ok == make(ARM.replace("[-52 mm, 30 mm, 0]", "[-52 mm, 230 mm, 0]")).clears[0].ok
