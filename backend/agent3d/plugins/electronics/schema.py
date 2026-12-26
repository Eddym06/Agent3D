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
_ID = r"^[A-Za-z][\w-]{0,40}$"
SILENT_KINDS = {"passive", "connector", "unmodeled", "transistor", "ic"}
_PIN = re.compile(r"^[A-Za-z0-9][\w.~+-]{0,15}$")


def _generic() -> dict[str, dict[str, Any]]:
    """Tipos básicos que no están como ficha en `library/` porque todavía no tienen lógica propia."""
    def two(name: str, about: str, props: dict[str, Any], figure: str) -> dict[str, Any]:
        return {"name": name, "kind": "passive", "about": about, "size": [6.3, 2.5, 2.5], "mass_g": 0.2, "rest": 1.0,
                "exit": [0, 1, 0], "props": props, "joined": [],
                "pins": {"1": {"role": "none", "at": [-1.27, 0, 0]}, "2": {"role": "none", "at": [1.27, 0, 0]}},
                "figures": [{"what": "Origen del valor", "value": figure, "assumed": True}]}
    return {
        "resistor": two("Resistencia", "Resistencia de dos patas. Su valor se lee de KiCad; todavía no se simula.",
                        {"resistance": {"default": 1000.0, "min": 0.0, "max": 1e12, "unit": "Ω", "text": "Resistencia entre sus dos patas"}},
                        "Se lee del esquema o de la huella (4k7 = 4700 Ω)"),
        "capacitor": two("Condensador", "Condensador de dos patas. Su valor se lee de KiCad; todavía no se simula.",
                         {"capacitance": {"default": 1e-7, "min": 0.0, "max": 1e3, "unit": "F", "text": "Capacidad entre sus dos patas"}},
                         "Se lee del esquema o de la huella (100n = 100 nF)"),
        "inductor": two("Bobina", "Bobina de dos patas. Su valor se lee de KiCad; todavía no se simula.",
                        {"inductance": {"default": 1e-3, "min": 0.0, "max": 1e6, "unit": "H", "text": "Inductancia entre sus dos patas"}},
                        "Se lee del esquema o de la huella (10uH = 10 µH)"),
        "diode": two("Diodo", "Diodo de dos patas: 1 es el ánodo y 2 el cátodo. Sin modelo de simulación todavía.",
                     {}, "Se reconoce por el prefijo D o por Sim.Device"),
        "led": two("LED", "Diodo que emite luz: 1 es el ánodo y 2 el cátodo. Sin modelo de simulación todavía.",
                   {}, "Se reconoce por el prefijo LED o por Sim.Device LED"),
    }


@lru_cache(maxsize=1)
def catalog() -> dict[str, dict[str, Any]]:
    """Una carpeta por tipo en `library/`: añadir uno no toca ningún archivo común. Lo que lleva `assumed` no sale de una hoja leída."""
    found = {f.parent.name: json.loads(f.read_text("utf-8")) for f in sorted(Path(__file__).with_name("library").glob("*/ficha.json"))}
    return {**_generic(), **found}


def _silent_type(name: str, raw: dict[str, Any]) -> dict[str, Any]:
    """Revisa un tipo sin simular que crea el importador de KiCad: solo necesita pines y datos de pantalla."""
    if not isinstance(raw, dict) or raw.get("kind") not in SILENT_KINDS:
        raise ValueError(f"«{name}» no es un tipo sin simular")
    if not re.fullmatch(r"[a-z][a-z0-9_]{2,40}", name):
        raise ValueError(f"«{name}» no vale como identificador de tipo")
    pins = raw.get("pins")
    if not isinstance(pins, dict) or not 1 <= len(pins) <= 80:
        raise ValueError(f"«{name}» necesita de 1 a 80 pines")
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
        check(data, doc, set())
        return data
    except (ValueError, A3DError) as exc:
        raise A3DError("electronics_invalid", "La electrónica de este proyecto no se puede leer.", details=str(exc),
                       hint="Puede ser de una versión más nueva de Agent3D o estar dañada.") from exc


def store(doc: Document, data: Electronics) -> None:
    if data.components or data.wires or data.programs or data.types or data.board:
        raw = data.model_dump(by_alias=True, exclude=None if data.types else {"types"})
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


def check(data: Electronics, doc: Document, fresh: set[str]) -> None:
    """Rechaza lo que no puede existir. Lo que está mal conectado no es un error: sale como aviso en `net.review`.

    Las referencias a piezas, juntas y cables solo se exigen a lo que se toca ahora (`fresh`): si después se borra una pieza,
    lo demás se puede seguir editando."""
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
                raise A3DError("params_invalid", f"«{cid}» no tiene la propiedad «{key}».", details={"known": sorted(spec)}, status=422)
            if "options" in spec[key]:
                if value not in spec[key]["options"]:
                    raise A3DError("params_invalid", f"{spec[key]['text']}: «{value}» no vale.", details={"known": spec[key]["options"]}, status=422)
                continue
            if isinstance(value, str):
                raise A3DError("params_invalid", f"{spec[key]['text']}: tiene que ser un número.", status=422)
            if not spec[key]["min"] <= value <= spec[key]["max"]:
                raise A3DError("params_invalid", f"{spec[key]['text']}: de {spec[key]['min']} a {spec[key]['max']} {spec[key]['unit']}.".replace(" .", "."), status=422)
        if cid in fresh and c.part and c.part not in doc.parts:
            raise NotFound("part", c.part, list(doc.parts))
        if c.drives and cid in fresh:
            if known[c.type]["kind"] not in ("servo", "motor"):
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
