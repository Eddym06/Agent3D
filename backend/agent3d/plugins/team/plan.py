"""El reparto, tal como se guarda con el proyecto en `ext.team`: módulos, encajes y mensajes. No entra en deshacer."""

from __future__ import annotations

import time
import unicodedata
from collections.abc import Callable, Mapping
from typing import Any, Literal

from pydantic import Field, model_validator

from ...core.bus import Params
from ...core.errors import A3DError
from ...core.models import Document, Vec3
from ...core.project import clone_document, new_id
from ...core.sharing import MISSING, Key, Leaves, text_of

KEY = "team"
PERSON = "persona"
DIRECTOR = "directora"
MAX_MESSAGES = 60
Status = Literal["todo", "working", "delivered", "returned", "accepted"]


def slug(name: str) -> str:
    """Nombre corto: minúsculas, sin espacios. Los acentos se quedan, pero compuestos siempre igual."""
    text = "-".join(unicodedata.normalize("NFC", name).strip().lower().split())
    return "".join(c for c in text if c.isalnum() or c in "-_")[:24]


class ModuleSpec(Params):
    name: str = Field(min_length=1, max_length=40)
    brief: str | None = Field(None, max_length=1500, description="El encargo: qué hace y qué límites tiene")
    who: str | None = Field(None, max_length=40, description="Nombre de la IA; vacío = libre")
    parts: list[str] | None = Field(None, description="Piezas que ya existen y pasan a ser suyas")


class FitSpec(Params):
    name: str = Field(min_length=1, max_length=60)
    kind: Literal["box", "axis", "holes", "measure"] = Field(
        description="box: no salirse de la caja `at`-`to`; axis: cilindro de Ø`d` en el eje `at`+`dir`; holes: taladro en cada punto; measure: la medida `param` de su diseño vale `value`")
    between: list[str] = Field(min_length=1, max_length=6, description="Módulos que lo cumplen")
    at: Vec3 | None = None
    to: Vec3 | None = None
    dir: Vec3 = (0, 0, 1)
    d: float | None = Field(None, gt=0)
    points: list[Vec3] = Field([], max_length=40)
    param: str | None = None
    value: float | None = None
    tol: float = Field(0.3, gt=0, le=10, description="mm")
    note: str = Field("", max_length=300)

    @model_validator(mode="after")
    def _whole(self) -> FitSpec:
        need = {"box": ("at", "to"), "axis": ("at",), "holes": ("points",), "measure": ("param", "value")}[self.kind]
        if lost := [n for n in need if getattr(self, n) in (None, [])]:
            raise ValueError(f"un encaje {self.kind} necesita {' y '.join(lost)}")
        if self.kind == "box" and self.at and self.to and not all(a < b for a, b in zip(self.at, self.to, strict=True)):
            raise ValueError("`at` es la esquina menor de la caja y `to` la mayor")
        if self.kind in ("axis", "holes") and not any(self.dir):
            raise ValueError("`dir` no puede ser cero")
        return self


def read(doc: Document) -> dict[str, Any]:
    raw = doc.ext.get(KEY, {})
    return {"goal": raw.get("goal", ""), "modules": raw.get("modules", {}), "fits": raw.get("fits", {}), "messages": raw.get("messages", [])}


def modules(doc: Document) -> dict[str, dict[str, Any]]:
    return doc.ext.get(KEY, {}).get("modules", {})


def owners(doc: Document) -> dict[str, str]:
    """Pieza → módulo. Las que se borraron se saltan: al deshacer pueden volver."""
    return {p: m for m, x in modules(doc).items() for p in x["parts"] if p in doc.parts}


def own_parts(doc: Document, module: str) -> list[str]:
    return [p for p in modules(doc)[module]["parts"] if p in doc.parts]


def find(doc: Document, name: str) -> str:
    known = modules(doc)
    key = slug(name)
    if key not in known:
        raise A3DError("module_not_found", f"No hay ningún módulo «{name}».", status=404, hint="Míralos con team.status.", details={"known": list(known)})
    return key


def write(app: Any, change: Callable[[dict[str, Any]], Any]) -> Any:
    """Cambia el plano. No es diseño: no se deshace, pero sí queda por guardar."""
    with app.bus.lock:
        project = app.project
        doc = clone_document(project.document)
        plan = {k: v for k, v in read(doc).items()}
        out = change(plan)
        plan["messages"] = plan["messages"][-MAX_MESSAGES:]
        doc.ext[KEY] = plan
        patch = project.cache(doc)
        if patch:
            project.touch()
            app.publish_document(patch, "system")
        return out


def message(plan: dict[str, Any], sender: str, to: str, text: str, part: str | None = None, kind: str = "ask") -> dict[str, Any]:
    """kind: ask = petición que se contesta; tell = indicación; news = aviso automático."""
    out = {"id": new_id("m"), "kind": kind, "from": sender, "to": to, "text": text.strip(), "part": part, "at": round(time.time(), 1), "done": kind == "news", "reply": ""}
    plan["messages"] = [*plan["messages"], out]
    return out


# --- De quién es lo que cambió ----------------------------------------------------------------------


def _ends(value: Any) -> set[str]:
    return {x for x in (getattr(value, "parent", None), getattr(value, "child", None)) if x}


def leftover(key: Key, now: Any, parts: Mapping[str, Any]) -> bool:
    """¿Es solo limpiar lo que quedaba de una pieza ya borrada? Lo hace cualquiera al guardar, sin quererlo."""
    return key[0] == "ext" and now is MISSING and any(k.startswith("p_") and k not in parts for k in key[2:])


def trespass(before: Document, after: Document, changes: Leaves, mine: Callable[[str], bool], wrote: Callable[[Key], bool], strict: bool) -> Key | None:
    """Lo primero que ese autor no puede tocar. `mine` dice si una pieza le vale; `wrote`, si fue el último en tocar esa hoja.
    Con `strict` (un ayudante), lo que es de todo el proyecto tampoco le toca."""
    every = {**before.parts, **after.parts}
    new = {k[1] for k, (old, _) in changes.items() if k[0] == "parts" and len(k) == 2 and old is MISSING}
    ok = lambda pid: pid in new or mine(pid)  # noqa: E731
    joint = lambda jid: after.joints.get(jid) or before.joints.get(jid)  # noqa: E731
    mine_joint = lambda jid: any(ok(p) for p in _ends(joint(jid)))  # noqa: E731
    # Mover una junta propia arrastra lo que cuelga de ella, aunque sea de otro: solo cambia la postura, no el diseño.
    carried = any(k[0] == "joints" and k[-1] in ("value",) and mine_joint(k[1]) for k in changes)
    for key, (old, now) in changes.items():
        section = key[0]
        if section == "parts":
            if not ok(key[1]) and not (carried and key[2:] == ("pose",)):
                return key
        elif section == "joints":
            sides = [_ends(x) for x in (before.joints.get(key[1]), after.joints.get(key[1])) if x]
            if not all(any(ok(p) for p in s) for s in sides):
                return key
        elif section == "couplings":
            link = after.couplings.get(key[1]) or before.couplings.get(key[1])
            if link and not (mine_joint(link.first) or mine_joint(link.second)):
                return key
        elif section == "groups":
            if old is MISSING:
                continue
            inside = [p.id for d in (before, after) for p in d.parts.values() if p.parent == key[1]]
            if any(not ok(p) for p in inside) or (strict and not inside):
                return key
        elif section == "cables":
            ends = {p.anchor.part for x in (before.cables.get(key[1]), after.cables.get(key[1])) if x for p in x.points if p.anchor.part}
            if ends and not any(ok(p) for p in ends):
                return key
        elif section == "annotations":
            at = old.anchor.part if old is not MISSING and len(key) == 2 else getattr(getattr(before.annotations.get(key[1]), "anchor", None), "part", None)
            if at and not ok(at):
                return key
        elif section == "steps":
            if key[1] == "*":
                if strict:
                    return key
                continue
            a, b = (set(x.parts) if x is not MISSING else set() for x in (old, now))
            touched = (a ^ b) or (a | b)
            if any(not ok(p) for p in touched if p in every):
                return key
        elif section == "materials":
            if strict and old is not MISSING:
                return key
        elif section == "ext":
            if key[-1] == "geometries" or (key[1:3] == ("forge", "sets") and (now is MISSING or any(ok(p) for d in (before, after) for p, x in d.ext.get("forge", {}).get("parts", {}).items() if x.get("set") == key[-1]))):
                continue
            if leftover(key, now, every):
                continue
            named = [k for k in key[2:] if k in every]
            if named:
                if not all(ok(p) for p in named):
                    return key
                continue
            text = text_of(old) + text_of(now)
            about = [p for p in every if f'"{p}"' in text]
            if about:
                # Una lista que mezcla lo de varios: vale si lo que cambia es suyo.
                a, b = ({p for p in about if f'"{p}"' in text_of(x)} for x in (old, now))
                if any(not ok(p) for p in (a ^ b) or set(about)):
                    return key
            elif strict and old is not MISSING and not wrote(key):
                return key
        elif strict:
            return key
    return None


__all__ = ["DIRECTOR", "KEY", "PERSON", "FitSpec", "ModuleSpec", "find", "message", "modules", "own_parts", "owners", "read", "slug", "trespass", "write"]
