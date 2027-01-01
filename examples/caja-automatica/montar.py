"""Mete caja.forge en Agent3D y deja el proyecto listo: embragues con su par calculado, requisitos, estudio, pasos y orientación de impresión.

Uso, desde la raíz: backend/.venv/bin/python examples/caja-automatica/montar.py [salida.a3d]
"""

from __future__ import annotations

import json
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from agent3d.core.runtime import Runtime
from medidas import NEED, TIN, clutch

HERE = Path(__file__).parent
TITLES = {"avance": "Embrague de avance", "directo": "Embrague directo y de atrás", "intermedio": "Freno intermedio", "bajo": "Freno bajo y de atrás"}
ENDS = {"avance": ("Eje de entrada", "Corona delantera con tambor de avance"), "directo": ("Eje de entrada", "Sol común"),
        "intermedio": ("Sol común", "Carcasa"), "bajo": ("Portasatélites trasero, placa con pilares", "Carcasa")}
GEARS = {"N": (), "1": ("avance", "bajo"), "2": ("avance", "intermedio"), "3": ("avance", "directo"), "R": ("directo", "bajo")}


class Box:
    """La caja abierta en Agent3D, sin ventana."""

    def __init__(self, home: Path) -> None:
        self.rt = Runtime(home)

    def go(self, command: str, /, **params: Any) -> Any:
        res = self.rt.bus.execute(command, params)
        out = self.rt.jobs.wait(res.job.id, 1500) if res.job else res
        if out.error:
            raise SystemExit(f"{command}: {json.dumps(out.error, ensure_ascii=False)[:1500]}")
        return out.result

    @property
    def doc(self) -> Any:
        return self.rt.project.document

    def part(self, name: str) -> str:
        """Por su nombre; de las repetidas basta lo que va entre paréntesis («fd0»)."""
        return next(k for k, p in self.doc.parts.items() if p.name == name or p.name.endswith(f"({name})"))

    def joint(self, name: str) -> str:
        return next(k for k, j in self.doc.joints.items() if j.name == name)

    def clutches(self) -> dict[str, str]:
        kept = self.doc.ext["motion"]["clutches"].values()
        return {k: next(c["id"] for c in kept if c["name"] == TITLES[k]) for k in TITLES}


def build(box: Box) -> None:
    made = box.go("forge.create", source=(HERE / "caja.forge").read_text("utf-8"))
    if made.get("failed") or made.get("overlaps"):
        raise SystemExit(json.dumps({k: made.get(k) for k in ("failed", "overlaps")}, ensure_ascii=False, indent=1)[:4000])
    box.go("joints.create", type="fixed", child=box.part("Carcasa"), name="Atornillada a la mesa")
    for key, (a, b) in ENDS.items():
        box.go("joints.clutch", name=TITLES[key], a=box.part(a), b=box.part(b), torque=round(clutch(key)["par_Nm"], 2))


FAR = 190.0  # mm que se aparta una pieza antes de entrar
PLATE_F, PLATE_R = "Portasatélites delantero", "Portasatélites trasero"
# De dónde entra (-1 por delante, 1 por detrás, 0 desde arriba), qué se hace, piezas, gesto, herramienta y nota.
# Un grupo que se monta en la mesa entra entero: su orden va en la nota.
STEPS: list[tuple[int, str, str, list[str], str, str]] = [
    (0, "Fija la carcasa a la mesa", "place", ["Carcasa"], "", "Cuatro tornillos M6 por las patas."),
    (-1, "Mete los discos del freno intermedio", "insert", ["ai2", "fi1", "ai1", "fi0", "ai0"], "", "De uno en uno y alternados, primero acero, hasta el tope de la carcasa. Las estrías de los de fricción, en línea."),
    (-1, "Mete el pistón del freno intermedio", "insert", ["Pistón del freno intermedio"], "", "Con sus juntas ya puestas y aceitadas; las juntas no están dibujadas."),
    (-1, "Pon la tapa delantera", "insert", ["Tapa delantera con soporte del tambor"], "", ""),
    (-1, "Atornilla la tapa delantera", "screw", [f"tcd{k}" for k in (0, 4, 2, 6, 1, 5, 3, 7)], "Llave Allen de 4 mm", "En cruz."),
    (-1, "Mete el rodamiento delantero", "press", ["Rodamiento 6902 15x28x7"], "Tubo de Ø27 mm", "Se empuja por el aro de fuera."),
    (-1, "Pon el aro de retención delantero", "insert", ["Aro de retención delantero"], "", ""),
    (-1, "Atornilla el aro delantero", "screw", ["trd0", "trd1", "trd2"], "Llave Allen de 2 mm", ""),
    (1, "Mete la arandela de empuje", "insert", ["Arandela de empuje de bronce"], "", ""),
    (1, "Mete el tambor del sol", "insert", ["Tambor del sol"], "", "Gíralo despacio hasta que sus estrías entren en los dos discos de fricción."),
    (1, "Mete el pistón del embrague directo", "insert", ["Pistón del embrague directo"], "", ""),
    (1, "Mete los discos del embrague directo", "insert", ["ad0", "fd0", "ad1", "fd1", "ad2", "fd2"], "", "De uno en uno y alternados, primero acero."),
    (1, "Mete la placa de apoyo del embrague directo", "insert", ["ad_apoyo"], "", ""),
    (1, "Cierra el embrague directo con su anillo elástico", "snap", ["clip_t1"], "Alicates para anillos interiores", ""),
    (1, "Mete el eje de entrada", "insert", ["Eje de entrada"], "", "Hasta que su resalte apoye en el rodamiento."),
    (1, "Mete el cubo de entrada", "insert", ["Cubo de entrada"], "", "Encaja en el hexágono del eje y en los tres discos de fricción."),
    (-1, "Pon el volante", "insert", ["Volante de entrada, en el sitio del convertidor"], "", ""),
    (-1, "Aprieta el volante", "screw", ["te_d"], "Llave Allen de 2,5 mm", "Aprieta el aro de dentro del rodamiento entre el volante y el resalte del eje."),
    (1, "Mete la corona delantera con el embrague de avance montado", "insert", ["Corona delantera con tambor de avance", "Pistón del embrague de avance", "aa2", "fa2", "aa1", "fa1", "aa0", "fa0", "aa_apoyo", "clip_a1"], "Alicates para anillos interiores",
     "En la mesa: pistón, tres parejas de disco de acero y de fricción, placa de apoyo y anillo elástico. Después, el conjunto sobre el cubo de entrada."),
    (1, "Mete el eje de salida con el portasatélites delantero", "insert", ["Eje de salida", f"{PLATE_F}, placa con pilares", *[f"{x}{k}" for x in ("sd", "bd") for k in range(3)], f"{PLATE_F}, placa de cierre", *[f"tpd{k}" for k in range(3)]], "Destornillador Allen de 2,5 mm",
     "En la mesa: la placa en el hexágono del eje, los tres bulones con sus satélites, la placa de cierre y tres tornillos."),
    (1, "Mete el anillo elástico de apoyo de la campana", "snap", ["clip_t2"], "Alicates para anillos interiores", ""),
    (1, "Mete el sol con sus dos casquillos", "insert", ["Sol común", "casquillo_1", "casquillo_2"], "", "Los casquillos van a presión en el sol."),
    (1, "Mete la campana del sol", "insert", ["Campana del sol"], "", "Por dentro en los dientes del sol y por fuera en las ranuras del tambor."),
    (1, "Cierra la campana con su anillo elástico", "snap", ["clip_t3"], "Alicates para anillos interiores", ""),
    (1, "Mete el portasatélites trasero", "insert", [f"{PLATE_R}, placa con pilares", *[f"{x}{k}" for x in ("st", "bt") for k in range(3)], f"{PLATE_R}, placa de cierre", *[f"tpt{k}" for k in range(3)]], "Destornillador Allen de 2,5 mm",
     "Montado antes en la mesa, como el delantero."),
    (1, "Mete la corona trasera", "insert", ["Corona trasera con plato de salida"], "", "Hasta el escalón del eje; gira la salida un poco para que entren los dientes."),
    (1, "Pon el separador", "insert", ["Separador del rodamiento trasero"], "", ""),
    (1, "Mete los discos del freno bajo", "insert", ["ab0", "fb0", "ab1", "fb1", "ab2", "fb2", "ab3", "fb3", "ab4"], "", "De uno en uno y alternados, primero acero."),
    (1, "Mete el pistón del freno bajo", "insert", ["Pistón del freno bajo y de atrás"], "", ""),
    (1, "Pon la tapa trasera", "insert", ["Tapa trasera"], "", ""),
    (1, "Atornilla la tapa trasera", "screw", [f"tct{k}" for k in (0, 4, 2, 6, 1, 5, 3, 7)], "Llave Allen de 4 mm", "En cruz."),
    (1, "Mete el rodamiento trasero", "press", ["Rodamiento 6002 15x32x9"], "Tubo de Ø31 mm", ""),
    (1, "Pon el aro de retención trasero", "insert", ["Aro de retención trasero"], "", ""),
    (1, "Atornilla el aro trasero", "screw", ["trt0", "trt1", "trt2"], "Llave Allen de 2 mm", ""),
    (1, "Pon la brida de salida", "insert", ["Brida de salida"], "", ""),
    (1, "Aprieta la brida", "screw", ["te_t"], "Llave Allen de 2,5 mm", "Aprieta corona, separador y rodamiento contra el escalón del eje."),
]


# Lo que se monta en la mesa, pieza a pieza: lado por el que entra y piezas.
BENCH: dict[str, list[tuple[int, str]]] = {
    "embrague de avance": [(0, "Corona delantera con tambor de avance"), (-1, "Pistón del embrague de avance"), *[(-1, x) for x in ("aa2", "fa2", "aa1", "fa1", "aa0", "fa0", "aa_apoyo", "clip_a1")]],
    "portasatélites delantero": [(0, "Eje de salida"), (-1, f"{PLATE_F}, placa con pilares"), *[(1, f"{x}{k}") for x in ("bd", "sd") for k in range(3)], (1, f"{PLATE_F}, placa de cierre"), *[(1, f"tpd{k}") for k in range(3)]],
    "portasatélites trasero": [(0, f"{PLATE_R}, placa con pilares"), *[(1, f"{x}{k}") for x in ("bt", "st") for k in range(3)], (1, f"{PLATE_R}, placa de cierre"), *[(1, f"tpt{k}") for k in range(3)]],
    "sol": [(0, "Sol común"), (-1, "casquillo_1"), (1, "casquillo_2")],
}


def bench(box: Box) -> None:
    """Comprueba aparte cada grupo de la mesa, con pasos que después se borran."""
    for group, order in BENCH.items():
        made = [box.go("steps.create", title=f"Mesa, {group}: {name}", parts=[box.part(name)], action="snap" if name.startswith("clip") else "insert", path=[{"position": [FAR * side, 0, 0 if side else FAR]}])["step"]
                for side, name in order]
        seen = box.go("steps.verify")
        print(f"Mesa, {group}: {seen['ok']} de {seen['checked']}", [(x["title"], x["collisions"][0]["other_name"]) for x in seen["colliding"]], [(x["part_name"], x["radius_change_mm"], x["stress_MPa"]) for x in seen.get("elastic_rings", [])])
        box.go("steps.delete", steps=made)


def assemble(box: Box) -> None:
    for side, title, action, names, tool, note in STEPS:
        box.go("steps.create", title=title, parts=[box.part(x) for x in names], action=action, description=note, path=[{"position": [FAR * side, 0, 0 if side else FAR]}],
               **({"tool": tool} if tool else {}), **({"turns": 6, "axis": [1, 0, 0]} if action == "screw" else {}), gesture="twist" if action == "screw" else "grip")


def simulate(box: Box, gears: list[dict[str, Any]], *, duration: float, speed: float = 1800, torque: float = TIN, load: float = 0.0, **more: Any) -> dict[str, Any]:
    """`load`: N·m que frenan la salida."""
    c, start = box.clutches(), more.pop("load_from", 0.0)
    shift = {"joint": box.joint("g_salida"), "input": box.joint("g_entrada"), "gears": [{**g, "clutches": [c[x] for x in GEARS[g["name"]]]} for g in gears], **more.pop("shift", {})}
    loads = [{"part": box.part("Brida de salida"), "torque": [-load, 0, 0], "start": start}] if load else []
    return box.go("motion.simulate", duration=duration, floor=False, shift=shift, loads=loads,
                  targets=[{"joint": box.joint("g_entrada"), "kind": "velocity", "max_force": torque, **more.pop("drive", {"value": speed})}], **more)


if __name__ == "__main__":
    started = time.time()
    out = Path(sys.argv[1] if len(sys.argv) > 1 else HERE / "caja-automatica.a3d").resolve()
    with tempfile.TemporaryDirectory() as home:
        box = Box(Path(home))
        build(box)
        bench(box)
        assemble(box)
        seen = box.go("steps.verify")
        for x in seen["colliding"]:
            print("No entra:", x["title"], [(c["part_name"], c["other_name"], c["depth_mm"], c["distance_to_go_mm"]) for c in x["collisions"][:3]])
        print(f"Montaje: {seen['ok']} de {seen['checked']} pasos entran; sin paso: {seen['parts_without_step']}; {seen['warnings']}; anillos: {seen.get('elastic_rings')}")
        for key, title in TITLES.items():
            print(f"{title}: {clutch(key)['par_Nm']:.1f} N·m, pide {NEED[key] * TIN:.2f}")
        box.go("project.save", path=str(out), overwrite=True)
        box.rt.close()
    print(f"{out.name}: {len(box.doc.parts)} piezas, {time.time() - started:.0f} s")
