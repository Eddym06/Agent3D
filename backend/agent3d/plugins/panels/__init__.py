"""Paneles que crea la IA: controles y cifras sobre comandos que ya existen. Son datos, nunca código, HTML ni direcciones."""

from __future__ import annotations

import copy
import json
import re
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, ValidationError, model_validator

from ...core.bus import CommandSpec, Context, Params, command, registry
from ...core.errors import A3DError, NotFound
from ...core.project import new_id

MAX_PANELS = 20
MAX_ITEMS = 24
Scalar = float | bool | str
_URL = re.compile(r"(?:https?:|www\.|javascript:|data:)", re.IGNORECASE)


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    @model_validator(mode="after")
    def _plain(self) -> Model:
        # Los textos se enseñan tal cual; una dirección externa en un panel solo serviría para engañar.
        for name in ("title", "note", "label", "text"):
            if _URL.search(str(getattr(self, name, "") or "")):
                raise ValueError(f"`{name}` no puede llevar direcciones")
        return self


class Source(Model):
    """De dónde sale una cifra."""

    command: str = Field(description="Comando de consulta, por ejemplo «joints.list»")
    params: dict[str, Any] = {}
    path: str = Field(max_length=200, description="Camino hasta el valor dentro del resultado. Claves separadas por puntos; en una lista, un número o clave=valor "
                                                  "para buscar: «joints.id=j_1a2b3c4d.value»")


class Option(Model):
    label: str = Field(min_length=1, max_length=60)
    value: Scalar


class Item(Model):
    kind: Literal["slider", "number", "switch", "choice", "button", "reading", "text"]
    label: str = Field("", max_length=80)
    text: str = Field("", max_length=400, description="Solo en kind = text")
    unit: str = Field("", max_length=12)
    digits: int = Field(2, ge=0, le=6)
    command: str | None = Field(None, description="Controles: comando que se ejecuta. Solo edit o session que no pidan permiso, no trabajos")
    params: dict[str, Any] = Field({}, description="Controles: parámetros fijos del comando")
    slot: str | None = Field(None, max_length=200, description="Controles con valor: camino dentro de `params` donde se pone el valor, por ejemplo «value» o «translate.2»")
    min: float | None = None
    max: float | None = None
    step: float | None = Field(None, gt=0)
    options: list[Option] = Field([], max_length=12)
    source: Source | None = Field(None, description="reading: la cifra. En un control, su valor actual, para que el mando no mienta")

    @model_validator(mode="before")
    @classmethod
    def _copied(cls, raw: Any) -> Any:
        """`live` sale en panels.list. Quien copie un elemento de ahí para editarlo no debe tropezar con él."""
        return {k: v for k, v in raw.items() if k != "live"} if isinstance(raw, dict) else raw

    @model_validator(mode="after")
    def _shape(self) -> Item:
        if self.kind == "text":
            if not self.text.strip():
                raise ValueError("un texto necesita `text`")
            return self
        if not self.label.strip():
            raise ValueError("falta `label`")
        if self.kind == "reading":
            if self.source is None or self.command:
                raise ValueError("una cifra lleva `source` y no lleva `command`")
            return self
        if not self.command:
            raise ValueError("falta `command`")
        if (self.slot is None) != (self.kind == "button"):
            raise ValueError("`slot` es obligatorio en los controles con valor y sobra en los botones")
        if self.kind == "slider" and (self.min is None or self.max is None or self.min >= self.max):
            raise ValueError("un deslizador necesita `min` menor que `max`")
        if self.kind == "choice" and len(self.options) < 2:
            raise ValueError("una lista necesita al menos dos opciones")
        return self


Bench = Annotated[Literal["assemble", "motion", "making", "steps", "strength", "review", "produce"], BeforeValidator(lambda v: "produce" if v == "print" else v)]
_BENCHES = "Bancos donde se ve: assemble, motion, making, steps, strength, review, produce. Vacío = en todos. Pon solo donde sirva: arriba del todo estorba"


class Panel(Model):
    id: str
    title: str = Field(min_length=1, max_length=60)
    note: str = Field("", max_length=300)
    author: Literal["human", "agent", "system"] = "agent"
    benches: list[Bench] = []
    items: list[Item] = Field(min_length=1, max_length=MAX_ITEMS)


# --- Reglas ------------------------------------------------------------------------------------


def _spec(name: str) -> CommandSpec:
    spec = registry.get(name)
    if spec.name.startswith("panels.") or not spec.agent:
        raise A3DError("panel_command", f"Un panel no puede usar {spec.name}.")
    return spec


def _control(name: str) -> CommandSpec:
    spec = _spec(name)
    if spec.kind not in ("edit", "session") or spec.confirm or spec.job or spec.blocking:
        why = "pide permiso" if spec.confirm else "es un cálculo largo" if spec.job else "no es un cambio que se pueda deshacer ni de vista"
        raise A3DError("panel_command", f"{spec.name} no puede ser un control: {why}.",
                       hint="Usa un comando de tipo edit o session que no pida permiso. Los tipos están en /api/commands.")
    return spec


def _query(name: str) -> CommandSpec:
    spec = _spec(name)
    if spec.kind != "query" or spec.job or spec.blocking:
        raise A3DError("panel_command", f"{spec.name} no puede dar una cifra: no es una consulta.", hint="Usa un comando de tipo query.")
    return spec


def _put(params: dict[str, Any], slot: str, value: Any) -> dict[str, Any]:
    """Copia de los parámetros con el valor en su sitio."""
    out = copy.deepcopy(params)
    node: Any = out
    keys = slot.split(".")
    for i, key in enumerate(keys):
        last = i == len(keys) - 1
        try:
            if isinstance(node, list):
                index = int(key)
                if not 0 <= index < len(node):
                    raise IndexError
                if last:
                    node[index] = value
                else:
                    node = node[index]
            elif last:
                node[key] = value
            else:
                node = node.setdefault(key, {})
        except (ValueError, IndexError, TypeError, AttributeError) as exc:
            raise A3DError("panel_slot", f"El hueco «{slot}» no encaja en los parámetros.", hint="En una lista escribe antes todos sus elementos y usa su posición, desde 0.") from exc
    return out


def _validate(spec: CommandSpec, params: dict[str, Any], label: str) -> None:
    try:
        spec.params.model_validate(params)
    except ValidationError as exc:
        e = exc.errors()[0]
        raise A3DError("panel_params", f"«{label}» no encaja con {spec.name}: {'.'.join(map(str, e['loc'])) or 'parámetros'}: {e['msg']}", status=422) from exc


def samples(item: Item) -> list[Any]:
    if item.kind == "switch":
        return [True, False]
    if item.kind == "choice":
        return [o.value for o in item.options]
    low, high = item.min, item.max
    return [v for v in (low, high) if v is not None] or [0.0]


def check_item(item: Item) -> None:
    """Un panel se comprueba entero al crearlo: ningún mando puede ejecutar algo que falle por su forma."""
    if item.command:
        spec = _control(item.command)
        for value in samples(item) if item.slot else [None]:
            _validate(spec, _put(item.params, item.slot, value) if item.slot else item.params, item.label)
    if item.source:
        _validate(_query(item.source.command), item.source.params, item.label)


def pluck(value: Any, path: str) -> Any:
    """Sigue un camino dentro de un resultado. El error dice qué claves hay en el punto donde se perdió."""
    for key in filter(None, path.split(".")):
        found: Any = None
        ok = False
        if isinstance(value, dict):
            ok, found = key in value, value.get(key)
            known: Any = list(value)[:40]
        elif isinstance(value, list):
            known = f"lista de {len(value)}"
            if "=" in key:
                name, _, want = key.partition("=")
                found = next((x for x in value if isinstance(x, dict) and str(x.get(name)) == want), None)
                ok = found is not None
            elif key.lstrip("-").isdigit() and -len(value) <= int(key) < len(value):
                ok, found = True, value[int(key)]
        else:
            known = type(value).__name__
        if not ok:
            raise A3DError("panel_path", f"El camino «{path}» se pierde en «{key}».", hint="Ejecuta la consulta y mira su resultado.", details={"available": known})
        value = found
    if value is not None and not isinstance(value, (int, float, str, bool)):
        raise A3DError("panel_path", f"El camino «{path}» no llega a un valor suelto.", hint="Baja un nivel más.",
                       details={"available": list(value)[:40] if isinstance(value, dict) else f"lista de {len(value)}"})
    return value


# --- Almacén -----------------------------------------------------------------------------------


def _load(ctx: Context) -> dict[str, Panel]:
    """Paneles guardados. Los que no superan las reglas de hoy (archivo ajeno, comando retirado) no se ofrecen."""
    out = {}
    for raw in (ctx.doc.ext.get("panels") or {}).get("items", []):
        try:
            panel = Panel.model_validate(raw)
            for item in panel.items:
                check_item(item)
        except (ValidationError, A3DError):
            continue
        out[panel.id] = panel
    return out


def _store(ctx: Context, panels: dict[str, Panel]) -> None:
    ctx.doc.ext["panels"] = {"items": [json.loads(p.model_dump_json(exclude_defaults=True)) | {"id": p.id, "title": p.title, "author": p.author} for p in panels.values()]}


def _get(ctx: Context, pid: str) -> Panel:
    panels = _load(ctx)
    if pid not in panels:
        raise NotFound("panel", pid, list(panels))
    return panels[pid]


def _read(ctx: Context, panel: Panel) -> list[dict[str, Any]]:
    known: dict[str, Any] = {}
    out = []
    for i, item in enumerate(panel.items):
        if item.source is None:
            continue
        key = json.dumps([item.source.command, item.source.params], sort_keys=True)
        if key not in known:
            known[key] = ctx.app.bus.execute(item.source.command, item.source.params, actor="system")  # Leer no mueve el cursor de la IA
        res = known[key]
        row: dict[str, Any] = {"item": i, "label": item.label, "unit": item.unit}
        try:
            if not res.ok:
                raise A3DError(res.error["code"], res.error["message"])
            row["value"] = pluck(res.result, item.source.path)
        except A3DError as exc:
            row |= {"value": None, "error": exc.message, **({"available": exc.details["available"]} if isinstance(exc.details, dict) and "available" in exc.details else {})}
        out.append(row)
    return out


def _row(panel: Panel) -> dict[str, Any]:
    items = []
    for item in panel.items:
        row = item.model_dump()
        if item.command:
            spec = registry.get(item.command)
            # Se puede ejecutar mientras se arrastra: o es de vista, o sus pasos se juntan en uno al deshacer.
            row["live"] = spec.kind == "session" or spec.merge
        items.append(row)
    return {**panel.model_dump(exclude={"items"}), "items": items}


class CreateParams(Params):
    title: str = Field(min_length=1, max_length=60)
    note: str = Field("", max_length=300, description="Para qué sirve, en una frase")
    benches: list[Bench] = Field([], description=_BENCHES)
    items: list[Item] = Field(min_length=1, max_length=MAX_ITEMS)


_EXAMPLE = {"title": "Mordaza", "note": "Abre y cierra para ver cuánto cabe.", "benches": ["assemble", "motion"], "items": [
    {"kind": "slider", "label": "Apertura", "unit": "mm", "min": -30, "max": 30, "step": 0.5, "command": "joints.set_value", "params": {"joint": "j_jaw"}, "slot": "value",
     "source": {"command": "joints.list", "path": "joints.id=j_jaw.value"}},
    {"kind": "button", "label": "Volver al montaje", "command": "joints.reset"}]}


@command("panels.create", "Crear panel", kind="edit", examples=[_EXAMPLE])
def create(ctx: Context, p: CreateParams) -> dict[str, Any]:
    """Crea un panel a medida para el usuario: deslizadores, números, interruptores, listas y botones que ejecutan un comando existente, y cifras que salen de una
    consulta. Úsalo cuando vaya a repetir el mismo ajuste muchas veces. Los controles solo admiten comandos edit o session que no pidan permiso; las cifras, comandos
    query. En `source` pon de dónde sale el valor actual de cada control. Se comprueba entero al crearlo y `readings` te devuelve las cifras ya leídas: si alguna trae
    `error`, corrígela con panels.update. No admite código, HTML ni direcciones. Se guarda con el proyecto y se puede deshacer."""
    panels = _load(ctx)
    if len(panels) >= MAX_PANELS:
        raise A3DError("too_many_panels", f"Ya hay {MAX_PANELS} paneles.", hint="Borra alguno con panels.delete.")
    for item in p.items:
        check_item(item)
    panel = Panel(id=new_id("panel"), title=p.title.strip(), note=p.note.strip(), author=ctx.actor, benches=p.benches, items=p.items)
    _store(ctx, {**panels, panel.id: panel})
    return {"panel": panel.id, "readings": _read(ctx, panel)}


class PanelParams(Params):
    panel: str = Field(description="Id del panel, por ejemplo panel_1a2b3c4d")


class UpdateParams(PanelParams):
    title: str | None = Field(None, min_length=1, max_length=60)
    note: str | None = Field(None, max_length=300)
    benches: list[Bench] | None = Field(None, description=_BENCHES)
    items: list[Item] | None = Field(None, min_length=1, max_length=MAX_ITEMS, description="Sustituye todos los elementos")


@command("panels.update", "Editar panel", kind="edit", examples=[{"panel": "panel_1a2b3c4d", "title": "Apertura de la mordaza"}])
def update(ctx: Context, p: UpdateParams) -> dict[str, Any]:
    """Cambia el título, la nota, dónde se ve o los elementos de un panel. Solo toca lo que envíes."""
    panels = _load(ctx)
    old = _get(ctx, p.panel)
    for item in p.items or []:
        check_item(item)
    new = old.model_copy(update={k: v for k, v in (("title", p.title), ("note", p.note), ("benches", p.benches), ("items", p.items)) if v is not None})
    _store(ctx, {**panels, new.id: new})
    return {"panel": new.id, "readings": _read(ctx, new)}


@command("panels.delete", "Quitar panel", kind="edit")
def delete(ctx: Context, p: PanelParams) -> dict[str, Any]:
    """Quita un panel. Lo que se cambió con él se queda como está. Se puede deshacer."""
    panels = _load(ctx)
    gone = _get(ctx, p.panel)
    _store(ctx, {k: v for k, v in panels.items() if k != gone.id})
    return {"deleted": gone.title}


@command("panels.list", "Listar paneles")
def list_(ctx: Context) -> list[dict[str, Any]]:
    """Paneles del proyecto con sus elementos. El número de elemento que piden panels.set y panels.read es su posición, desde 0."""
    return [_row(p) for p in _load(ctx).values()]


@command("panels.read", "Leer panel", examples=[{"panel": "panel_1a2b3c4d"}])
def read(ctx: Context, p: PanelParams) -> list[dict[str, Any]]:
    """Valores actuales de un panel: cada cifra y la posición de cada control que declare `source`."""
    return _read(ctx, _get(ctx, p.panel))


class SetParams(PanelParams):
    item: int = Field(ge=0, description="Posición del control en el panel, desde 0")
    value: Annotated[Scalar | None, Field(description="Valor nuevo; no hace falta en un botón")] = None


@command("panels.set", "Usar un control", kind="control", blocking=True, examples=[{"panel": "panel_1a2b3c4d", "item": 0, "value": 12.5}])
def set_(ctx: Context, p: SetParams) -> dict[str, Any]:
    """Mueve un control de un panel o pulsa un botón: ejecuta su comando con ese valor. Es lo mismo que hace la persona con el ratón.
    El cambio queda en el historial con el nombre del comando y se puede deshacer."""
    panel = _get(ctx, p.panel)
    if p.item >= len(panel.items) or not panel.items[p.item].command:
        raise A3DError("panel_item", "Ese elemento del panel no es un control.", details={"controls": [i for i, x in enumerate(panel.items) if x.command]})
    item, value = panel.items[p.item], p.value
    params = item.params
    if item.slot:
        if item.kind == "switch":
            fits = isinstance(value, bool)
        elif item.kind == "choice":
            fits = any(value == o.value and isinstance(value, bool) == isinstance(o.value, bool) for o in item.options)
        else:
            fits = isinstance(value, (int, float)) and not isinstance(value, bool) and (item.min is None or value >= item.min - 1e-9) and (item.max is None or value <= item.max + 1e-9)
        if not fits:
            raise A3DError("panel_value", f"«{item.label}» no admite ese valor.", details={"min": item.min, "max": item.max, "options": [o.value for o in item.options] or None})
        params = _put(item.params, item.slot, value)
    res = ctx.app.bus.execute(item.command or "", params, actor=ctx.actor)
    if not res.ok:
        raise A3DError(res.error["code"], res.error["message"], hint=res.error.get("hint"), details=res.error.get("details"))
    return {"command": res.command, "result": res.result}
