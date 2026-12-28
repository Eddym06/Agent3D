"""Las comprobaciones de un componente entero, compartidas por `scripts/componente.py` y la sincronización.

Mira que ficha, lógica, modelo y forma de montaje casen entre sí. No juzga si es bonito: para eso están las imágenes de
`ver-componente.mjs`. Si se le da otra carpeta de biblioteca, comprueba una pieza antes de copiarla, sin tocar la de verdad."""

from __future__ import annotations

import json
import math
import struct
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from ...core.errors import A3DError
from ...core.runtime import Runtime
from ..forge import engine
from ..forge import library as forge_library
from .kinds import SPECS, checked
from .parts import Battery, Motor, Servo

ROOT = Path(__file__).resolve().parents[4]
SPEC_DIR = ROOT / "backend/agent3d/plugins/electronics/library"
MODEL_DIR = ROOT / "frontend/src/plugins/electronics/library"
MAX_KB = {"board": 900}  # Una placa lleva sus rótulos en una textura; lo demás, 700


class Report:
    def __init__(self, echo: bool = True) -> None:
        self.bad: list[str] = []
        self.lines: list[str] = []
        self.echo = echo

    def line(self, text: str) -> None:
        self.lines.append(text)
        if self.echo:
            print(text)

    def check(self, ok: bool, good: str, bad: str) -> bool:
        self.line(f"  {'bien ' if ok else 'FALLA'}  {good if ok else bad}")
        if not ok:
            self.bad.append(bad)
        return ok


def glb_boxes(path: Path) -> tuple[dict[str, tuple[list[float], list[float]]], dict[str, list[float]], int]:
    """Caja de cada nodo con todo lo que cuelga de él, en mm; dónde está cada nodo, y cuántos triángulos hay en total."""
    raw = path.read_bytes()
    if len(raw) < 20 or raw[:4] != b"glTF":
        raise ValueError("no empieza por «glTF»")
    j = json.loads(raw[20 : 20 + struct.unpack_from("<I", raw, 12)[0]])
    if not isinstance(j, dict):
        raise ValueError("los datos JSON del GLB no son un objeto")
    boxes: dict[str, tuple[list[float], list[float]]] = {}
    places: dict[str, list[float]] = {}
    triangles = 0

    def walk(i: int, at: list[float], scale: list[float]) -> tuple[list[float], list[float]]:
        nonlocal triangles
        n = j["nodes"][i]
        if ("mesh" in n or n.get("children")) and ("matrix" in n or n.get("rotation", [0, 0, 0, 1])[:3] != [0, 0, 0]):
            raise ValueError(f"el nodo «{n.get('name', i)}» está girado: gira la malla, no el nodo")
        at = [a + s * t for a, s, t in zip(at, scale, n["matrix"][12:15] if "matrix" in n else n.get("translation", [0, 0, 0]), strict=True)]
        places[n.get("name", str(i))] = at
        scale = [a * b for a, b in zip(scale, n.get("scale", [1, 1, 1]), strict=True)]
        lo, hi = [math.inf] * 3, [-math.inf] * 3
        for p in j["meshes"][n["mesh"]]["primitives"] if "mesh" in n else []:
            a = j["accessors"][p["attributes"]["POSITION"]]
            triangles += j["accessors"][p["indices"]]["count"] // 3 if "indices" in p else a["count"] // 3
            whole = {5120: 127, 5122: 32767}.get(a["componentType"], 1) if a.get("normalized") else 1
            if max(map(abs, [*a["min"], *a["max"]])) <= 1:
                whole = 1  # Los modelos de antes guardaban los límites ya divididos; la norma los pide en crudo
            for k in range(3):
                ends = [at[k] + scale[k] * a[side][k] / whole for side in ("min", "max")]
                lo[k], hi[k] = min(lo[k], *ends), max(hi[k], *ends)
        for child in n.get("children", []):
            clo, chi = walk(child, at, scale)
            lo, hi = [min(x) for x in zip(lo, clo, strict=True)], [max(x) for x in zip(hi, chi, strict=True)]
        boxes[n.get("name", str(i))] = (lo, hi)
        return lo, hi

    ends = [walk(i, [0, 0, 0], [1, 1, 1]) for i in j["scenes"][j.get("scene", 0)]["nodes"]]
    boxes[""] = ([min(x) for x in zip(*(e[0] for e in ends), strict=True)], [max(x) for x in zip(*(e[1] for e in ends), strict=True)])
    return boxes, places, triangles


def _drawable(path: Path) -> bool:
    raw = path.read_bytes()
    j = json.loads(raw[20 : 20 + struct.unpack_from("<I", raw, 12)[0]])
    meshes = [n["mesh"] for n in j["nodes"] if n.get("name", "").startswith("pantalla") and "mesh" in n]
    return bool(meshes) and all("TEXCOORD_0" in p["attributes"] for m in meshes for p in j["meshes"][m]["primitives"])


def logic(r: Report, spec: dict) -> None:
    """La lógica con estas cifras, sin placa ni cables: que dé lo que promete la ficha."""
    kind = spec["kind"]
    if kind == "servo":
        s, low, high = Servo(spec["servo"], 500, 2500), spec["props"]["pulse_min"]["default"], spec["props"]["pulse_max"]["default"]
        s.low, s.high = low, high
        reached = []
        for pulse in (low, high):
            for i in range(400):
                s.listen([(1, i * 20_000.0), (0, i * 20_000.0 + pulse)])
                s.step(i * 20_000.0 + pulse, 0.02, True, False)
            reached.append(s.angle)
        r.check(abs(reached[0]) < 2 and abs(reached[1] - spec["servo"]["travel_deg"]) < 2, f"lógica: con {low:g} y {high:g} µs va de {reached[0]:.0f} a {reached[1]:.0f}°, con {s.torque:.3f} N·m", f"la lógica no recorre el servo entero: {reached}")
    elif kind == "motor":
        m = Motor(spec["motor"])
        for _ in range(4000):
            m.feel((spec["motor"]["volts"] - m.k * m.speed) / m.ohms, spec["motor"]["volts"], 1.0)
            m.step(0.002)
        got, want = m.state()["rpm"], spec["motor"]["rpm"]
        r.check(abs(got - want) < 0.03 * want, f"lógica: a {spec['motor']['volts']:g} V da {got} rpm en vacío y {m.grip * spec['motor']['stall_mA']:.1f} mN·m frenado", f"la lógica da {got} rpm y la ficha dice {want}")
    elif kind == "battery":
        for config in spec["battery"]["configs"]:
            base = {k: p["default"] for k, p in spec["props"].items()}
            b = Battery(spec["battery"], {**base, "config": config, "charge": 100, "reversed": 0})
            r.check(b.emf > 0, f"lógica: en {config}, {b.emf:.2f} V, {b.ohms:.2f} Ω y {b.cell['mAh'] * b.side:.0f} mAh", f"en {config} no da tensión")
    elif kind == "driver":
        d = spec["driver"]
        lost = d["drop_V"] + (d["high_ohms"] + d["low_ohms"]) * 0.5
        r.check(lost < 12, f"lógica: con 500 mA se pierden {lost:.1f} V por el camino", f"con 500 mA se perderían {lost:.1f} V")


def model(r: Report, spec: dict, path: Path) -> tuple[list[float], list[float]] | None:
    if not r.check(path.is_file(), f"modelo: {path.stat().st_size / 1024 if path.is_file() else 0:.0f} kB", f"falta {path.name} en {path.parent}: node modelos/empaquetar.mjs origen.glb destino.glb"):
        return None
    try:
        boxes, places, triangles = glb_boxes(path)
    except (ValueError, KeyError, struct.error, json.JSONDecodeError, TypeError) as exc:
        r.check(False, "", f"el modelo no se puede leer: {exc}")
        return None
    r.check(path.stat().st_size <= MAX_KB.get(spec["kind"], 700) * 1024 and triangles <= 80_000, f"modelo: {triangles} triángulos", f"el modelo pesa demasiado: {path.stat().st_size // 1024} kB y {triangles} triángulos")
    kind = spec["kind"]
    need = {"servo": ["eje", "brazo"], "motor": ["eje"], "stepper": ["eje"], "brushless": ["rotor"], "solenoid": ["embolo"]}.get(kind, [])
    if kind == "battery":
        # Solo las pilas AA se ponen aparte en sus sitios; las demás van dibujadas en el modelo
        need = []
        if {"alcalina", "nimh"} & set(spec["battery"]["cells"]):
            need = [f"celda_{i + 1}" for i in range(spec["battery"]["count"])]
            need += [f"contactos_{c}" for c in spec["battery"]["configs"]] if len(spec["battery"]["configs"]) > 1 else []
    if kind == "lcd":
        need = ["pantalla"]
        r.check(_drawable(path), "modelo: se puede dibujar en su pantalla", "la malla de `pantalla` no tiene coordenadas de textura: la aplicación no puede escribir en ella")
    missing = [n for n in need if n not in boxes]
    r.check(not missing, f"modelo: nodos {', '.join(need) or 'sin partes móviles'}", f"al modelo le faltan los nodos {', '.join(missing)}: lo que se mueve va en su nodo")
    lo, hi = boxes.get("body", boxes[""])
    # `size` es el cuerpo como lo da la hoja, sin orejas ni cables: el modelo puede asomar un poco más, nunca quedarse corto
    want = sorted(spec["size"])
    sizes = [sorted(h - low for low, h in zip(*box, strict=True)) for box in ((lo, hi), boxes[""])]
    fits = [x for x in sizes if all(w - max(1, 0.04 * w) <= g <= w + max(4.5, 0.2 * w) for g, w in zip(x, want, strict=True))]
    shown = " × ".join(f"{h - low:.1f}" for low, h in zip(lo, hi, strict=True))
    r.check(bool(fits), f"modelo: el cuerpo mide {shown} mm", f"el cuerpo mide {shown} mm y `size` dice {spec['size']}")
    low, high = boxes[""]
    lost = [k for k, p in spec["pins"].items() if p["role"] != "none" and any(not a - 3 <= v <= b + 3 for v, a, b in zip(p["at"], low, high, strict=True))]
    r.check(not lost, "modelo: todos los pines caen en él", f"pines fuera del modelo: {', '.join(lost)}. ¿Mismo origen y mismos ejes?")
    away = [k for k, p in spec["pins"].items() if f"pin_{k}" in places and math.dist(places[f"pin_{k}"], p["at"]) > 0.5]
    r.check(not away, "modelo: sus pines y los de la ficha están en el mismo sitio", f"pines que no coinciden con los del modelo: {', '.join(away)}")
    return lo, hi


@contextmanager
def _library_entry(name: str, path: Path) -> Iterator[None]:
    """Durante la comprobación, `biblioteca.NOMBRE` es este archivo: así se revisa una copia temporal sin instalarla."""
    original = forge_library.entries

    def entries():
        table = original()
        table[name] = forge_library._load_file(path)
        return table

    forge_library.entries = entries
    try:
        yield
    finally:
        forge_library.entries = original


def mounting(r: Report, name: str, spec: dict, body: tuple[list[float], list[float]] | None, forma: Path) -> None:
    if not forma.is_file():
        r.line("  aviso  sin forma.forge: no se podrá usar dentro de un ensamble con `use`")
        return
    head = [line for line in forma.read_text(encoding="utf-8").splitlines() if line.startswith("// @")]
    lacking = [k for k in ("título", "montaje", "caras") if not any(line.startswith(f"// @{k}:") for line in head)]
    r.check(not lacking, "montaje: cabecera completa", f"a la cabecera de forma.forge le falta {', '.join(lacking)}")
    source = f'forgedown 1\nassembly "x" {{\n  use c = biblioteca.{name}\n  place c at [0, 0, 0]\n}}'
    with _library_entry(name, forma):
        try:
            built = engine.make_assembly(source)
        except A3DError as exc:
            r.check(False, "", f"forma.forge no se construye: {exc}")
            return
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home:  # Por la misma puerta que la IA: materiales, colores y juntas de verdad
            app = Runtime(Path(home))
            out = app.bus.execute("forge.create", {"source": source})
            app.close()
    r.check(out.ok, "montaje: la aplicación lo crea", f"la aplicación no lo crea: {(out.error or {}).get('message')} {(out.error or {}).get('hint') or ''}")
    loose = [p.name for p in built.pieces if p.settings.get("supply") != "buy" or "weighs" not in p.settings]
    if r.check(not loose, "montaje: piezas compradas y con peso", f"sin `supply buy` o sin `weighs`: {', '.join(loose)}"):
        grams = sum(float(p.settings["weighs"]) * p.body.shape.volume * 1e-6 for p in built.pieces)
        r.check(abs(grams - spec["mass_g"]) <= 0.02 * spec["mass_g"], f"montaje: pesa {grams:.1f} g", f"las piezas suman {grams:.1f} g y la ficha dice {spec['mass_g']} g")
    if spec["kind"] in ("servo", "motor", "stepper", "brushless", "solenoid"):
        r.check(len(built.joints) >= 1, "montaje: tiene su eje articulado", "falta la junta del eje: es lo que mueve la lógica")
    if body:
        box = built.pieces[0].body.shape.bounding_box()
        gaps = [abs(a - b) for a, b in zip([*tuple(box.min), *tuple(box.max)], [*body[0], *body[1]], strict=True)]
        r.check(max(gaps) <= max(8, 0.15 * max(spec["size"])), f"montaje: coincide con el modelo (como mucho se aparta {max(gaps):.1f} mm)", f"el cuerpo de forma.forge y el del modelo se apartan {max(gaps):.1f} mm: no comparten origen o ejes")


def review(name: str, ficha: Path, model_path: Path, forma: Path, *, echo: bool = True) -> Report:
    """Un componente entero: ficha, lógica, modelo y forma de montaje. `forma` es su `forma.forge` (aunque no exista)."""
    r = Report(echo)
    r.line(name)
    if not r.check(ficha.is_file(), "ficha: encontrada", f"falta {ficha}"):
        return r
    try:
        raw = json.loads(ficha.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("la ficha tiene que ser un objeto JSON")
        spec = checked(name, raw) if raw.get("kind") in SPECS else raw
        guessed = sum(bool(f.get("assumed")) for f in spec["figures"])
        r.check(True, f"ficha: {len(spec['pins'])} pines, {len(spec['figures']) - guessed} cifras con fuente y {guessed} supuestas", "")
    except (A3DError, json.JSONDecodeError, ValueError, KeyError, TypeError, UnicodeDecodeError) as exc:
        r.check(False, "", str(getattr(exc, "message", exc)))
        return r
    try:
        if spec["kind"] in SPECS:
            logic(r, spec)
        body = model(r, spec, model_path)
        mounting(r, name, spec, body, forma)
    except (A3DError, KeyError, TypeError, ValueError, IndexError, struct.error) as exc:
        r.check(False, "", f"la ficha no casa con su modelo o su forma: {getattr(exc, 'message', exc)}")
    return r
