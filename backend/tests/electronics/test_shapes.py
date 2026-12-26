"""La forma de cada componente en ForgeDown: se monta, pesa lo que dice su ficha y casa con sus pines."""

from __future__ import annotations

import pytest

from agent3d.plugins.electronics.schema import catalog
from agent3d.plugins.forge import engine
from agent3d.plugins.motion.mjc import part_mass
from agent3d.plugins.motion.shapes import solid

SHAPED = ["servo_mg90s", "motor_dc_130", "driver_l298n", "battery_aa_1", "battery_aa_2", "battery_aa_4"]


@pytest.mark.parametrize("name", SHAPED)
def test_builds_and_weighs_what_it_says(name):
    r = engine.make_assembly(f'forgedown 1\nassembly "x" {{\n  use c = biblioteca.{name}\n  place c at [0, 0, 0]\n}}')
    spec = catalog()[name]
    grams = sum(float(p.settings["weighs"]) * p.body.shape.volume * 1e-6 for p in r.pieces)
    assert grams == pytest.approx(spec["mass_g"], rel=0.01) and all(p.settings["supply"] == "buy" for p in r.pieces)
    box = r.pieces[0].body.shape.bounding_box()
    for pin, x in spec["pins"].items():  # Los pines quedan en la pieza o a un par de milímetros: por ahí salen los cables
        assert all(lo - 5 <= v <= hi + 5 for v, lo, hi in zip(x["at"], tuple(box.min), tuple(box.max), strict=True)), pin


ARM = '''forgedown 1
assembly "Barrera" {
  material petg
  use s = biblioteca.servo_mg90s
  piece base "Base" {
    placa  = add box [60, 30, 4] mm at [5.4, 0, -36] mm
    torre  = add box [44, 18, 29.5] mm at [5.4, 0, -36] mm
    hueco  = cut box [23.2, 12.6, 40] mm at [5.4, 0, -32] mm
    cable  = cut box [12, 5, 40] mm at [-10, 0, -32] mm
    pilotos = cut cylinder d 1.6 mm h 10 mm at [[-8.5, 0, -16], [19.3, 0, -16]] mm
  }
  piece aspa "Aspa" { cuerpo = add box [80, 10, 3] mm at [30, 0, 8.2] mm }
  place base at [0, 0, 0]
  place s at [0, 0, 0]
  place aspa at [0, 0, 0]
  joint sujeta = fixed base s.cuerpo
  joint pega = fixed s.brazo aspa
}'''


def test_the_servo_goes_into_a_design_and_moves_it(run, job, rt, emulator):
    """Lo que faltó en el segundo brazo: usar el servo por su nombre, atornillarlo y moverlo con el programa."""
    from tests.electronics.test_power import CODE, HERE

    out = job("forge.create", source=ARM)
    doc = rt.project.document
    body = next(p for p in doc.parts.values() if p.name.startswith("Servo MG90S"))
    assert part_mass(body, solid(rt.project.geometry, body.geometry, "draft").volume, doc.materials) * 1000 == pytest.approx(12.6, rel=0.05)
    turn = next(j for j in doc.joints.values() if j.name == "s.giro")
    kit = {"uno": {"type": "arduino_uno"}, "b": {"type": "battery_aa_4"}, "s": {"type": "servo_mg90s", "part": body.id, "drives": {"joint": turn.id, "offset": -90}}}
    wires = {"p": {"from": "b.POS", "to": "s.VCC"}, "n": {"from": "b.NEG", "to": "s.GND"}, "g": {"from": "b.NEG", "to": "uno.GND"}, "x": {"from": "uno.D9", "to": "s.SIG"}}
    assert run("electronics.apply", components=kit, wires=wires, programs={"uno": {"files": CODE}})["warnings"] == []
    import base64
    import json

    from agent3d.plugins.electronics.schema import load
    from agent3d.plugins.firmware import build

    report = {"source": build.source_of(load(doc).programs["uno"]), "ok": True, "errors": [], "warnings": [], "size": {}, "hex": base64.b64encode((HERE / "motores.uno.hex").read_bytes()).decode()}
    rt.project.results[build.key("uno")] = json.dumps(report).encode()
    base = next(p.id for p in doc.parts.values() if p.name == "Base")
    job("electronics.start", anchors=[base])
    run("electronics.read", seconds=0.5)
    run("firmware.send", component="uno", text="p2000")
    state = run("electronics.read", seconds=0.6)
    print(out.get("notes"), state["components"]["s"])
    assert state["components"]["s"]["angle_deg"] == pytest.approx(135, abs=1.5)
