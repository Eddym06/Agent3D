"""steps.propose: orden de armado por desmontaje inverso.

Con todo montado se busca qué pieza puede salir en línea recta sin chocar; se quita y se repite. Al revés, eso es armar.
Se prefiere sacar primero los tornillos, luego lo que menos piezas toca y, a igualdad, lo más pequeño.
Cuando ninguna sale sola, se busca el grupo más pequeño que sale entero: es lo que se arma antes en la mesa. Para cada dirección
se mira quién estorba a quién; una pieza y todo lo que arrastra, eslabón a eslabón, pueden salir juntas (grafo de bloqueo de Wilson).
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np
from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from ...core.models import Document, Pose, Step
from ...core.project import new_id
from ..motion.kinematics import pose_matrix
from ..motion.mjc import real_gap
from ..motion.shapes import solid
from .bom import stem
from .clash import Scene

FASTENER = re.compile(r"\b(torn\w*|perno\w*|esp[aá]rrago\w*|tuerca\w*|screw\w*|bolt\w*|nut|nuts|prisionero\w*|M\d+([.,]\d+)?\s*[x×]\s*\d+)", re.IGNORECASE)
INSERT = re.compile(r"\binsertos?\b|\bheat[- ]?set\b", re.IGNORECASE)
SIDES = [(0, 0, 1), (1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, -1)]
MAX_PARTS = 400
CONTACT = 0.5  # mm entre superficies a partir de los que dos piezas ya no se apoyan


@dataclass
class Exit:
    direction: np.ndarray
    distance: float
    own_axis: bool  # sale a lo largo de un cilindro propio que encaja en otra pieza
    shut_by: tuple[str, ...] = ()  # si no sale por su eje, las piezas que se lo tapan
    group: tuple[str, ...] = ()  # las demás piezas que salen con ella, en el orden en que se arman en la mesa
    forced: tuple[str, ...] = ()  # las del grupo que solo entran estirando una pieza blanda


SOFT = 200.0  # MPa: por debajo, la pieza se estira con la mano (TPU, goma)


def is_fastener(name: str) -> bool:
    return FASTENER.search(name) is not None


def is_insert(name: str) -> bool:
    """Inserto metálico que se mete en el plástico con el soldador."""
    return INSERT.search(name) is not None


def _axes(doc: Document, pid: str) -> list[np.ndarray]:
    """Ejes de los cilindros de la pieza en el mundo, los de más área primero, sin repetir."""
    part = doc.parts[pid]
    r = pose_matrix(part.home)[:3, :3]
    area: list[tuple[float, np.ndarray]] = []
    for f in doc.geometries[part.geometry].faces:
        if f.kind == "cylinder" and f.axis:
            a = r @ np.array(f.axis)
            for i, (n, b) in enumerate(area):
                if abs(a @ b) > 0.9999:
                    area[i] = n + f.area, b
                    break
            else:
                area.append((f.area, a))
    return [a for _, a in sorted(area, key=lambda x: -x[0])[:3]]


class Planner:
    def __init__(self, ctx: Context, tolerance: float, step_mm: float) -> None:
        self.doc, self.store, self.check = ctx.doc, ctx.geometry, ctx.job.check
        self.scene = Scene(ctx.doc, ctx.geometry, tolerance)
        self.step_mm = step_mm
        self.touch: dict[str, set[str]] = {p: set() for p in ctx.doc.parts}
        ids = list(ctx.doc.parts)
        joined = {frozenset((j.parent, j.child)) for j in ctx.doc.joints.values() if j.parent}
        near: dict[str, set[str]] = {p: set() for p in ids}
        for i, a in enumerate(ids):
            self.check()
            (lo, hi) = self.scene.home_box(a)
            for b in ids[i + 1:]:
                olo, ohi = self.scene.home_box(b)
                if (lo - 0.2 <= ohi).all() and (olo - 0.2 <= hi).all():
                    near[a].add(b)
                    near[b].add(a)
                    # Que se crucen las cajas no basta: una base en L «tocaría» lo que solo tiene encima.
                    if frozenset((a, b)) in joined or real_gap(self.store, self.scene.home(a), self.scene.home(b)) <= CONTACT:
                        self.touch[a].add(b)
                        self.touch[b].add(a)
        for a in ids:  # Si no toca nada de verdad, cuenta lo que tiene cerca.
            if not self.touch[a]:
                for b in near[a]:
                    self.touch[a].add(b)
                    self.touch[b].add(a)
        self.known: dict[tuple[str, int], tuple[str, float] | None] = {}  # quién bloqueó cada salida la última vez
        self.stops: dict[tuple[str, str, tuple[float, ...]], bool] = {}  # si una pieza choca con otra al salir hacia ahí
        self.mates: dict[str, tuple[str, ...]] = {}  # por cada grupo, su pieza principal y las que van con ella

    def directions(self, pid: str) -> list[tuple[np.ndarray, bool]]:
        own = [s * a for a in _axes(self.doc, pid) for s in (1, -1)]
        own.sort(key=lambda d: -d[2])
        out = [(d, True) for d in own]
        out += [(np.array(s, float), False) for s in SIDES if not any(np.dot(s, d) > 0.9999 for d, _ in out)]
        return out

    def exit(self, pid: str, others: list[str]) -> Exit | None:
        ways = []
        for i, (d, own) in enumerate(self.directions(pid)):
            blocker = self.known.get((pid, i))
            if blocker and blocker[0] in others:
                continue  # Lo que la bloqueaba sigue puesto.
            near, reach = self._near(pid, d, others)
            # Un tornillo o una tuerca, por su eje; abajo solo si no hay otra; después, lo más corto, mejor si sube.
            fits = own and any(self.scene.rest(pid, o) > 0 or o in self.touch[pid] for o in others)
            rank = (not (fits and is_fastener(self.doc.parts[pid].name)), bool(d[2] < -0.5), reach * (1.0 if d[2] > 0.5 else 1.4))
            ways.append((rank, i, d, own, near, reach))
        # Se prueban de mejor a peor: la primera que queda libre es la buena, y comprobar choques es lo que cuesta.
        for _, i, d, own, near, reach in sorted(ways, key=lambda w: w[:2]):
            if self._clear(pid, d, near, reach, i):
                shut = () if own else (self.known.get((pid, k)) for k, (_, axial) in enumerate(self.directions(pid)) if axial)
                return Exit(d, reach, own, tuple(dict.fromkeys(x[0] for x in shut if x and x[0] in others)))
        return None

    def _free(self, pid: str, d: np.ndarray, others: list[str], key: int) -> float | None:
        """Distancia (mm) hasta quedar fuera de todo, o None si choca por el camino."""
        near, reach = self._near(pid, d, others)
        return reach if self._clear(pid, d, near, reach, key) else None

    def _near(self, pid: str, d: np.ndarray, others: list[str]) -> tuple[list[tuple[str, float, float]], float]:
        """Con qué se cruza la caja de la pieza al salir, entre qué distancias, y cuánto hay que recorrer para quedar fuera."""
        lo, hi = self.scene.home_box(pid)
        reach = 0.0
        near = []
        for o in others:
            olo, ohi = self.scene.home_box(o)
            leave = math.inf  # recorrido a partir del cual las cajas ya no se tocan
            for k in range(3):
                if d[k] > 1e-9:
                    leave = min(leave, (ohi[k] - lo[k]) / d[k])
                elif d[k] < -1e-9:
                    leave = min(leave, (hi[k] - olo[k]) / -d[k])
            enter = -math.inf
            for k in range(3):
                if d[k] > 1e-9:
                    enter = max(enter, (olo[k] - hi[k]) / d[k])
                elif d[k] < -1e-9:
                    enter = max(enter, (lo[k] - ohi[k]) / -d[k])
                elif hi[k] < olo[k] or ohi[k] < lo[k]:
                    enter = math.inf
            if leave <= 0 or enter >= leave:
                continue
            near.append((o, max(enter, 0.0), leave))
            reach = max(reach, leave)
        return near, reach

    def _clear(self, pid: str, d: np.ndarray, near: list[tuple[str, float, float]], reach: float, key: int) -> bool:
        _, r, p = self.scene.home(pid)
        for s in np.arange(self.step_mm, reach + self.step_mm, max(self.step_mm, reach / 400)):
            self.check()
            for o, enter, leave in near:
                if enter - self.step_mm <= s <= leave + self.step_mm and self.scene.clash(pid, r, p + d * s, o):
                    self.known[pid, key] = o, float(s)
                    return False
        return True

    def hanging(self, out: set[str], left: list[str], base: str) -> set[str]:
        """Lo que se queda en el aire al quitar `out`, sin camino de contactos hasta la base."""
        seen, queue = {base, *out}, [base]
        while queue:
            for x in self.touch[queue.pop()] & set(left) - seen:
                seen.add(x)
                queue.append(x)
        return set(left) - seen

    def splits(self, pid: str, left: list[str], base: str) -> bool:
        return bool(self.hanging({pid}, left, base))

    def _stops(self, a: str, d: np.ndarray, b: str) -> bool:
        key = a, b, tuple(np.round(d, 4) + 0.0)
        if key not in self.stops:
            near, reach = self._near(a, d, [b])
            self.stops[key] = bool(near) and not self._clear(a, d, near, reach, -1)
        return self.stops[key]

    def _drag(self, group: set[str], d: np.ndarray, left: list[str], base: str) -> set[str] | None:
        """Lo que hay que llevarse para que `group` salga hacia `d`, o None si acaba arrastrando a la base."""
        group, queue = set(group), list(group)
        while queue:
            a = queue.pop()
            for b in left:
                if b not in group and self._stops(a, d, b):
                    if b == base:
                        return None
                    group.add(b)
                    queue.append(b)
        return group

    def together(self, left: list[str], base: str) -> tuple[set[str], np.ndarray] | None:
        """El grupo más pequeño que sale entero en línea recta, y hacia dónde."""
        ways = [np.array(d, float) for d in SIDES]
        for x in left:
            ways += [d for a in _axes(self.doc, x)[:1] for d in (a, -a) if not any(d @ w > 0.9999 for w in ways)]
        best: tuple[tuple[int, int, float], set[str], np.ndarray] | None = None
        for i, d in enumerate(ways[:14]):
            done: set[str] = set()
            for x in left:
                if x == base or x in done:
                    continue
                group = self._drag({x}, d, left, base)
                # Lo que solo se apoyaba en el grupo se va con él, si también sale por ahí.
                while group and (loose := self.hanging(group, left, base)):
                    group = self._drag(group | loose, d, left, base)
                done |= group or {x}
                if group and len(group) > 1:
                    rank = len(group), i, 0.0
                    if best is None or rank < best[0]:
                        best = rank, group, d
        return best and (best[1], best[2])

    def undo(self, ids: list[str], base: str, say: Callable[[int], None] = lambda left: None) -> tuple[list[tuple[str, Exit | None]], list[str]]:
        """Desmonta `ids` hasta dejar solo la base: en qué orden y por dónde sale cada una, y las que no han podido."""
        name = lambda x: self.doc.parts[x].name  # noqa: E731
        volume = lambda x: solid(self.store, self.doc.parts[x].geometry).volume  # noqa: E731
        left, removed, stuck = list(ids), [], []
        while len(left) > 1:
            say(len(left))
            order = sorted((x for x in left if x != base),
                           key=lambda x: (not is_fastener(name(x)), self.splits(x, left, base), len(self.touch[x] & set(left)), volume(x)))
            shut: list[str] = []  # Las que se podrían quitar sin dejar nada en el aire, pero no tienen salida recta
            for pid in order:
                out = self.exit(pid, [o for o in left if o != pid])
                if out and shut and self.splits(pid, left, base) and not any(self.exit(x, [o for o in left if o not in (pid, x)]) for x in shut):
                    continue  # Quitar este apoyo dejaría piezas flotando sin liberar a ninguna de las atrapadas.
                if not out and not self.splits(pid, left, base):
                    shut.append(pid)
                if out:
                    removed.append((pid, out))
                    left.remove(pid)
                    break
            else:
                if found := self._bench(left, base):
                    lead, way = found
                    removed.append((lead, way))
                    self.mates[lead] = way.group
                    left = [x for x in left if x != lead and x not in way.group]
                    continue
                pid = (shut or order)[0]
                stuck.append(pid)
                removed.append((pid, None))
                left.remove(pid)
        return removed, stuck

    def _bench(self, left: list[str], base: str) -> tuple[str, Exit] | None:
        """El grupo que sale entero, con su orden de mesa. None si tampoco en la mesa hay forma de armarlo."""
        if not (found := self.together(left, base)):
            return None
        group, d = found
        lead = max(group, key=lambda x: (not is_fastener(self.doc.parts[x].name), solid(self.store, self.doc.parts[x].geometry).volume))
        inner, stuck = self.undo([x for x in left if x in group], lead)
        # Un grupo dentro de otro se cuenta seguido: en la mesa es un solo orden.
        mates = tuple(y for x, way in reversed(inner) for y in (x, *(way.group if way else ())))
        # Estirar una pieza blanda sirve también para la que va dentro de ella.
        forced = (*stuck, *(y for _, way in inner if way for y in way.forced))
        if not all(self.soft(x) or any(self.soft(y) for y in self.touch[x] & group) for x in forced):
            return None
        rest = [x for x in left if x not in group]
        return lead, Exit(d, max(self._near(x, d, rest)[1] for x in group), False, (), mates, forced)

    def soft(self, pid: str) -> bool:
        m = self.doc.materials.get(self.doc.parts[pid].material or "")
        return bool(m and m.young and m.young < SOFT)

    def unit(self, pid: str) -> tuple[str, ...]:
        return pid, *self.mates.get(pid, ())

    def tighten(self, order: list[tuple[str, Exit | None]]) -> list[tuple[str, Exit | None]]:
        """Adelanta cada tornillo hasta justo después de lo que sujeta, si no estorba a lo que viene detrás."""
        # Nunca más tarde de donde estaba: lo que venía después quizá le cierre la entrada.
        rank = {pid: i for i, (pid, _) in enumerate(order)}
        fast = [x for x in order if x[1] and is_fastener(self.doc.parts[x[0]].name)]
        out = [x for x in order if x not in fast]
        for pid, way in fast:
            # Posición en `out` de la primera pieza que iba detrás; los tornillos ya recolocados no cuentan.
            stop = next((i for i, (o, _) in enumerate(out) if rank[o] > rank[pid] and not is_fastener(self.doc.parts[o].name)), len(out))
            at = max((i for i, (o, _) in enumerate(out[:stop]) if self.touch[pid].intersection(self.unit(o))), default=stop - 1) + 1
            for i in range(at, stop):
                other, leave = out[i]
                if leave and any(self._free(x, leave.direction, [pid], -1) is None for x in self.unit(other)):
                    at = i + 1
            # Detrás de sus iguales ya puestos, para que formen un solo paso.
            while at < len(out) and is_fastener(self.doc.parts[out[at][0]].name):
                at += 1
            out.insert(at, (pid, way))
        return self._inserts(out)

    def _inserts(self, order: list[tuple[str, Exit | None]]) -> list[tuple[str, Exit | None]]:
        """Los insertos, justo después de la pieza que los lleva: con lo de encima puesto ya no entraría el soldador."""
        out = [x for x in order if not is_insert(self.doc.parts[x[0]].name)]
        for pid, way in [x for x in order if is_insert(self.doc.parts[x[0]].name)]:
            before = [o for o, _ in order[: [o for o, _ in order].index(pid)]]
            hosts = [(slack, i) for i, (o, _) in enumerate(out) if not is_fastener(self.doc.parts[o].name) and (slack := _seat(self.doc, pid, o)) is not None]
            at = max((i for i, (o, _) in enumerate(out) if o in before), default=-1) + 1
            if hosts:
                host = min(hosts)[1] + 1
                while host < len(out) and is_insert(self.doc.parts[out[host][0]].name):
                    host += 1
                if free := self.exit(pid, [x for o, _ in out[:host] for x in self.unit(o)]):
                    at, way = host, free
                # Los iguales que entran por el mismo lado, seguidos: hacen un solo paso.
                for i in range(at):
                    o, there = out[at - 1 - i]
                    if not is_insert(self.doc.parts[o].name):
                        break
                    if there and way and there.direction @ way.direction > 0.999:
                        at -= i
                        break
            out.insert(at, (pid, way))
        return out

    def base(self, ids: list[str]) -> str:
        """La pieza sobre la que se arma todo: la fijada al suelo o, si no, la que más toca y más pesa."""
        fixed = [j.child for j in self.doc.joints.values() if j.type == "fixed" and j.parent is None and j.child in ids]
        volume = lambda p: solid(self.store, self.doc.parts[p].geometry).volume  # noqa: E731
        most, total = max(len(self.touch[q]) for q in ids), sum(volume(q) for q in ids)
        return max(fixed or ids, key=lambda p: (len(self.touch[p]) >= most * 0.6 or volume(p) >= total * 0.4, volume(p)))


class ProposeParams(Params):
    parts: list[str] | None = Field(None, description="Limitar a estas piezas; si falta, todas las visibles")
    tolerance_mm: float = Field(0.3, ge=0, le=5, description="Solape medio admitido como ajuste")
    step_mm: float = Field(2.0, ge=0.2, le=20, description="Avance entre comprobaciones")
    apply: bool = Field(True, description="Sustituye los pasos actuales (se puede deshacer); false = solo devuelve la propuesta")


@command("steps.propose", "Proponer pasos", kind="control", job=True, targets=lambda p: p.parts or [], examples=[{}, {"apply": False}])
def propose(ctx: Context, p: ProposeParams) -> dict[str, Any]:
    """Genera el orden de armado y la entrada de cada pieza a partir de la geometría: desmonta el conjunto pieza a pieza buscando
    salidas rectas sin choques, y lo invierte. Agrupa tornillos iguales que entran a la vez en la misma zona. Reconoce los
    tornillos por su nombre. Lo que no entra pieza a pieza va como conjunto, con su orden de mesa en la descripción. Límites: solo prueba salidas en línea recta (ejes del mundo y de sus cilindros) y no piensa en
    estabilidad, piezas flexibles ni acceso de la herramienta; revisa los títulos y el orden. Las piezas que no encuentran salida
    van en `stuck`, sin trayectoria."""
    doc, job, project = ctx.doc, ctx.job, ctx.app.project
    ids = list(dict.fromkeys(p.parts)) if p.parts else [x.id for x in doc.parts.values() if x.visible]
    for pid in ids:
        ctx.part(pid)
    if not ids:
        raise A3DError("no_parts", "No hay piezas que armar.", hint="Importa un STEP o muestra las piezas ocultas.")
    if len(ids) > MAX_PARTS:
        raise A3DError("too_many", f"Son {len(ids)} piezas y el máximo es {MAX_PARTS}.", hint="Propón los pasos por conjuntos con `parts`.")
    job.progress(None, "Buscando qué toca a qué")
    plan = Planner(ctx, p.tolerance_mm, p.step_mm)
    base = plan.base(ids)
    removed, stuck = plan.undo(ids, base, lambda left: job.progress(1 - left / len(ids), f"Quedan {left} piezas por ordenar"))
    steps = _steps(ctx, plan.tighten([(base, None), *reversed(removed)]), base)
    if p.apply:
        def write(d: Document) -> None:
            missing = [x for x in ids if x not in d.parts]
            if ctx.app.project is not project or missing:
                raise A3DError("project_changed", "El proyecto cambió mientras se calculaba.", hint="Vuelve a proponer los pasos.")
            old = d.steps
            keep = [s for s in d.steps if not set(s.parts) & set(ids)] if p.parts else []
            d.steps = keep + steps
            relay(d, old)
        ctx.commit(write)
    by_id = [{"id": s.id, "title": s.title, "parts": s.parts, "action": s.action,
              "from_mm": [round(v, 1) for v in s.path[0].position] if s.path else None, **({"warnings": s.warnings} if s.warnings else {})} for s in steps]
    out = {"applied": p.apply, "count": len(steps), "steps": by_id[:80], "stuck": [{"id": x, "name": doc.parts[x].name} for x in stuck],
           "note": "Propuesta geométrica: revisa el orden y compruébala con steps.verify."}
    return out


def relay(doc: Document, old: list[Step]) -> None:
    """Los cables que tenían paso lo conservan: se tienden en cuanto están puestas todas las piezas que tocan."""
    here = {c for s in doc.steps for c in s.cables}
    for s in old:
        for cid in [c for c in s.cables if c in doc.cables and c not in here]:
            own = {p.anchor.part for p in doc.cables[cid].points}
            at = max((i for i, x in enumerate(doc.steps) if own & set(x.parts)), default=len(doc.steps) - 1)
            if s.parts:
                doc.steps[at].cables = [*doc.steps[at].cables, cid]
            else:  # Tenía un paso para él solo, quizá con su texto: se mantiene.
                doc.steps.insert(at + 1, s.model_copy(update={"cables": [cid]}))
                s = s.model_copy(update={"id": new_id("s")})


def _steps(ctx: Context, order: list[tuple[str, Exit | None]], base: str) -> list[Step]:
    doc = ctx.doc
    groups: list[tuple[list[str], Exit | None]] = []
    for pid, out in order:
        last = groups[-1] if groups else None
        if (last and out and last[1] and not out.group and not last[1].group and _alike(doc, last[0][0], pid)
                and last[1].direction @ out.direction > 0.999):
            last[0].append(pid)
            last[1].distance = max(last[1].distance, out.distance)
        else:
            groups.append(([pid], out))
    steps, placed = [], []
    for pids, out in groups:
        part = doc.parts[pids[0]]
        g = doc.geometries[part.geometry]
        size = np.array(g.bbox_max) - np.array(g.bbox_min)
        name = stem([doc.parts[p].name for p in pids])
        small = float(size.max()) < 45
        if out and out.group:
            pids = [*pids, *out.group]
        common = {"id": new_id("s"), "parts": pids}
        if out is None:
            text = "" if pids[0] == base or not placed else "No se encontró una entrada recta sin choques: ajusta su recorrido."
            steps.append(Step(**common, title=f"Coloca «{name}»", description=text, gesture="pinch" if small else "grip",
                              path=[] if placed else [Pose(position=(0, 0, 80)), Pose()], warnings=[text] if text else []))
        else:
            travel = max(out.distance + 12.0, 0.8 * float(np.abs(out.direction @ pose_matrix(part.home)[:3, :3]) @ size), 40.0)
            path = [Pose(position=tuple(round(float(v), 3) + 0.0 for v in out.direction * travel)), Pose()]
            if out.group:
                steps.append(Step(**common, title=f"Coloca el conjunto de «{name}», ya montado", path=path, gesture="grip", description=_on_the_table(doc, pids, out.forced)))
            elif is_insert(part.name):
                path = [Pose(position=tuple(round(float(v), 3) + 0.0 for v in out.direction * max(out.distance + 12.0, 40.0))), Pose()]
                steps.append(Step(**common, title=f"Pon «{name}» con el soldador" if len(pids) == 1 else f"Pon {len(pids)} × «{name}» con el soldador",
                                  description="Apóyalo recto en la boca del agujero y empuja despacio con la punta caliente hasta que quede al ras. Déjalo enfriar antes de atornillar.",
                                  action="press", tool="Soldador con punta para insertos", path=path, gesture="pinch", duration=5.6))
            elif is_fastener(part.name) and out.shut_by:  # De lado no se puede enroscar nada
                shut = " y ".join(f"«{doc.parts[x].name}»" for x in out.shut_by)
                text = f"Entra de lado, sin enroscarse: su eje queda tapado por {shut}. Quizá convenga ponerla antes de cerrar ese hueco."
                steps.append(Step(**common, title=f"Coloca «{name}»" if len(pids) == 1 else f"Coloca {len(pids)} × «{name}»",
                                  description=text, path=path, gesture="pinch", warnings=[text]))
            elif is_fastener(part.name):
                r = pose_matrix(part.home)[:3, :3]
                along = float(np.abs(out.direction @ r) @ size)
                across = float(np.median(np.abs(r @ size))) / 1.6
                steps.append(Step(**common, title=f"Atornilla «{name}»" if len(pids) == 1 else f"Atornilla {len(pids)} × «{name}»",
                                  description="Apriétalos de forma alterna." if len(pids) > 1 else "", action="screw", path=path,
                                  turns=float(min(10, max(3, round(along / max(0.16 * across, 0.5) / 2)))),
                                  axis=tuple(float(v) for v in out.direction), gesture="twist", duration=2.4))
            else:
                insert = out.own_axis and _goes_in(doc, pids[0], out.direction, placed)
                steps.append(Step(**common, title=f"{'Mete' if insert else 'Coloca'} «{name}»", action="insert" if insert else "place",
                                  path=path, gesture="pinch" if small else "grip"))
        placed += pids
    return steps


def _on_the_table(doc: Document, pids: list[str], forced: tuple[str, ...]) -> str:
    """En qué orden se arma el grupo antes de llevarlo a su sitio, y qué hay que forzar."""
    seen: dict[str, int] = {}
    for pid in pids:
        name = stem([doc.parts[pid].name])
        seen[name] = seen.get(name, 0) + 1
    says = lambda name: f"{seen[name]} × «{name}»" if seen[name] > 1 else f"«{name}»"  # noqa: E731
    text = f"Ármalo antes en la mesa, en este orden: {', '.join(map(says, seen))}. Después entra entero."
    if forced:
        text += f" {' y '.join(f'«{doc.parts[x].name}»' for x in forced)}: entra estirando la pieza blanda."
    return text


def _alike(doc: Document, a: str, b: str) -> bool:
    """¿Se ponen seguidas en un mismo paso? Tornillos iguales, o insertos aunque sean de otra medida: el soldador ya está caliente."""
    one, two = doc.parts[a], doc.parts[b]
    return is_insert(one.name) and is_insert(two.name) or is_fastener(two.name) and one.geometry == two.geometry


def _seat(doc: Document, pid: str, host: str) -> float | None:
    """Lo que se separa el agujero de `host` del diámetro del inserto, mm; None si no hay agujero en su eje."""
    best = None
    part, m = doc.parts[host], pose_matrix(doc.parts[host].home)
    own = pose_matrix(doc.parts[pid].home)
    faces = [f for f in doc.geometries[doc.parts[pid].geometry].faces if f.kind == "cylinder" and f.axis and f.axis_origin and f.radius]
    if not faces:
        return None
    big = max(faces, key=lambda f: f.radius)
    axis, spot, middle = own[:3, :3] @ np.array(big.axis), own[:3, :3] @ np.array(big.axis_origin) + own[:3, 3], own[:3, :3] @ np.array(big.center) + own[:3, 3]
    for f in doc.geometries[part.geometry].faces:
        if f.kind != "cylinder" or not (f.axis and f.axis_origin and f.radius and f.normal) or (np.array(f.center) - np.array(f.axis_origin)) @ np.array(f.normal) > 0:
            continue
        a, o, c = m[:3, :3] @ np.array(f.axis), m[:3, :3] @ np.array(f.axis_origin) + m[:3, 3], m[:3, :3] @ np.array(f.center) + m[:3, 3]
        if abs(a @ axis) > 0.9999 and np.linalg.norm(np.cross(spot - o, a)) < 0.2 and abs((c - middle) @ a) < 25 and abs(f.radius - big.radius) < 0.6:
            best = min(best if best is not None else math.inf, abs(f.radius - big.radius))
    return best


def _goes_in(doc: Document, pid: str, direction: np.ndarray, placed: list[str]) -> bool:
    """¿Hay un eje que entra en un agujero? Dos agujeros alineados (para un tornillo) no cuentan."""

    def lines(x: str) -> list[tuple[np.ndarray, float, bool]]:
        part, out = doc.parts[x], []
        m = pose_matrix(part.home)
        for f in doc.geometries[part.geometry].faces:
            if f.kind == "cylinder" and f.axis and f.axis_origin and f.radius and f.normal and abs(m[:3, :3] @ np.array(f.axis) @ direction) > 0.9999:
                outward = float((np.array(f.center) - np.array(f.axis_origin)) @ np.array(f.normal)) > 0
                out.append((m[:3, :3] @ np.array(f.axis_origin) + m[:3, 3], f.radius, outward))
        return out

    mine = lines(pid)
    there = [x for o in placed for x in lines(o)] if mine else []
    return any(shaft != other and abs(r - r2) < 0.1 * r + 0.3 and np.linalg.norm(np.cross(a - b, direction)) < 0.1
               for a, r, shaft in mine for b, r2, other in there)
