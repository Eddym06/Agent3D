"""Mete caja.forge en Agent3D y deja el proyecto listo: embragues con su par calculado, requisitos, estudio, pasos y orientación de impresión.

Uso, desde la raíz: backend/.venv/bin/python examples/caja-automatica/montar.py [salida.a3d] [--sin-simular] [--final]
"""

from __future__ import annotations

import json
import math
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from agent3d.core.runtime import Runtime
from medidas import NEED, RATIO, TIN, clutch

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
    box.go("project.rename", name="Caja automática de 3 marchas")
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


SAFETY = 2.0  # factor que se pide a las piezas impresas, elegido antes de calcular


def write_checks(box: Box) -> None:
    """Los requisitos y los dos estudios. La peor carga es la marcha atrás con el par de entrada de diseño: 1 + R/S veces en el freno bajo y R/S en la salida."""
    faces = lambda pid, want: [f.id for f in box.doc.geometries[box.doc.parts[pid].geometry].faces if want(f, math.hypot(*f.center[:2]))]
    carrier, ring = box.part(f"{PLATE_R}, placa con pilares"), box.part("Corona trasera con plato de salida")
    cases = [("Portasatélites trasero en marcha atrás", carrier, lambda f, r: f.kind == "plane" and abs(r - 55.9) < 0.3 and f.area > 20,
              lambda f, r: f.kind == "cylinder" and abs((f.radius or 0) - 4) < 0.05, NEED["bajo"] * TIN, "Frenado por sus dieciocho uñas; el par entero, por los tres agujeros de los bulones"),
             ("Corona trasera en marcha atrás", ring, lambda f, r: f.kind == "plane" and abs(r - 8.6) < 0.1,
              lambda f, r: f.kind == "other" and 44 < r < 46.5, -RATIO["R"] * TIN, "Sujeta por el hexágono del eje; el par entero, en los flancos de sus dientes"),
             ("Tambor del sol abierto, en marcha atrás", box.part("Tambor del sol"), lambda f, r: f.kind == "plane" and 52 < r < 53.8 and f.center[2] > 72 and f.area > 3,
              lambda f, r: f.kind == "plane" and 52 < r < 53.8 and f.center[2] < 30 and f.area > 15, TIN, "Lo que las ventanas le quitan: el par entra por las ranuras de los discos y sale por las de la campana")]
    for name, pid, held, pushed, torque, why in cases:
        study = box.go("fea.create_study", part=pid, name=name)["id"]
        box.go("fea.set_fixture", study=study, faces=faces(pid, held))
        box.go("fea.set_load", study=study, faces=faces(pid, pushed), kind="moment", value=round(torque, 2), direction="x")
        box.go("checks.add", rule={"kind": "strength", "study": study, "min_factor": SAFETY}, why=why)
    for rule, why in (
        ({"kind": "no_clash"}, "Ninguna pieza se mete en otra en una vuelta entera de cada junta"),
        ({"kind": "clearance", "a": box.part("Tambor del sol"), "b": box.part("Corona delantera con tambor de avance"), "min_mm": 0.5}, "Un tambor gira dentro del otro"),
        ({"kind": "clearance", "a": box.part("Tambor del sol"), "b": box.part("Tapa delantera con soporte del tambor"), "min_mm": 0.2}, "El tambor gira sobre el tubo de la tapa"),
        ({"kind": "clearance", "a": box.part("fd1"), "b": box.part("ad1"), "min_mm": 0.15}, "Los discos sueltos no se arrastran"),
        ({"kind": "size", "max_mm": [220, 180, 180]}, "Cabe en una mesa de trabajo y se enseña entera"),
        ({"kind": "mass", "max_kg": 4}, "Se mueve con las dos manos"),
    ):
        box.go("checks.add", rule=rule, why=why)


def orient(box: Box) -> None:
    """Cada pieza impresa, apoyada como menos soporte pide."""
    printed = [x["id"] for x in box.go("print.parts")["parts"] if x["include"]]
    box.go("print.orient", parts=printed)
    box.go("print.setup", supports=True, walls=4, infill=40)


def run_gears(box: Box) -> None:
    """Cada marcha con 1 N·m en contra a la salida y el cambio que sube solo. Las simulaciones quedan en el proyecto, para verlas."""
    for name in GEARS:
        r = simulate(box, [{"name": name}], duration=1.5, speed=720, load=0.0 if name == "N" else math.copysign(1.0, RATIO[name]), load_from=0.3, title=f"Marcha {name}", shift={"start": 0.1})
        report(r, name)
    r = simulate(box, [{"name": "N", "up": 0}, {"name": "1", "up": 175}, {"name": "2", "up": 450, "down": 100}, {"name": "3", "down": 300}], duration=5, load=0.5, load_from=0.8,
                 drive={"points": [{"t": 0, "value": 0}, {"t": 0.4, "value": 250}, {"t": 4, "value": 900}, {"t": 5, "value": 900}]}, shift={"seconds": 0.25, "start": 0.6}, title="Cambio automático N-1-2-3")
    report(r, "cambio solo")


def report(r: dict[str, Any], name: str) -> None:
    for g in r["gears"]:
        if g["gear"] in RATIO:
            print(f"{name:12} {g['gear']} a {g['at_s']:.2f} s: medida {g.get('ratio', math.nan):.4f}, cuenta {RATIO[g['gear']]:.4f}")
        else:
            print(f"{name:12} {g['gear']} a {g['at_s']:.2f} s: no transmite")
    print("             ", "estable" if r["stable"] else "INESTABLE", "| contactos", len(r["contacts"]), "| se atraviesan", len(r["passed_through"]), "| descartados", r["ignored_contacts"],
          "|", {c["name"]: (c["state"], c["peak_torque_Nm"], c["lost_J"]) for c in r["clutches"] if c["peak_torque_Nm"]}, "| oscila" if r.get("hunting") else "",
          "| dientes: factor mínimo", min((min(t["bending_factor"], t["contact_factor"]) for t in r.get("teeth") or []), default="-"))


if __name__ == "__main__":
    started = time.time()
    out = Path(next((x for x in sys.argv[1:] if not x.startswith("-")), HERE / "caja-automatica.a3d")).resolve()
    with tempfile.TemporaryDirectory() as home:
        box = Box(Path(home))
        build(box)
        bench(box)
        assemble(box)
        write_checks(box)
        orient(box)
        for key, title in TITLES.items():
            print(f"{title}: {clutch(key)['par_Nm']:.1f} N·m, pide {NEED[key] * TIN:.2f}")
        if "--sin-simular" not in sys.argv:
            run_gears(box)
        if "--final" in sys.argv:
            last = box.go("checks.final")
            for row in last["sections"]:
                print(f"[{row['status']}] {row['name']}: {row['text']}", *row["notes"], *[f"{x['name']}: {x['text']}" for x in row.get("rows", [])], sep="\n    ")
            print(last["text"])
            # Los mapas de tensión pesan 10 MB y se rehacen con fea.solve: en el ejemplo quedan solo los estudios y el veredicto.
            for key in [k for k in box.rt.project.results if k.startswith("fea/")]:
                del box.rt.project.results[key]
        box.go("project.save", path=str(out), overwrite=True)
        box.rt.close()
    print(f"{out.name}: {len(box.doc.parts)} piezas, {out.stat().st_size / 1e6:.1f} MB, {time.time() - started:.0f} s")
