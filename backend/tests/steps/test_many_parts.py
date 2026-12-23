"""Pasos de armado con un conjunto de 60 piezas: que salga bien y en un tiempo razonable."""

from __future__ import annotations

import time

import pytest
from build123d import Box, Cylinder, Pos

from agent3d.core.models import Part, Pose

MODULES = 9


@pytest.fixture
def rack(rt):
    """Una bandeja con nueve módulos (soporte, dos tornillos, eje, rueda y tapa), una cubierta con tornillos: 60 piezas y 8 formas."""
    screw = Cylinder(2.4, 14) + Pos(0, 0, 9) * Cylinder(4.5, 4)
    plate = Box(300, 300, 10)
    bracket = Box(60, 24, 6) + Pos(-14, 0, 18) * Box(6, 24, 30) + Pos(14, 0, 18) * Box(6, 24, 30)
    bracket -= Pos(0, 0, 22) * Cylinder(4.1, 80, rotation=(0, 90, 0))
    spots = [((i % 3 - 1) * 90, (i // 3 - 1) * 90) for i in range(MODULES)]
    for x, y in spots:
        for dx in (-25, 25):
            plate -= Pos(x + dx, y, 0) * Cylinder(2.5, 20)
    for dx in (-25, 25):
        bracket -= Pos(dx, 0, 0) * Cylinder(2.5, 20)
    corners = [(sx * 140, sy * 140) for sx in (-1, 1) for sy in (-1, 1)]
    cover = Box(300, 300, 4)
    for x, y in corners:
        plate -= Pos(x, y, 0) * Cylinder(2.5, 20)
        cover -= Pos(x, y, 0) * Cylinder(2.5, 20)
    shapes = {"plate": plate, "bracket": bracket, "screw": screw, "axle": Cylinder(4, 44, rotation=(0, 90, 0)), "wheel": Cylinder(14, 18, rotation=(0, 90, 0)) - Cylinder(4.1, 30, rotation=(0, 90, 0)),
              "cap": Box(4, 20, 20) - Pos(-1, 0, 0) * Cylinder(4.1, 3, rotation=(0, 90, 0)), "cover": cover, "post": Cylinder(6, 50) - Cylinder(2.5, 60)}
    rows = [("Bandeja", "plate", (0, 0, 0)), ("Cubierta", "cover", (0, 0, 57))]
    for i, (x, y) in enumerate(spots):
        n = i + 1
        rows += [(f"Soporte {n}", "bracket", (x, y, 8)), (f"Eje {n}", "axle", (x, y, 30)), (f"Rueda {n}", "wheel", (x, y, 30))]
        rows += [(f"Tornillo M5×14 ({2 * i + k + 1})", "screw", (x + dx, y, 9)) for k, dx in enumerate((-25, 25))]
    rows += [(f"Separador {i + 1}", "post", (x, y, 30)) for i, (x, y) in enumerate(corners)]
    rows += [(f"Tapa {i + 1}", "cap", (x + 21, y, 30)) for i, (x, y) in enumerate(spots)]
    geometries = {k: rt.project.geometry.add(v, k) for k, v in shapes.items()}

    def write(doc):
        doc.geometries.update({g.id: g for g in geometries.values()})
        for i, (name, shape, pos) in enumerate(rows):
            pose = Pose(position=pos)
            doc.parts[f"p_{i:02d}"] = Part(id=f"p_{i:02d}", name=name, geometry=geometries[shape].id, pose=pose, home=pose.model_copy(), material="steel")

    rt.edit("bastidor", write)
    return rt.project.document


def test_sixty_parts(rt, run, rack):
    assert len(rack.parts) == 60

    def work(name):
        started = time.monotonic()
        info = rt.jobs.wait(run(name).id, 300)
        assert info.status == "done", info.error
        return info.result, time.monotonic() - started

    plan, propose_s = work("steps.propose")
    check, verify_s = work("steps.verify")
    print(f"\n60 piezas: proponer {propose_s:.1f} s, {plan['count']} pasos; comprobar {verify_s:.1f} s, {check['ok']} de {check['checked']} sin choques")
    assert plan["stuck"] == [] and check["colliding"] == [] and check["parts_without_step"] == []
    order = {p: i for i, s in enumerate(rt.project.document.steps) for p in s.parts}
    by_name = {p.name: order[p.id] for p in rt.project.document.parts.values()}
    # Dentro de cada módulo: el soporte antes que el eje, y la cubierta después de todo lo que tapa.
    assert all(by_name[f"Soporte {n}"] < by_name[f"Eje {n}"] for n in range(1, MODULES + 1))
    assert by_name["Cubierta"] > max(by_name[f"Rueda {n}"] for n in range(1, MODULES + 1))
    # Los dos tornillos de cada soporte van juntos y justo detrás de él, no intercalados con otras piezas.
    assert plan["count"] == 51 and all(by_name[f"Tornillo M5×14 ({2 * n})"] == by_name[f"Tornillo M5×14 ({2 * n - 1})"] == by_name[f"Soporte {n}"] + 1 for n in range(1, MODULES + 1))
    # Margen amplio: el CI es más lento y comparte núcleos.
    assert propose_s < 90 and verify_s < 90
