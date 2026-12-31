"""Reparar un diseño que no cumple: Agent3D busca el cambio más pequeño, sin preguntar a la IA en cada intento.

Prueba en otro proceso, con una copia del proyecto, así que nadie ve los intentos ni espera por ellos. Solo mueve medidas con margen (`in a..b`), que es
donde quien diseñó dijo que se podían mover. Para gastar poco:
- mira primero lo que cuesta menos y deja de mirar en cuanto algo falla;
- lo que ya cumplía y es lento (choques en todo el recorrido, resistencia) se mira al final, y solo entra en la búsqueda si el arreglo lo estropea;
- la resistencia se busca con borradores, corregidos con lo que se apartó el último cálculo bueno;
- una medida que no cambia nada de lo que falla se descarta con una prueba.
Lo que se devuelve siempre pasó la comprobación completa.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

STEPS = 100  # En cuántos escalones se parte el margen de una medida
MOST = 4  # Medidas que se cambian a la vez


@dataclass(frozen=True)
class Seen:
    ok: bool | None
    gap: float = 0.0  # Cuánto falta, sin unidades: solo sirve para comparar
    text: str = ""
    factor: float = 0.0  # En la resistencia


Point = dict[str, Any]
Measure = Callable[[Point, list[str]], dict[str, Seen]]  # Mira esas cosas, en orden, y para en la primera que falla. Sin nada: el diseño no se puede hacer


class Spent(Exception):  # noqa: N818 - no es un error: se acabó el tiempo
    """Se acabó el tiempo."""


@dataclass
class Dial:
    """Una medida que se puede mover, con sus valores posibles a cada lado, del más cercano al más lejano."""

    name: str
    now: Any
    sides: list[list[Any]]
    span: float = 1.0
    choice: bool = False

    def share(self, value: Any) -> float:
        return (0.0 if value == self.now else 0.5) if self.choice else abs(value - self.now) / self.span


def dial(x: dict[str, Any]) -> Dial | None:
    """Los escalones de una medida: redondos, un centésimo del margen más o menos, y los dos topes."""
    if x.get("formula"):
        return None
    if "options" in x:
        return Dial(x["name"], x["value"], [[o] for o in x["options"] if o != x["value"]], choice=True)
    if "min" not in x or isinstance(x["value"], str):
        return None
    now, low, high = float(x["value"]), float(x["min"]), float(x["max"])
    if high - low < 1e-9:
        return None
    rough = (high - low) / STEPS
    ten = 10.0 ** math.floor(math.log10(rough))
    step = max(k * ten for k in (1, 2, 5) if k * ten <= rough * (1 + 1e-9))
    if whole := not x.get("unit") and all(v.is_integer() for v in (now, low, high)):
        step = max(1.0, round(step))
    tidy = lambda v: int(round(v)) if whole else round(v, 9)  # noqa: E731
    up = [tidy(k * step) for k in range(math.floor(now / step + 1e-6) + 1, math.ceil(high / step - 1e-6))]
    down = [tidy(k * step) for k in range(math.ceil(now / step - 1e-6) - 1, math.floor(low / step + 1e-6), -1)]
    sides = [[*(v for v in up if now < v < high), tidy(high)] if high > now + 1e-9 else [], [*(v for v in down if low < v < now), tidy(low)] if low < now - 1e-9 else []]
    return Dial(x["name"], tidy(now), [s for s in sides if s], high - low)


@dataclass
class Hunt:
    """La búsqueda. No sabe nada de piezas: solo pide medidas a `measure`."""

    dials: dict[str, Dial]
    targets: list[str]  # Lo que falla
    watch: list[str]  # Lo barato que ya cumplía
    measure: Measure
    memo: dict[tuple[Any, ...], dict[str, Seen]] = field(default_factory=dict)
    moves: dict[str, list[str]] = field(default_factory=dict)  # De cada medida, qué hizo con lo que falla

    def see(self, point: Point, wanted: list[str]) -> dict[str, Seen]:
        key = tuple(sorted(point.items()))
        known = self.memo.setdefault(key, {})
        missing = [w for w in wanted if w not in known]
        if missing and not (known.get("") or any(known[w].ok is False for w in wanted if w in known)):
            got = self.measure(point, missing)
            known.update(got or {"": Seen(False)})  # Con «» se apunta que ese diseño no sale
        return known

    def good(self, point: Point) -> bool:
        want = [*self.targets, *self.watch]
        seen = self.see(point, want)
        return "" not in seen and all(w in seen and seen[w].ok is True for w in want)

    def gap(self, point: Point) -> float:
        """Lo que falta en total. Infinito si el diseño no sale o estropea algo que ya cumplía."""
        total = 0.0
        for t in self.targets:  # Una a una: aquí interesa todo lo que falta, no solo lo primero
            seen = self.see_all(point, t)
            if seen is None:
                return math.inf
            total += 0.0 if seen.ok is True else 1.0 + seen.gap if seen.ok is False else 3.0
        for w in self.watch:
            seen = self.see_all(point, w)
            if seen is None or seen.ok is not True:
                return math.inf
        return total

    def telling(self, base: Point) -> bool:
        """¿Que nada cambie prueba que la medida no influye? Con cifras, sí. Con un número de choques, no: puede haber los mismos y estar más cerca de librarlos."""
        seen = [self.see_all(base, t) for t in self.targets]
        return all(s is not None and (s.ok is True or s.gap % 1 > 1e-9) for s in seen)

    def see_all(self, point: Point, one: str) -> Seen | None:
        known = self.memo.setdefault(tuple(sorted(point.items())), {})
        if "" in known:
            return None
        if one not in known:
            known.update(self.measure(point, [one]) or {"": Seen(False)})
        return known.get(one)

    def nearest(self, base: Point, name: str, side: list[Any], top: int) -> Any:
        """El valor más cercano que vale, sabiendo que `side[top]` vale: se parte por la mitad."""
        low, high = -1, top
        while high - low > 1:
            middle = (low + high) // 2
            if self.good({**base, name: side[middle]}):
                high = middle
            else:
                low = middle
        return side[high]

    def cost(self, point: Point) -> float:
        return sum(self.dials[k].share(v) for k, v in point.items()) + 0.02 * len(point)

    def run(self) -> list[Point]:
        """Los arreglos encontrados, del cambio más pequeño al más grande. Primero una sola medida; si ninguna basta, varias."""
        base: Point = {}
        for _ in range(MOST):
            found, partial, start = [], None, self.gap(base)
            for name, d in self.dials.items():
                if name in base:
                    continue
                idle = 0
                for side in d.sides:
                    if idle:
                        break  # Hacia el otro lado tampoco cambió nada
                    reach = len(side) - 1
                    if found and not d.choice:  # Solo interesa si basta con menos que lo mejor que hay
                        best = min(self.cost(p) for p in found)
                        if (reach := sum(self.cost({**base, name: v}) < best for v in side) - 1) < 0:
                            continue
                    for top in dict.fromkeys((reach, reach // 2, reach // 5)):
                        point = {**base, name: side[top]}
                        if self.good(point):
                            found.append({**base, name: self.nearest(base, name, side, top)})
                            break
                        left = self.gap(point)
                        if not base:
                            self.note(name, side[top], left, start)
                        if left < start - 1e-6 and (partial is None or left < partial[0] - 1e-6):
                            partial = left, point
                        if abs(left - start) < 1e-9 and self.telling(base):
                            idle += 1
                            break  # No le afecta
                        if math.isfinite(left) and left > start:
                            break  # Por aquí empeora
            if found:
                return sorted((self.shrink(p) for p in found), key=self.cost)
            if partial is None:
                return []
            base = partial[1]
        return []

    def shrink(self, point: Point) -> Point:
        """Con varias medidas, las primeras se llevaron más lejos de lo necesario: se devuelven hasta donde aguante."""
        if len(point) < 2:
            return point
        for name in list(point):
            rest = {k: v for k, v in point.items() if k != name}
            if self.good(rest):
                point = rest
                continue
            side = next((s for s in self.dials[name].sides if point[name] in s), None)
            if side and not self.dials[name].choice:
                point = {**rest, name: self.nearest(rest, name, side, side.index(point[name]))}
        return point

    def note(self, name: str, value: Any, left: float, start: float) -> None:
        said = "no sale o estropea otra cosa" if math.isinf(left) else "falla igual" if abs(left - start) < 1e-9 else "ayuda, pero no basta" if left < start else "lo empeora"
        self.moves.setdefault(name, []).append(f"{value:g}: {said}" if isinstance(value, (int, float)) else f"{value}: {said}")


# --- Las medidas, en la copia ---------------------------------------------------------------------------


class Lab:
    """El proyecto de pruebas: cambia medidas y contesta qué cumple. `ask(comando, params)` habla con la copia."""

    def __init__(self, ask: Callable[..., Any], part: str, until: float, tick: Callable[[str], None]) -> None:
        self.ask, self.part, self.until, self.tick = ask, part, until, tick
        self.at: tuple[Point, bool] | None = None
        self.cheap: dict[str, Seen] = {}
        self.first: Point = {}
        self.told: dict[str, Any] = {}
        self.rules: dict[str, dict[str, Any]] = {}  # Requisitos lentos y de resistencia
        self.names: dict[str, str] = {}
        self.bias: dict[str, float] = {}  # De cada estudio, cuánto se pasa el borrador
        self.moving = False  # Recorrer clear y reach en la búsqueda
        self.tried = 0
        self.source: str | None = None  # Otro texto, si no es el del proyecto

    def use(self, source: str) -> None:
        if source != self.source:
            self.source, self.at = source, None

    def place(self, point: Point, travels: bool) -> str | None:
        """Pone esas medidas. Devuelve por qué no sale el diseño, si no sale."""
        from ...core.errors import A3DError

        if self.at and self.at[0] == point and (self.at[1] or not travels):
            return None
        if time.monotonic() > self.until:
            raise Spent
        self.tried += 1
        self.tick(f"Intento {self.tried}: " + (", ".join(f"{k} = {v:g}" if isinstance(v, (int, float)) else f"{k} = {v}" for k, v in point.items()) or "como está"))
        try:
            self.told = self.ask("forge.edit", part=self.part, params={**self.first, **point} or None, travels=travels, **({"source": self.source} if self.source else {"refresh": not self.first}))
        except A3DError as exc:
            self.at = None
            if exc.code == "bench_failed":
                raise
            return exc.message
        if self.told.get("incomplete"):  # Con esas medidas alguna pieza no sale: no sirve, aunque las demás sí
            self.at = None
            return str((self.told.get("failed") or self.told["overlaps"])[0]["error"])
        self.at, self.cheap = (dict(point), travels), {}
        for c in self.told.get("checks") or []:
            key = f"{c.get('piece', '')}|{c['rule']}"
            self.names[key] = c.get("why") or c["rule"]
            gap = float(c["off_percent"]) / 100 if "off_percent" in c else float(c.get("clashes") or 0)
            self.cheap[key] = Seen(bool(c["ok"]), gap, str(c["value"]))
        for r in self.ask("checks.list")["checks"]:
            self.names[r["id"]] = r["name"]
            if r["rule"]["kind"] in ("mass", "size"):
                self.cheap[r["id"]] = self.read(r)
            else:
                self.rules[r["id"]] = r
        return None

    @staticmethod
    def read(r: dict[str, Any]) -> Seen:
        if r["status"] == "unknown":
            return Seen(None, 0.0, r["text"])
        ok, value, limit = r["status"] == "pass", r.get("value"), r.get("limit")
        if ok or value is None or limit is None:
            return Seen(ok, float(len(r.get("clashes") or [])), r["text"])
        if isinstance(value, list):
            gap = sum(max(a - b, 0.0) / max(b, 1e-6) for a, b in zip(sorted(value), sorted(limit), strict=True))
        else:
            gap = abs(limit - value) / max(abs(limit), 1e-6)
        return Seen(ok, gap + abs(r.get("margin") or 0.0), r["text"])

    def strength(self, r: dict[str, Any], quality: str) -> Seen:
        rule = r["rule"]
        done = [x for x in self.ask("fea.list_results") if x["study"] == rule["study"] and x.get("kind", "stress") == "stress" and not x["stale"] and x["quality"] == quality]
        if done:
            factor, move = done[0]["factor"], done[0]["max_displacement"]
        else:
            self.tick(f"Intento {self.tried}: calculando «{r['name']}»")
            out = self.ask("fea.solve", study=rule["study"], quality=quality)
            factor, move = out.get("factor"), (out.get("max_displacement") or {}).get("value")
        if factor is None:
            return Seen(None, 0.0, "El material no tiene un límite con el que comparar.")
        if quality == "draft":
            factor /= self.bias.get(rule["study"], 1.0)
        most = rule.get("max_move_mm")
        short = max(rule["min_factor"] / max(factor, 1e-9) - 1, 0.0) + (max(move / most - 1, 0.0) if most is not None and move is not None else 0.0)
        said = f"Factor {factor:.3g}, se mueve {move or 0:.3g} mm".replace(".", ",")
        return Seen(short <= 1e-9, short, said + (" (borrador)" if quality == "draft" else ""), factor)

    def clashes(self) -> set[tuple[str, str]]:
        """Qué piezas se meten unas en otras."""
        return {tuple(sorted((c["a"], c["b"]))) for c in self.ask("parts.check_collisions")["pairs"] if c["kind"] == "overlap"}  # type: ignore[misc]

    def order(self, keys: list[str]) -> list[str]:
        """De lo más barato a lo más caro."""
        price = {"clearance": 1, "wall": 2, "no_clash": 3, "assembles": 4, "strength": 5}
        return sorted(keys, key=lambda k: price.get(self.rules[k]["rule"]["kind"], 0) if k in self.rules else 0)

    def look(self, point: Point, keys: list[str], full: bool = False, stop: bool = True) -> dict[str, Seen]:
        """Lo que cumple con esas medidas. `full` es la comprobación de verdad: recorridos y resistencia con malla normal."""
        if self.place(point, full or self.moving) is not None:
            return {}
        out: dict[str, Seen] = {}
        for k in self.order(keys):
            if k not in self.rules:
                out[k] = self.cheap.get(k) or Seen(None, 0.0, "Sin comprobar")
            elif self.rules[k]["rule"]["kind"] == "strength":
                out[k] = self.strength(self.rules[k], "normal" if full else "draft")
            else:
                out[k] = self.read(next(r for r in self.ask("checks.run", checks=[k])["checks"] if r["id"] == k))
            if stop and out[k].ok is not True:
                break
        return out


def repair(lab: Lab, params: list[dict[str, Any]], only: list[str]) -> dict[str, Any]:
    """Mira cómo está, busca y confirma. No aplica nada."""
    lab.first = {x["name"]: x["value"] for x in params if ("min" in x or "options" in x) and not x.get("formula")}
    dials = {d.name: d for x in params if (not only or x["name"] in only) and (d := dial(x)) and d.sides}
    began = time.monotonic()
    if why := lab.place({}, True):
        return {"status": "broken", "why": why}
    every = [*lab.cheap, *lab.rules]
    before = lab.look({}, every, full=True, stop=False)
    size = float(lab.told["volume_mm3"])
    targets = [k for k in every if before[k].ok is False]
    blind = [lab.names[k] for k in every if before[k].ok is None]
    out: dict[str, Any] = {"unknown": blind} if blind else {}
    if not every or not targets:
        return {"status": "nothing" if every else "no_rules", **out}
    out["failing"] = [{"name": lab.names[k], "text": before[k].text} for k in targets]
    if not dials:
        return {"status": "no_ranges", **out}
    travel = {k for k in lab.cheap if k.split("|")[-1].startswith(("clear ", "reach "))}
    lab.moving = bool(travel & set(targets))
    kept = [k for k in every if before[k].ok is True]
    watch = [k for k in kept if k in lab.cheap and (lab.moving or k not in travel)]
    hunt = Hunt(dials, lab.order(targets), watch, lab.look)
    answer: Point | None = None
    others: list[Point] = []
    tried: list[Point] = []
    try:
        for k in targets:  # Con el borrador de ahora se sabe cuánto se aparta del cálculo bueno
            if k in lab.rules and lab.rules[k]["rule"]["kind"] == "strength":
                _calibrate(lab, k, {}, before[k])
        for _ in range(4):
            found = hunt.run()
            if not found:
                break
            point = found[0]
            tried.append(point)
            sure = lab.look(point, [*targets, *kept], full=True)
            wrong = [k for k in [*targets, *kept] if k not in sure or sure[k].ok is not True]
            if not wrong:
                answer, others = point, [p for p in found[1:] if set(p) != set(point)][:3]
                out["after"] = {k: sure[k].text for k in targets}
                out["volume_change_percent"] = round(100 * (float(lab.told["volume_mm3"]) / size - 1), 1)
                break
            bad = next(k for k in [*lab.order([*targets, *kept])] if k not in sure or sure[k].ok is not True)
            # Lo que falló al final entra en la búsqueda, y lo ya mirado de eso se olvida
            if bad in lab.rules and lab.rules[bad]["rule"]["kind"] == "strength" and bad in sure:
                _calibrate(lab, bad, point, sure[bad])
            elif bad in travel:
                lab.moving = True
            if bad not in hunt.targets and bad not in hunt.watch:
                hunt.watch = lab.order([*hunt.watch, bad])
            hunt.memo = {k: {n: s for n, s in v.items() if n == "" or (n != bad and not lab.moving)} for k, v in hunt.memo.items()}
    except Spent:
        out["out_of_time"] = True
    out |= {"tried": lab.tried, "seconds": round(time.monotonic() - began, 1), "status": "fixed" if answer else "not_found"}
    if answer:
        out["params"], out["alternatives"] = answer, others
        out["after"] = [{"name": lab.names[k], "before": before[k].text, "after": v} for k, v in out["after"].items()]
        out.pop("failing")
    else:
        out["moves"] = hunt.moves
        if tried:
            out["almost"] = tried[-1]
    return out


def _calibrate(lab: Lab, key: str, point: Point, sure: Seen) -> None:
    """Compara el borrador con el cálculo bueno en el mismo punto, para que la búsqueda no apunte ni corto ni largo."""
    study = lab.rules[key]["rule"]["study"]
    lab.bias.pop(study, None)
    draft = lab.look(point, [key]).get(key)
    if draft and draft.factor > 0 and sure.factor > 0:
        lab.bias[study] = draft.factor / sure.factor * 1.01  # Un pelo de más, para no quedarse en el borde
