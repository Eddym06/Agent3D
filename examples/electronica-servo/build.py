"""Genera el ejemplo de electrónica. Uso: uv run --project backend python examples/electronica-servo/build.py

Una barrera de aparcamiento: un servo sube y baja el brazo, y una pantalla dice qué hace. El circuito, el programa y la
compilación entran por los mismos comandos que usa la IA. Hace falta arduino-cli; el binario queda dentro del .a3d.
"""

from __future__ import annotations

import math
import tempfile
from pathlib import Path

from build123d import Axis, Box, Cylinder, Pos, Rot, fillet

from agent3d.core.models import Camera, Joint, Limits, Part, Pose
from agent3d.core.runtime import Runtime

HERE = Path(__file__).parent
OUT = HERE / "electronica-servo.a3d"
SHAFT = (-80, 40, 62)  # Eje del servo, a la altura de su tapa. Mira hacia delante (-Y)
UNO, LCD = (55, -30, 13), (-62, -37, 29.6)
SERVO_QUAT = (math.sin(math.pi / 4), 0, 0, math.cos(math.pi / 4))
LCD_QUAT = (math.sin(math.pi / 6), 0, 0, math.cos(math.pi / 6))  # 60° de inclinación


def shapes():
    base = Pos(0, 0, 4) * Box(250, 140, 8)
    base = fillet(base.edges().filter_by(Axis.Z), 8)
    for x, y in ((-20.3, -24.1), (-19.1, 24.1), (31.8, -19), (31.8, 8.9)):  # Separadores para la placa
        base += Pos(UNO[0] + x, UNO[1] + y, 10.5) * Cylinder(2.6, 5) - Pos(UNO[0] + x, UNO[1] + y, 10.5) * Cylinder(1.2, 6)

    tower = Pos(-74, 55.5, 41) * Box(48, 17, 66)
    tower = fillet(tower.edges().filter_by(Axis.Y).group_by(Axis.Z)[-1], 5)
    tower -= Pos(-74.4, 55.5, 62) * Box(24.2, 20, 12.6)
    tower -= Pos(-92, 58.5, 62) * Box(14, 13, 6)  # Por aquí sale el cable

    arm = Pos(-6, 30.5, 62) * Box(164, 4, 9) + Pos(SHAFT[0], 30.5, 62) * Rot(90, 0, 0) * Cylinder(9, 4)
    fork = Pos(72, 30.5, 36) * Box(12, 12, 56) - Pos(72, 30.5, 61.5) * Box(13, 5.2, 11)
    bands = {f"p_band_{i}": Pos(x, 30.5, 62) * (Box(20, 5, 10) - Box(21, 4.05, 9.05)) for i, x in enumerate((-40, 0, 40), 1)}

    stand = Pos(-62, -46, 13) * Box(88, 16, 10)
    groove = Pos(*LCD) * Rot(60, 0, 0) * Pos(0, 0, 0.8) * Box(80.6, 36.4, 2)
    return {"p_base": base, "p_tower": tower, "p_fork": fork, "p_stand": stand - groove, "p_arm": arm, **bands}


LOOK = {"p_base": ("Base", "#4a4f55", 700), "p_tower": ("Torre del servo", "#d6d9db", 1240), "p_fork": ("Apoyo", "#d6d9db", 1240),
        "p_stand": ("Pie de la pantalla", "#d6d9db", 1240), "p_arm": ("Brazo", "#f1f1ee", 1240),
        **{f"p_band_{i}": (f"Franja {i}", "#b5342b", 1240) for i in (1, 2, 3)}}

CIRCUIT = {
    "components": {
        "uno": {"type": "arduino_uno", "part": "p_base", "pose": {"position": UNO}},
        "servo": {"type": "servo_sg90", "name": "Servo de la barrera", "part": "p_tower", "pose": {"position": SHAFT, "quat": SERVO_QUAT},
                  "drives": {"joint": "j_arm"}},
        "lcd": {"type": "lcd1602_i2c", "name": "Pantalla", "part": "p_stand", "pose": {"position": LCD, "quat": LCD_QUAT}},
    },
    "wires": {
        "servo_5v": {"from": "uno.5V", "to": "servo.VCC"}, "servo_gnd": {"from": "uno.GND", "to": "servo.GND"}, "servo_sig": {"from": "uno.D9", "to": "servo.SIG"},
        "lcd_5v": {"from": "uno.5V", "to": "lcd.VCC"}, "lcd_gnd": {"from": "uno.GND.2", "to": "lcd.GND"},
        "lcd_sda": {"from": "uno.A4", "to": "lcd.SDA"}, "lcd_scl": {"from": "uno.A5", "to": "lcd.SCL"},
    },
    "programs": {"uno": {"files": {name: (HERE / name).read_text("utf-8") for name in ("main.ino", "pantalla.h")}}},
}


def run(rt: Runtime, name: str, **params):
    res = rt.bus.execute(name, params)
    if res.ok and res.job:
        info = rt.jobs.wait(res.job.id, 600)
        assert info.status == "done", info.error
        return info.result
    assert res.ok, res.error
    return res.result


def main() -> None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home:
        rt = Runtime(Path(home))
        store = rt.project.geometry

        def model(doc):
            doc.name = "Barrera con Arduino"
            for pid, shape in shapes().items():
                name, color, density = LOOK[pid]
                g = store.add(shape, name)
                doc.geometries[g.id] = g
                doc.parts[pid] = Part(id=pid, name=name, geometry=g.id, color=color, density=density)
            for pid in ("p_base", "p_tower", "p_fork", "p_stand"):
                parent = None if pid == "p_base" else "p_base"
                doc.joints[f"j_{pid[2:]}"] = Joint(id=f"j_{pid[2:]}", name=LOOK[pid][0], type="fixed", parent=parent, child=pid, origin=(0, 0, 8))
            for i in (1, 2, 3):
                doc.joints[f"j_band_{i}"] = Joint(id=f"j_band_{i}", name=f"Franja {i}", type="fixed", parent="p_arm", child=f"p_band_{i}", origin=(0, 30.5, 62))
            doc.joints["j_arm"] = Joint(id="j_arm", name="Barrera", type="revolute", parent="p_tower", child="p_arm", origin=(SHAFT[0], 30.5, SHAFT[2]),
                                        axis=(0, -1, 0), limits=Limits(lower=-5, upper=95))

        rt.edit("Ejemplo", model)
        out = run(rt, "electronics.apply", **CIRCUIT)
        assert not out["warnings"], out["warnings"]
        built = run(rt, "firmware.compile", component="uno")
        assert built["ok"], built["errors"]
        rt.project.session.mode = "electronics"
        rt.project.session.camera = Camera(position=(170, -430, 270), target=(-2, 0, 45))
        rt.project.save(OUT)
        print(OUT.name, OUT.stat().st_size // 1024, "KB", built["size"])
        rt.close()


if __name__ == "__main__":
    main()
