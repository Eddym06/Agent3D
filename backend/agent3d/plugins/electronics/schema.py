"""Datos de `doc.ext["electronics"]`: componentes, conexiones y programas. Los tipos de componente salen de `library/ID/ficha.json`."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import ConfigDict, Field, ValidationError, field_validator

from ...core.errors import A3DError, NotFound
from ...core.models import Document, Model, Pose
from .kinds import checked

KEY = "electronics"
FILE = re.compile(r"[A-Za-z][\w-]{0,40}\.(ino|h|hpp|c|cpp)")
MAX_CODE = 200_000
MAX_PINS = 4000  # una pieza sin simular de una placa: hay conectores y procesadores de miles de patas
_ID = r"^[A-Za-z][\w-]{0,40}$"
SILENT_KINDS = {"connector", "unfitted", "unmodeled", "transistor", "ic"}
_PIN = re.compile(r"^[A-Za-z0-9][\w.~+-]{0,15}$")


# Nombre que tiene cada valor en el catálogo, cuando no es el de `devices.py`
RENAMES = {"resistor": {"resistance": "ohms"}, "capacitor": {"capacitance": "farads"}, "inductor": {"inductance": "henries"}}
_GATES = "1A 1B 1Y 2A 2B 2Y GND 3Y 3A 3B 4Y 4A 4B VCC"
_PAIR = "1OUT 1IN- 1IN+ V- 2IN+ 2IN- 2OUT V+"
_amps = lambda count: [f"IN+={k}IN+ IN-={k}IN- OUT={k}OUT V+=V+ V-=V-" for k in range(1, count + 1)]  # noqa: E731
_gates = lambda *ins: [f"{' '.join(f'{x}={k}{x}' for x in ins)} Y={k}Y VCC=VCC GND=GND" for k in range(1, 5 if len(ins) == 2 else 7)]  # noqa: E731
CHIPS = {
    "opamp_dual": ("Operacional doble", "opamp", "Dos operacionales en 8 patas, como el LM358 o el TL072.", _PAIR, _amps(2)),
    "opamp_quad": ("Operacional cuádruple", "opamp", "Cuatro operacionales en 14 patas, como el LM324.", "1OUT 1IN- 1IN+ V+ 2IN+ 2IN- 2OUT 3OUT 3IN- 3IN+ V- 4IN+ 4IN- 4OUT", _amps(4)),
    "comparator_dual": ("Comparador doble", "comparator", "Dos comparadores de colector abierto en 8 patas, como el LM393: la salida necesita una resistencia a positivo.", _PAIR, _amps(2)),
    "comparator_quad": ("Comparador cuádruple", "comparator", "Cuatro comparadores de colector abierto en 14 patas, como el LM339.", "2OUT 1OUT V+ 1IN- 1IN+ 2IN- 2IN+ 3IN- 3IN+ 4IN- 4IN+ V- 4OUT 3OUT", _amps(4)),
    **{f"gates_{k}": (f"Cuatro puertas {k.upper()}", k, f"Cuatro puertas {k.upper()} de dos entradas en 14 patas, como el 74HC{n}.", _GATES, _gates("A", "B")) for k, n in (("nand", "00"), ("and", "08"), ("or", "32"), ("xor", "86"))},
    "gates_nor": ("Cuatro puertas NOR", "nor", "Cuatro puertas NOR de dos entradas en 14 patas, como el 74HC02.", "1Y 1A 1B 2Y 2A 2B GND 3A 3B 3Y 4A 4B 4Y VCC", _gates("A", "B")),
    "gates_not": ("Seis inversores", "not", "Seis inversores en 14 patas, como el 74HC04 o el 74HC14.", "1A 1Y 2A 2Y 3A 3Y GND 4Y 4A 5Y 5A 6Y 6A VCC", _gates("A")),
    "shift_595": ("Registro 74HC595", "hc595", "Registro de desplazamiento de 8 bits con salida retenida, en 16 patas.", "QB QC QD QE QF QG QH GND Q7S MR SRCLK RCLK OE SER QA VCC",
                  [" ".join(f"{p}={p}" for p in "VCC GND SER SRCLK RCLK OE MR QA QB QC QD QE QF QG QH Q7S".split())]),
    "timer_555": ("Temporizador 555", "timer555", "Temporizador clásico: oscila o da pulsos según las resistencias y el condensador que lleve.", "GND TRIG OUT RESET CV THR DIS VCC",
                  ["GND=GND TRIG=TRIG OUT=OUT RESET=RESET CV=CV THR=THR DIS=DIS VCC=VCC"]),
}
_INNER = {"polarity", "tau_s", "tmax_c"}  # cifras que no se ofrecen como ajuste


def _generic() -> dict[str, dict[str, Any]]:
    """Las piezas sueltas de `devices.py` como tipos del catálogo, para ponerlas y cablearlas como cualquier componente."""
    from . import devices

    out: dict[str, dict[str, Any]] = {}
    for name, raw in devices.DEVICES.items():
        renames = RENAMES.get(name, {})
        shown = {v: k for k, v in renames.items()}
        given: dict[str, Any] = {}
        for key, f in raw["figures"].items():
            if key in _INNER:
                continue
            if isinstance(f["value"], str):
                given[key] = {"default": f["value"], "options": list(devices.LED_COLORS), "text": f["what"]}
            else:
                given[shown.get(key, key)] = {"default": f["value"], "min": 0, "max": 1 if key in ("position", "closed", "open_collector") else 1e12, "unit": f.get("unit", ""), "text": f["what"]}
        out[name] = _device(raw["name"], name, raw["about"], {p: p for p in raw["pins"]}, given, renames,
                            [{"what": f["what"], "value": f"{f['value']} {f.get('unit', '')}".strip(), **({"source": f["source"]} if "source" in f else {"assumed": True})} for f in raw["figures"].values()])
    button = _device("Pulsador", "switch", "Cuatro patas: 1 y 2 van unidas por dentro, y 3 y 4 también. Con `closed` = 1 está apretado.", {"1": "1", "2": "3"}, out["switch"]["props"], {}, out["switch"]["figures"])
    button["pins"] = {p: {"role": "none", "at": [x, y, -3.0]} for p, x, y in (("1", -3.25, 2.25), ("2", 3.25, 2.25), ("3", -3.25, -2.25), ("4", 3.25, -2.25))}
    supply = _device("Fuente de laboratorio", "supply", "Da la tensión que se le ponga, para encender una placa. Avisa si se le pide más corriente que `amps`.", {"POS": "POS", "NEG": "NEG"},
                     {"volts": {"default": 12.0, "min": 0, "max": 60, "unit": "V", "text": "Tensión"}, "amps": {"default": 3.0, "min": 0.001, "max": 100, "unit": "A", "text": "Corriente a partir de la que avisa"},
                      "ohms": {"default": 0.02, "min": 0.001, "max": 100, "unit": "Ω", "text": "Resistencia interna"}}, {}, [{"what": "Cifras", "value": "una fuente ideal con su resistencia", "assumed": True}])
    supply["pins"]["POS"] |= {"role": "source", "volts": 12.0}
    supply["pins"]["NEG"] |= {"role": "ground"}
    out |= {tid: _chip(out, tid, *raw) for tid, raw in CHIPS.items()}
    from .switching import FIGURES, PINS

    converter = _device("Regulador conmutado", "converter", "Reductor o elevador, promediado: mantiene su salida y no simula sus pulsos. Necesita su bobina, y su divisor en FB.", {p: p for p in PINS},
                        {k: {"default": v, "min": 0, "max": 1e12, "unit": unit, "text": text} for k, (v, unit, text) in FIGURES.items()}, {}, [{"what": text, "value": f"{v} {unit}".strip(), "assumed": True} for v, unit, text in FIGURES.values()])
    from .processors import types

    return {**out, **types(), "converter": converter, "button": {**button, "joined": [["1", "2"], ["3", "4"]]}, "supply": supply}


def _chip(known: dict[str, dict[str, Any]], tid: str, name: str, device: str, about: str, pads: str, units: list[str]) -> dict[str, Any]:
    """Un chip con varias unidades iguales. `pads`: patas en orden. `units`: de cada una, qué pata del chip es cada pata de la pieza."""
    inner = known.get(device, {})
    names = pads.split()
    chip = _device(name, "chip", about, {p: p for p in names if p != "NC"}, inner.get("props", {}), {}, inner.get("figures", [{"what": "Umbrales", "value": "un tercio y dos tercios de la alimentación, los de su hoja", "assumed": True}]))
    return {**chip, "pads": {str(k + 1): p for k, p in enumerate(names) if p != "NC"}, "units": [{"device": device, "maps": dict(pair.split("=") for pair in unit.split())} for unit in units]}


def _device(name: str, device: str, about: str, maps: dict[str, str], given: dict[str, Any], renames: dict[str, str], figures: list[dict[str, Any]]) -> dict[str, Any]:
    """`maps`: pata de `devices.py` → pata del componente."""
    wide = 2.54 * (len(maps) - 1)
    return {"name": name, "kind": "device", "device": device, "about": about, "size": [max(wide, 5.0), 3.0, 4.0], "mass_g": 0.3, "rest": 3.0, "exit": [0, 0, -1], "props": given, "joined": [],
            "maps": maps, "renames": renames, "pins": {p: {"role": "none", "at": [round(2.54 * k - wide / 2, 2), 0, -3.0]} for k, p in enumerate(maps.values())}, "figures": figures}


@lru_cache(maxsize=1)
def catalog() -> dict[str, dict[str, Any]]:
    """Una carpeta por tipo en `library/`: añadir uno no toca ningún archivo común. Lo que lleva `assumed` no sale de una hoja leída."""
    found = {f.parent.name: json.loads(f.read_text("utf-8")) for f in sorted(Path(__file__).with_name("library").glob("*/ficha.json"))}
    loose = _generic()
    return {**loose, **{tid: _shaped(loose[x["base"]], x) if x["kind"] == "device" else x for tid, x in found.items()}}


def _shaped(plain: dict[str, Any], own: dict[str, Any]) -> dict[str, Any]:
    """Una pieza suelta con cuerpo propio: su ficha trae medidas, patas y, si es un modelo concreto, sus cifras en `defaults`."""
    given = {k: {**p, "default": own.get("defaults", {}).get(k, p["default"])} for k, p in plain["props"].items()}
    return {**plain, **{k: v for k, v in own.items() if k not in ("base", "defaults")}, "props": given, "figures": own["figures"] + ([] if "defaults" in own else plain["figures"])}


def _silent_type(name: str, raw: dict[str, Any]) -> dict[str, Any]:
    """Revisa un tipo sin simular que crea el importador de KiCad: solo necesita pines y datos de pantalla."""
    if not isinstance(raw, dict) or raw.get("kind") not in SILENT_KINDS:
        raise ValueError(f"«{name}» no es un tipo sin simular")
    if not re.fullmatch(r"[a-z][a-z0-9_]{2,40}", name):
        raise ValueError(f"«{name}» no vale como identificador de tipo")
    pins = raw.get("pins")
    if not isinstance(pins, dict) or not 1 <= len(pins) <= MAX_PINS:
        raise ValueError(f"«{name}» necesita de 1 a {MAX_PINS} pines")
    for pin, info in pins.items():
        if not isinstance(pin, str) or not _PIN.fullmatch(pin):
            raise ValueError(f"el pin «{pin}» de «{name}» no vale")
        if not isinstance(info, dict) or info.get("role") not in ("none", "signal", "data", "power", "ground", "gpio", "source", "bus", "motor", "output"):
            raise ValueError(f"el pin «{pin}» de «{name}» no tiene un papel válido")
        at = info.get("at")
        if not isinstance(at, (list, tuple)) or len(at) != 3 or any(not isinstance(v, (int, float)) for v in at):
            raise ValueError(f"el pin «{pin}» de «{name}» necesita `at` con tres números")
    for key in ("name", "about"):
        if not isinstance(raw.get(key), str) or not raw[key]:
            raise ValueError(f"a «{name}» le falta `{key}`")
    return {**raw, "props": raw.get("props", {}), "joined": raw.get("joined", []), "part_numbers": raw.get("part_numbers", [])}


class Drives(Model):
    """La junta que mueve un actuador: valor de la junta = scale × ángulo del servo o del eje del motor + offset."""

    joint: str
    scale: float = 1.0
    offset: float = 0.0

    @field_validator("scale")
    @classmethod
    def _moves(cls, v: float) -> float:
        if abs(v) < 1e-6:
            raise ValueError("no puede ser cero")
        return v


class Component(Model):
    type: str = Field(description="Tipo del catálogo, por ejemplo servo_sg90")
    name: str = Field("", max_length=80)
    part: str | None = Field(None, description="Pieza a la que va unido. Sin `pose`, esa pieza ya es su forma y no se dibuja otra")
    pose: Pose | None = Field(None, description="Dónde se dibuja su modelo, mm. En los ejes de `part` si la hay; si no, en el mundo")
    props: dict[str, float | str] = {}
    drives: Drives | None = Field(None, description="Junta que mueve, si es un actuador")


class Wire(Model):
    """Unión eléctrica entre dos pines. No dice por dónde va: eso es un cable del plugin `cables`, y `cable` apunta a él."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True, serialize_by_alias=True)

    a: str = Field(alias="from", description="componente.PIN, con el nombre impreso en la placa: uno.D9")
    b: str = Field(alias="to", description="componente.PIN")
    color: str = Field("", max_length=20)
    kind: str = Field("", max_length=40, description="Libre: jumper_mm, jumper_mf, pista…")
    cable: str | None = None


class Program(Model):
    language: Literal["arduino"] = "arduino"
    board: str = "arduino:avr:uno"
    files: dict[str, str] = Field({}, description="Nombre → texto. Uno acaba en .ino")

    @field_validator("files")
    @classmethod
    def _files(cls, files: dict[str, str]) -> dict[str, str]:
        for name in files:
            if not FILE.fullmatch(name):
                raise ValueError(f"«{name}» no vale como nombre: letras, números, - y _, y acabar en .ino, .h, .hpp, .c o .cpp")
        if sum(map(len, files.values())) > MAX_CODE:
            raise ValueError("el programa es demasiado largo")
        return files


class Electronics(Model):
    version: Literal[1] = 1
    source: Literal["manual", "pcb"] = "manual"
    components: dict[str, Component] = {}
    wires: dict[str, Wire] = {}
    programs: dict[str, Program] = {}
    types: dict[str, dict[str, Any]] = Field({}, description="Tipos propios de este proyecto: ficha como las del catálogo")
    board: dict[str, Any] = Field({}, description="De dónde salió la placa de KiCad y su huella, sin rutas del equipo")

    @property
    def known(self) -> dict[str, dict[str, Any]]:
        """Los tipos que se pueden usar aquí: los de la biblioteca y los del proyecto."""
        return {**self.types, **catalog()} if self.types else catalog()


def load(doc: Document) -> Electronics:
    """Lo guardado puede venir de un archivo ajeno: pasa las mismas comprobaciones que un comando antes de usarse o compilarse."""
    raw = doc.ext.get(KEY)
    try:
        data = Electronics.model_validate(raw or {})
        data.types = {k: (_silent_type(k, v) if isinstance(v, dict) and v.get("kind") in SILENT_KINDS else checked(k, v)) for k, v in data.types.items()}
        _turn_old_diodes(data)
        check(data, doc, set())
        return data
    except (ValueError, A3DError) as exc:
        raise A3DError("electronics_invalid", "La electrónica de este proyecto no se puede leer.", details=str(exc),
                       hint="Puede ser de una versión más nueva de Agent3D o estar dañada.") from exc


def _turn_old_diodes(data: Electronics) -> None:
    """Antes las patas de un diodo eran 1 y 2, como en KiCad, donde la 1 es el cátodo."""
    old = {f"{cid}.{n}": f"{cid}.{pin}" for cid, c in data.components.items() if c.type in ("diode", "led") for n, pin in (("1", "K"), ("2", "A"))}
    for w in data.wires.values() if old else ():
        w.a, w.b = old.get(w.a, w.a), old.get(w.b, w.b)


def store(doc: Document, data: Electronics) -> None:
    if data.components or data.wires or data.programs or data.types or data.board:
        raw = data.model_dump(mode="json", by_alias=True, exclude=None if data.types else {"types"})
        if not data.board:
            raw.pop("board", None)
        doc.ext[KEY] = raw
    else:
        doc.ext.pop(KEY, None)


def program(files: dict[str, str], board: str) -> Program:
    try:
        return Program(board=board, files={k: v.replace("\r\n", "\n") for k, v in files.items()})
    except ValidationError as exc:
        raise A3DError("params_invalid", exc.errors()[0]["msg"].removeprefix("Value error, "), status=422) from exc


def board_of(data: Electronics, cid: str) -> str:
    """Para qué placa se compila. Lo que no es una placa lo rechaza `check` con su explicación."""
    return str(data.known[component(data, cid).type].get("board", "arduino:avr:uno"))


def absent(ident: str, known: list[str], what: str = "el componente") -> A3DError:
    return A3DError("component_not_found", f"No existe {what} «{ident}».", status=404, details={"known": known[:50]}, hint="Consulta el circuito con electronics.get.")


def component(data: Electronics, cid: str) -> Component:
    if cid not in data.components:
        raise absent(cid, list(data.components))
    return data.components[cid]


def prop(data: Electronics, c: Component, key: str) -> Any:
    return c.props.get(key, data.known[c.type]["props"][key]["default"])


def props(data: Electronics, c: Component) -> dict[str, Any]:
    return {key: prop(data, c, key) for key in data.known[c.type]["props"]}


def boards(data: Electronics) -> list[str]:
    return [cid for cid, c in data.components.items() if data.known[c.type]["kind"] == "board"]


def figures_of(spec: dict[str, Any], how: dict[str, Any]) -> dict[str, Any]:
    """Las propiedades de un componente con los nombres que usa el motor. Una resistencia de 0 Ω es un puente: existe, y casi no cae tensión en ella."""
    figs = {spec["renames"].get(k, k): v for k, v in how.items()}
    if spec["device"] == "resistor" and "ohms" in figs:
        figs["ohms"] = max(float(figs["ohms"]), 1e-3)
    return figs


def check(data: Electronics, doc: Document, fresh: set[str]) -> None:
    """Rechaza lo que no puede existir. Lo que está mal conectado no es un error: sale como aviso en `net.review`.

    Las referencias a piezas, juntas y cables solo se exigen a lo que se toca ahora (`fresh`): si después se borra una pieza,
    lo demás se puede seguir editando."""
    from . import devices

    known = data.known
    for cid, c in data.components.items():
        if not re.match(_ID, cid):
            raise A3DError("params_invalid", f"«{cid}» no vale como identificador.", hint="Letras, números, - y _, empezando por letra.", status=422)
        if c.type not in known:
            raise A3DError("component_type", f"No hay ningún componente «{c.type}» en el catálogo.", hint="Consulta electronics.catalog.",
                           details={"known": sorted(known)}, status=404)
        spec = known[c.type]["props"]
        for key, value in c.props.items():
            if key not in spec:
                raise A3DError("params_invalid", f"«{cid}» no tiene la propiedad «{key}».", hint=f"Tiene: {', '.join(sorted(spec)) or 'ninguna'}.", details={"known": sorted(spec)}, status=422)
            if "options" in spec[key]:
                if value not in spec[key]["options"]:
                    raise A3DError("params_invalid", f"{spec[key]['text']}: «{value}» no vale.", details={"known": spec[key]["options"]}, status=422)
                continue
            if "min" not in spec[key] or spec[key]["min"] is None:  # Texto libre
                if len(str(value)) > 200:
                    raise A3DError("params_invalid", f"{spec[key]['text']}: como mucho 200 letras.", status=422)
                continue
            if isinstance(value, str):
                raise A3DError("params_invalid", f"{spec[key]['text']}: tiene que ser un número.", status=422)
            if not spec[key]["min"] <= value <= spec[key]["max"]:
                raise A3DError("params_invalid", f"{spec[key]['text']}: de {spec[key]['min']} a {spec[key]['max']} {spec[key]['unit']}.".replace(" .", "."), status=422)
        kind = known[c.type].get("device")
        if cid in fresh and c.props and kind in devices.DEVICES and "units" not in known[c.type]:
            try:  # Lo que la simulación no admitiría se dice ahora, no al encender
                devices.parameters(kind, figures_of(known[c.type], c.props))
            except A3DError as exc:
                raise A3DError("params_invalid", f"«{cid}»: {exc.message}", hint=exc.hint, status=422) from exc
        if cid in fresh and c.part and c.part not in doc.parts:
            raise NotFound("part", c.part, list(doc.parts))
        if c.drives and cid in fresh:
            if known[c.type]["kind"] not in ("servo", "motor", "stepper", "brushless", "solenoid"):
                raise A3DError("params_invalid", f"«{cid}» no mueve nada: `drives` es para actuadores.", status=422)
            if c.drives.joint not in doc.joints:
                raise NotFound("joint", c.drives.joint, list(doc.joints))
            if doc.joints[c.drives.joint].type not in ("revolute", "slider"):
                raise A3DError("joint_motor", f"Un motor no puede mover «{doc.joints[c.drives.joint].name}».", hint="Usa una junta de giro o de avance.")
    for wid, w in data.wires.items():
        for end in (w.a, w.b):
            cid, _, pin = end.partition(".")
            pins = known[component(data, cid).type]["pins"]
            if pin not in pins:
                raise A3DError("pin_not_found", f"El cable «{wid}» va a «{end}», que no existe.", details={"known": list(pins)}, status=404,
                               hint="Un extremo es componente.PIN, con el nombre impreso en la placa.")
        if w.a == w.b:
            raise A3DError("params_invalid", f"El cable «{wid}» une un pin consigo mismo.", status=422)
        if wid in fresh and w.cable and w.cable not in doc.cables:
            raise NotFound("cable", w.cable, list(doc.cables))
    for cid, p in data.programs.items():
        if known[component(data, cid).type]["kind"] != "board":
            raise A3DError("params_invalid", f"«{cid}» no es una placa: no lleva programa.", status=422)
        if p.board != known[data.components[cid].type]["board"]:
            raise A3DError("params_invalid", f"El programa de «{cid}» es para otra placa ({p.board}).", status=422)
