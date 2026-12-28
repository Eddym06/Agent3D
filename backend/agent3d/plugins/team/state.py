"""Quién está trabajando ahora: nombres, colores, pausas y lo que cada IA ha leído. Vive en memoria; el plano, en `plan.py`."""

from __future__ import annotations

import threading
import time
import weakref
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from ...core.bus import CommandSpec, Params
from ...core.errors import A3DError
from ...core.models import Actor, Session
from ...core.runtime import Change
from ...core.sharing import MISSING, Key, Touch, _plain, _shared_list, head, name_of, overlap
from . import plan as sheet
from .bench import Benches

if TYPE_CHECKING:
    from ...core.runtime import Runtime

MAX_MEMBERS = 3  # La que diseña, la del taller y, si falta un componente, la que lo hace
ROLES = {"design": "diseño", "workshop": "entorno y fabricación", "parts": "componentes"}
AWAY = 1800.0  # s sin llamar: ya no cuenta como presente
SILENT = 300.0  # s: su nombre se puede volver a usar

# Lo que afecta a todos a la vez: solo la directora y la persona.
RESERVED = {"project.new", "project.open", "project.restore", "project.rename", "versions.restore", "versions.delete", "motion.live_start", "motion.live_control", "motion.live_pull",
            "motion.live_drive", "motion.live_release", "motion.live_apply", "electronics.start", "scenes.demo", "scenes.demo_press", "scenes.demo_edit", "scenes.demo_delete"}
# Lo que puede hacer cada papel sin que nadie se lo reparta: el taller monta el lugar y cuenta cómo se fabrica; componentes amplía el catálogo. Ninguno cambia el diseño.
STAGE = {"scenes.demo", "scenes.demo_press", "scenes.demo_edit", "scenes.demo_delete"}
WORKSHOP_DATA = {"scenes", "making", "guide", "gestures", "print", "cnc"}
DESIGN_DATA = {"electronics", "forge", "fits", "importer", "retouch", "fea"}
ALWAYS = {"team.join", "team.leave", "team.wait", "team.status", "team.ask", "team.answer"}  # También en pausa


@dataclass
class Member:
    name: str
    director: bool
    color: int  # 0 = el naranja de la IA; de 1 en adelante, los demás
    joined: int  # Revisión al entrar: lo anterior cuenta como leído
    called: float = field(default_factory=time.time)
    paused: bool = False
    waiting: bool = False
    doing: str = ""
    module: str | None = None  # En cuál trabaja, si lleva varios
    role: str = "design"
    seen: dict[Key, int] = field(default_factory=dict)
    read: set[str] = field(default_factory=set)
    news: list[dict[str, Any]] = field(default_factory=list)
    last: dict[str, Any] | None = None


COSMETIC = (("pose",), ("visible",), ("locked",), ("color",), ("name",), ("supply",), ("purchase",))
_teams: weakref.WeakKeyDictionary[Any, Team] = weakref.WeakKeyDictionary()


def _granted(role: str, key: Key, old: Any, now: Any) -> bool:
    """¿Le toca esto por su papel, aunque la pieza sea de otra?"""
    if role == "workshop":
        return key[0] == "steps" or (key[0] == "parts" and key[2:3] in (("supply",), ("purchase",))) or (key[0] == "ext" and key[1] in WORKSHOP_DATA)
    if role != "parts" or key[:2] != ("ext", "electronics"):
        return False
    # Con el primer tipo llega también el cajón vacío del circuito: eso no es montar nada.
    return key[2:3] == ("types",) or (old is MISSING and (not now or key[2:3] in (("version",), ("source",))))


def team_of(rt: Any) -> Team:
    return _teams[rt]


class Team:
    def __init__(self, rt: Runtime) -> None:
        self.rt = weakref.proxy(rt)
        self.members: dict[str, Member] = {}
        self.stopped = False
        self.shown = False  # La interfaz cree que hay equipo
        self.lock = threading.RLock()  # Solo para esta memoria; dentro no se toma el candado del bus
        self.bell = threading.Condition()
        self.benches = Benches(self.rt, self.announce)

    # --- Presencia ----------------------------------------------------------------------------

    def present(self) -> list[Member]:
        now = time.time()
        return [m for m in list(self.members.values()) if m.waiting or now - m.called < AWAY]

    @property
    def active(self) -> bool:
        return bool(self.present())

    def get(self, name: str) -> Member:
        member = self.members.get(sheet.slug(name))
        if member is None:
            raise A3DError("team_unknown", f"No hay ninguna IA «{name}» en el equipo.", status=409, hint='Entra antes con team.join (`name`) y usa ese nombre en `as`.', details={"known": list(self.members)})
        return member

    def join(self, name: str, director: bool, back: bool, revision: int, role: str | None = None) -> Member:
        key = sheet.slug(name)
        if not key or key in (sheet.PERSON, "ia", "todas"):
            raise A3DError("params_invalid", f"«{name}» no vale como nombre.", status=422, hint="Uno corto, de letras o números: brazo, base, electronica.")
        with self.lock:
            now = time.time()
            for gone in [m.name for m in self.members.values() if not m.waiting and now - m.called > AWAY and m.name != key]:
                del self.members[gone]
            old = self.members.get(key)
            if old and not back and (old.waiting or now - old.called < SILENT):
                raise A3DError("name_taken", f"Ya hay una IA que se llama «{key}».", status=409, hint="Elige otro nombre. Si eres tú y se cortó la conexión, repite con back=true.")
            boss = next((m for m in self.members.values() if m.director and m.name != key), None)
            if director and boss:
                if boss.waiting or now - boss.called < SILENT:
                    raise A3DError("director_taken", f"La directora ya es «{boss.name}».", status=409, hint="Entra como ayudante.")
                boss.director, boss.color = False, self._color(key)
            if old is None and len(self.members) >= MAX_MEMBERS:
                raise A3DError("team_full", f"El equipo está completo: {MAX_MEMBERS} IA.", status=409, hint="Espera a que salga una: la que diseña, la del taller y, si hace falta, la de componentes.")
            member = old or Member(key, director, 0, revision)
            if director or (old is None):
                member.director = director
                member.color = 0 if director else self._color(key)
            member.role = "design" if director else role or member.role
            member.called, member.joined = now, revision
            member.seen.clear()
            self.members[key] = member
        self.sync()
        return member

    def _color(self, name: str) -> int:
        used = {m.color for m in self.members.values() if m.name != name}
        return next(i for i in range(1, MAX_MEMBERS + 1) if i not in used)

    def leave(self, name: str) -> None:
        with self.lock:
            self.members.pop(name, None)
            self.benches.drop(name)
            self.rt.views.pop(name, None)
            if not self.members:
                self.stopped = False
        self.sync()

    def sync(self) -> None:
        """Lo que depende de que haya equipo, y aviso a la interfaz."""
        shared = self.active
        if self.rt.project.shared != shared:
            self.rt.project.shared = shared
            self.rt.publish_project("system")
        self.announce()

    def announce(self) -> None:
        if not self.members and not self.shown:
            return  # Sin equipo, ni un evento
        self.shown = bool(self.members)
        self.rt.hub.publish("team.changed", {"team": self.public()}, "system")
        with self.bell:
            self.bell.notify_all()

    def public(self) -> dict[str, Any]:
        doc = self.rt.project.document
        rows = []
        for m in self.present():
            mine = [k for k, x in sheet.modules(doc).items() if x["who"] == m.name]
            rows.append({"name": m.name, "director": m.director, "role": m.role, "color": m.color, "paused": m.paused or self.stopped, "waiting": m.waiting, "doing": m.doing, "modules": mine, "last": m.last, "called": round(m.called, 1), "bench": self.benches.url(m.name)})
        return {"active": bool(rows), "stopped": self.stopped, "members": sorted(rows, key=lambda r: r["color"])}

    def inbox(self, name: str) -> list[dict[str, Any]]:
        """Lo que le han escrito y no ha leído, y las respuestas a lo suyo."""
        m = self.members.get(name)
        read = m.read if m else set()
        return [x for x in sheet.read(self.rt.project.document)["messages"] if (x["to"] == name and x["id"] not in read) or (x["from"] == name and x["reply"] and "r" + x["id"] not in read)]

    def take(self, name: str) -> list[dict[str, Any]]:
        """Lo nuevo, y otra vez las preguntas sin contestar: impiden entregar, así que no pueden perderse de vista."""
        out = self.inbox(name)
        ids = {x["id"] for x in out}
        out = [x for x in sheet.read(self.rt.project.document)["messages"] if x["to"] == name and x["kind"] == "ask" and not x["done"] and x["id"] not in ids] + out
        if m := self.members.get(name):
            m.read |= {("r" if x["from"] == name else "") + x["id"] for x in out}
        return out

    # --- Antes de cada comando ------------------------------------------------------------------

    def gate(self, spec: CommandSpec, params: Params, actor: Actor, by: str | None) -> None:
        if self.rt.project.shared != self.active:
            self.sync()  # Entró alguien, o el último lleva demasiado sin llamar
        if actor != "agent":
            return
        member = None
        if by:
            if spec.name == "team.join":
                return
            member = self.get(by)
            member.called = time.time()
        elif not self.active:
            return
        changes = spec.kind != "query" and spec.name not in ALWAYS
        if changes and (self.stopped or (member and member.paused)):
            raise self._halted(member)
        if member and member.director:
            return
        opens = spec.name in ("import.step", "import.mesh") and getattr(params, "mode", "") == "replace"
        if (spec.name in RESERVED or opens) and not (member and member.role == "workshop" and spec.name in STAGE):
            raise self._reserved(spec.title)
        if spec.name == "project.undo" and (of := getattr(params, "of", None)) and of != by:
            raise self._reserved("Deshacer lo de otra IA")
        if spec.name == "jobs.cancel":
            job = next((j for j in self.rt.jobs.list() if j.id == params.job), None)  # type: ignore[attr-defined]
            if job and (job.actor != "agent" or job.by != by):
                raise self._reserved("Parar el cálculo de otro")

    def _halted(self, member: Member | None) -> A3DError:
        return A3DError("paused", "La persona ha parado a todas las IA." if self.stopped else f"La persona te ha puesto en pausa, «{member.name if member else ''}».", status=409,
                        hint="No se ha cambiado nada. Puedes leer. Espera con team.wait: avisa cuando puedas seguir.")

    def _reserved(self, title: str) -> A3DError:
        return A3DError("reserved", f"«{title}» afecta a todo el equipo: solo lo hacen la directora y la persona.", status=403, hint="Pídeselo a la directora con team.ask.")

    def opening(self, actor: Actor, by: str | None) -> None:
        if actor == "agent" and self.active and not (by and by in self.members and self.members[by].director):
            raise self._reserved("Abrir otro proyecto")

    # --- Antes de guardar cada cambio -------------------------------------------------------------

    def guard(self, change: Change) -> None:
        """Pausa, dueño de cada pieza y cambios pisados. Lo mira en el cambio real, no en el comando."""
        if not self.active or change.actor == "system":
            return
        doc = change.after
        member = self.members.get(change.by) if change.by else None
        agent = change.actor == "agent"
        boss = not agent or bool(member and member.director)
        if agent and (self.stopped or (member and member.paused)):
            raise self._halted(member)
        mine = {p for m, x in sheet.modules(change.before).items() if member and x["who"] == member.name for p in x["parts"]}
        owner = sheet.owners(change.before)
        if agent and not boss and not change.undoing and (sheet.modules(change.before) or (member and member.role != "design")):
            self._own(change, member, mine, owner)
        if member and not change.undoing:
            self._fresh(change, member)
        content = {k[1] for k in change.leaves if k[0] == "parts" and k[2:3] != ("pose",)}
        content |= {p for k in change.leaves if k[0] == "ext" for p in k[2:] if p in owner}
        self._book(change, member, content, owner)
        if member:
            names = [doc.parts[p].name for p in content if p in doc.parts]
            member.last = {"label": change.label, "at": round(time.time(), 1), "parts": [p for p in content if p in doc.parts][:40], "names": names[:4]}
        who = member.name if member else sheet.PERSON if change.actor == "human" else "otra IA"
        for other in self.present():
            theirs = {doc.parts[p].name for p in content if p in doc.parts and (m := owner.get(p)) and sheet.modules(change.before)[m]["who"] == other.name}
            if theirs and other is not member:
                other.news = [*other.news, {"by": who, "label": change.label, "parts": sorted(theirs)[:6]}][-10:]
        self.announce()

    def _own(self, change: Change, member: Member | None, mine: set[str], owner: dict[str, str]) -> None:
        plan = sheet.modules(change.before)
        locked = {p for m, x in plan.items() if x["status"] == "accepted" for p in x["parts"]}
        touched = self.rt.project.touched

        def wrote(key: Key) -> bool:
            t = touched.get(head(key), {}).get(key)
            return t is None or (t.actor, t.by) == (change.actor, change.by)

        allowed = (lambda p: p in mine and p not in locked) if member else (lambda p: p not in owner)
        role = member.role if member else "design"
        rest = {k: v for k, v in change.leaves.items() if not _granted(role, k, *v)}
        found = sheet.trespass(change.before, change.after, rest, allowed, wrote, member is not None)
        if role != "design" and not found:  # Con papel propio, lo que es diseño tampoco se toca aunque no nombre ninguna pieza
            found = next((k for k in rest if k[0] == "ext" and k[1:2] and k[1] in DESIGN_DATA), None)
        if found:
            what = name_of(found, change.before, change.after)
            part = found[1] if found[0] == "parts" else next((k for k in found[2:] if k in change.before.parts), None)
            module = owner.get(part or "")
            if module and part in mine:
                raise A3DError("module_accepted", f"El módulo «{plan[module]['name']}» ya está aceptado: no se toca {what}.", status=409, hint="Si hace falta cambiarlo, pide a la directora que te lo devuelva (team.ask).")
            who = plan[module]["who"] if module else None
            whose = f"es de «{who}» (módulo «{plan[module]['name']}»)" if module and who else f"es del módulo «{plan[module]['name']}», que no tiene a nadie" if module else "no es de tu módulo"
            if role != "design" and not module:
                whose = f"tu papel es {ROLES[role]}, no el diseño"
            hint = "Dile a la llamada quién eres con `as`." if member is None else f'No se ha cambiado nada. Pídelo con team.ask, to="{who or sheet.DIRECTOR}".'
            raise A3DError("not_yours", f"No puedes cambiar {what}: {whose}.", status=403, hint=hint, details={"part": part, "module": module, "owner": who})
        if member and role != "design" and not self._module(change.before, member) and any(k[0] == "parts" and len(k) == 2 for k in change.leaves):
            raise A3DError("not_yours", f"Las piezas del proyecto las pone quien diseña: tu papel es {ROLES[role]}.", status=403, hint="Pídeselo con team.ask.")
        if member and any(k[0] == "parts" and len(k) == 2 and old is MISSING for k, (old, _) in change.leaves.items()) and not self._module(change.before, member):
            raise A3DError("no_module", "No tienes ningún módulo abierto donde poner piezas nuevas.", status=409, hint="Pide uno a la directora con team.ask, o coge uno libre con team.join y `module`.")

    def _module(self, doc: Any, member: Member) -> str | None:
        """Donde van las piezas nuevas: el módulo que está haciendo o, si no, el que le toca empezar."""
        now = sheet.modules(doc).get(member.module or "")
        if now and now["who"] == member.name and now["status"] != "accepted":
            return member.module
        order = {"working": 0, "returned": 0, "todo": 1, "delivered": 2}
        mine = [(order[x["status"]], k) for k, x in sheet.modules(doc).items() if x["who"] == member.name and x["status"] in order]
        return min(mine, key=lambda m: m[0])[1] if mine else None

    def _book(self, change: Change, member: Member | None, content: set[str], owner: dict[str, str]) -> None:
        """Las piezas nuevas entran en el módulo de quien las hizo, y tocar algo entregado lo devuelve a «en marcha»."""
        plan = change.after.ext.get(sheet.KEY)
        if not plan or not plan.get("modules"):
            return
        table = {k: dict(x) for k, x in plan["modules"].items()}
        new = [k[1] for k, (old, _) in change.leaves.items() if k[0] == "parts" and len(k) == 2 and old is MISSING]
        home = self._module(change.before, member) if member else None
        if home:
            table[home]["parts"] = [*table[home]["parts"], *(p for p in new if p not in owner and not any(p in x["parts"] for x in table.values()))]
        # Verla de otro color o con otro nombre no obliga a entregar otra vez.
        shaped = {k[1] for k in change.leaves if k[0] == "parts" and k[2:] not in COSMETIC} | {p for k in change.leaves if k[0] == "ext" for p in k[2:]}
        hit = {owner[p] for p in content & shaped if p in owner} | ({home} if home and new else set())
        for m in hit & table.keys():
            if table[m]["status"] in ("todo", "delivered", "returned", "accepted"):
                table[m]["status"] = "working"
        if table != plan["modules"]:
            change.after.ext[sheet.KEY] = {**plan, "modules": table}

    # --- Cambios pisados ----------------------------------------------------------------------------

    def _seen(self, member: Member, key: Key) -> int:
        if key[0] != "ext":
            return max(member.joined, member.seen.get(("id", key[1] if len(key) > 1 else key[0]), 0))
        ids = [k for k in key[2:] if k in self.rt.project.document.parts] or ["*"]
        return max(member.joined, member.seen.get(("ext", "*"), 0), *(member.seen.get(("ext", key[1], i), 0) for i in ids))

    def _fresh(self, change: Change, member: Member) -> None:
        """Rechaza el cambio si otro tocó lo mismo después de la última vez que esta IA lo leyó."""
        carried = any(k[0] == "joints" and k[-1] == "value" for k in change.leaves)
        stale: list[tuple[Key, Touch]] = []
        for key in change.leaves:
            if _shared_list(key) or sheet.leftover(key, change.leaves[key][1], change.before.parts) or (carried and key[0] == "parts" and key[2:] == ("pose",)):
                continue
            for k, t in self.rt.project.touched.get(head(key), {}).items():
                if key[0] != "ext" and len(k) < len(key):
                    continue  # Lo creó entero: no hay ningún cambio que se vaya a perder
                if t.actor != "system" and (t.actor, t.by) != ("agent", member.name) and overlap(k, key) and t.revision > self._seen(member, key):
                    stale.append((key, t))
        if not stale:
            return
        doc, rows, now = change.before, [], time.time()
        for key, t in stale[:8]:
            row = {"what": name_of(key, doc), "by": t.by or (sheet.PERSON if t.actor == "human" else "otra IA"), "seconds_ago": round(now - t.at, 1), "label": t.label}
            if key[0] == "ext":
                row["read"] = "forge.read" if key[1] == "forge" else f"los datos de {key[1]}"
            else:
                value = change.leaves[key][0]
                row["now"] = None if value is MISSING else str(_plain(value))[:200]
            rows.append(row)
            if key[:2] != ("ext", "forge"):  # Ya se le ha dicho cómo está; un diseño, en cambio, hay que leerlo entero.
                self._mark(member, key, t.revision)
        first = rows[0]
        design = any(k[:2] == ("ext", "forge") for k, _ in stale)
        raise A3DError("changed_meanwhile", f"{first['what'][0].upper()}{first['what'][1:]} cambió desde que lo leíste: lo hizo «{first['by']}» hace {round(first['seconds_ago'])} s («{first['label']}»).", status=409,
                       hint="No se ha cambiado nada. " + ("Léelo otra vez con forge.read y pon tu cambio encima." if design else "Mira `details.changed` y, si aún lo quieres, repite la llamada."), details={"changed": rows})

    def _mark(self, member: Member, key: Key, revision: int) -> None:
        if key[0] != "ext":
            member.seen["id", key[1] if len(key) > 1 else key[0]] = revision
        else:
            for i in [k for k in key[2:] if k in self.rt.project.document.parts] or ["*"]:
                member.seen["ext", key[1], i] = revision

    def after(self, spec: CommandSpec, params: Params, result: Any, actor: Actor, by: str | None, seen: int) -> None:
        """Lo que una consulta le enseñó a una IA cuenta como leído."""
        member = self.members.get(by) if by else None
        if member is None or spec.kind != "query":
            return
        ids: set[str] = set()

        def scan(node: Any) -> None:
            if isinstance(node, dict):
                for k, v in node.items():
                    if k in ("id", "part", "joint") and isinstance(v, str):
                        ids.add(v)
                    else:
                        scan(v)
            elif isinstance(node, list):
                for v in node:
                    scan(v)

        scan(result)
        for i in ids:
            member.seen["id", i] = max(seen, member.seen.get(("id", i), 0))
            member.seen["ext", spec.plugin, i] = max(seen, member.seen.get(("ext", spec.plugin, i), 0))
        member.seen["ext", spec.plugin, "*"] = seen
        if spec.name == "project.get_state":
            member.seen["id", "name"] = seen
            if "ext" in getattr(params, "include", []):
                member.seen["ext", "*"] = seen

    # --- Vista de cada una --------------------------------------------------------------------------

    def private(self, by: str | None) -> set[str] | None:
        """La directora comparte la vista con la persona, menos la selección. Un ayudante no mueve nada en su pantalla."""
        member = self.members.get(by or "")
        if member is None:
            return None
        return {"selection"} if member.director else set(Session.model_fields)

    def aside(self, name: str) -> dict[str, Any]:
        """Lo que se añade a cada respuesta de una IA con nombre, solo si hay algo que contar."""
        member = self.members.get(name)
        if member is None:
            return {}
        with self.lock:
            news, member.news = member.news, []
        out: dict[str, Any] = {}
        if news:
            out["changed_by_others"] = news
        if n := len(self.inbox(name)):
            out["unread_messages"] = n
        if self.stopped or member.paused:
            out["paused"] = True
        return out


def forget(rt: Any) -> None:
    """Otro proyecto: lo leído ya no sirve."""
    team = team_of(rt)
    team.benches.drop()
    for m in team.members.values():
        m.seen.clear()
        m.news, m.last, m.joined = [], None, rt.project.revision
    team.sync()


__all__ = ["MAX_MEMBERS", "RESERVED", "ROLES", "Member", "Team", "forget", "team_of"]
