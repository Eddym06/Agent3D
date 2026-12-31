"""Buscar la mejor impresión: lamina de verdad varias combinaciones y se queda con las tres que más valen la pena.

Tiempo y material los da el laminador. La resistencia es un índice para comparar opciones entre sí, no una carga que se pueda prometer:
cuánto material sólido lleva la pieza y cuánto trabajan sus capas en la dirección en que se tira de ella.
"""

from __future__ import annotations

import math
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np

from ...core.bus import Context
from ...core.errors import A3DError
from ...core.jobs import Cancelled
from ...core.materials import family
from . import cabin, slicing, together
from .check import WARP, Solid, best_orientations, pose_metrics, rotation, small_roofs, sure
from .slicing import Recipe, Setup

Goal = Literal["balanced", "fast", "light", "strong", "fine"]
BOND = 0.55  # Resistencia entre capas respecto a la de un filamento continuo. Supuesto prudente: cambia con material, temperatura e impresora.
SPARSE = 0.5  # El relleno trabaja la mitad que las paredes: solo una parte de sus líneas va en la dirección de la carga.
SLENDER = 1.6  # A partir de aquí una pieza es alargada y se supone que trabaja a flexión: tracción a lo largo.
TOGETHER = 3
# Peso de tiempo, material, resistencia y altura de capa en cada objetivo.
WEIGHTS: dict[Goal, tuple[float, float, float, float]] = {
    "balanced": (1.0, 0.7, 1.0, 0.15), "fast": (1.0, 0.1, 0.2, 0.0), "light": (0.15, 1.0, 0.2, 0.0), "strong": (0.12, 0.08, 1.0, 0.0), "fine": (0.25, 0.15, 0.3, 1.0)}
TITLES: dict[str, str] = {"other": "Punto medio", "balanced": "Equilibrada", "fast": "Más rápida", "light": "Menos material", "strong": "Más resistente", "fine": "Mejor acabado"}


# --- Resistencia --------------------------------------------------------------------------------


@dataclass
class Work:
    """Cómo trabaja una pieza: hacia dónde se tira de ella y de dónde sale ese dato."""

    basis: Literal["told", "study", "shape", "unknown"]
    axis: np.ndarray | None = None  # unidad, en coordenadas de la pieza
    stress: np.ndarray | None = None  # (n, 3, 3) MPa, los puntos más cargados de un estudio

    def layers(self, up: np.ndarray) -> float:
        """0..1: qué parte de la resistencia queda si las capas se apilan en la dirección `up` (coordenadas de la pieza)."""
        if self.stress is not None:
            main = float(np.linalg.eigvalsh(self.stress)[:, 2].max())
            across = float(np.einsum("a,nab,b->n", up, self.stress, up).max())
            return min(1.0, main / max(across / BOND, main, 1e-9))
        if self.axis is None:
            return 1.0
        return min(1.0, BOND / max(float(self.axis @ up) ** 2, 1e-9))


def long_axis(s: Solid) -> np.ndarray | None:
    """Dirección más larga de una pieza alargada, o None si no la tiene."""
    center = s.tri.mean(axis=1)
    middle = np.average(center, axis=0, weights=s.area)
    d = center - middle
    _, axes = np.linalg.eigh(np.einsum("n,ni,nj->ij", s.area, d, d))
    points = s.tri.reshape(-1, 3) - middle
    sizes = np.ptp(points @ axes, axis=0)
    order = np.argsort(-sizes)
    return axes[:, order[0]] if sizes[order[0]] > SLENDER * sizes[order[1]] else None


def _studied(ctx: Context, part: str) -> np.ndarray | None:
    from ..fea.run import worst_stress

    return worst_stress(ctx.app, ctx.doc, part)


def works(ctx: Context, parts: list[str], solids: dict[str, Solid], told: dict[str, tuple[float, float, float]]) -> dict[str, Work]:
    out = {}
    for pid in parts:
        part = ctx.part(pid)
        if pid in told:
            v = rotation(list(part.pose.quat)).T @ np.array(told[pid], float)
            if np.linalg.norm(v) < 1e-9:
                raise A3DError("direction_zero", "Esa dirección no apunta a ningún sitio.", hint="Usa por ejemplo [0, 0, 1].")
            out[pid] = Work("told", v / np.linalg.norm(v))
        elif (stress := _studied(ctx, pid)) is not None:
            out[pid] = Work("study", stress=stress)
        else:
            axis = long_axis(solids[part.geometry])
            out[pid] = Work("shape", axis) if axis is not None else Work("unknown")
    return out


# --- Posturas -----------------------------------------------------------------------------------


def postures(ctx: Context, parts: list[str], solids: dict[str, Solid], load: dict[str, Work], now: dict[str, list[float]], keep: bool) -> dict[str, dict[str, list[float]]]:
    """Maneras de apoyar el conjunto: como está, con menos soportes, más tumbado y con las capas a favor del esfuerzo."""
    if keep:
        return {"now": now}
    known: dict[str, list[dict[str, Any]]] = {}
    out: dict[str, dict[str, list[float]]] = {"clean": {}, "strong": {}, "low": {}}
    for pid in parts:
        gid = ctx.part(pid).geometry
        options = known.setdefault(gid, best_orientations(solids[gid], 45, 0.2, 99))
        steady = [o for o in options if o["contact"] >= 25] or options
        bond = [load[pid].layers(rotation(o["quat"]).T @ np.array([0.0, 0.0, 1.0])) for o in steady]
        out["clean"][pid] = steady[0]["quat"]
        out["low"][pid] = min(steady, key=lambda o: (round(o["height"], 1), o["score"]))["quat"]
        out["strong"][pid] = steady[min(range(len(steady)), key=lambda i: (-round(bond[i], 2), steady[i]["score"]))]["quat"]
    chosen = ctx.doc.ext.get("print", {}).get("quat", {})
    if any(pid in chosen for pid in parts):
        out["now"] = now
    for pid in {p for g in together.groups(ctx.doc, parts) for p in g["parts"]}:  # Un mecanismo montado se queda como se preparó
        for quats in out.values():
            quats[pid] = now[pid]
    unique: dict[str, dict[str, list[float]]] = {}
    for name, quats in out.items():
        if all(any(not np.allclose(rotation(quats[p])[2], rotation(q[p])[2], atol=1e-3) for p in parts) for q in unique.values()):
            unique[name] = quats
    return unique


# --- Pruebas ------------------------------------------------------------------------------------


@dataclass
class Trial:
    posture: str
    quats: dict[str, list[float]]
    recipe: Recipe
    result: dict[str, Any] | None = None
    error: str | None = None
    strength: float = 0.0  # 0..1
    solid: float = 0.0
    layers: float = 1.0
    weak: str | None = None  # la pieza que marca la resistencia
    keep: bool = field(default=False)

    @property
    def time(self) -> float:
        return float(self.result["time_s"]) if self.result else math.inf

    @property
    def grams(self) -> float:
        return float(self.result["filament_g"]) if self.result else math.inf


def _number(setup: Setup, key: str, default: float) -> float:
    raw = setup.recipe.changes().get(key) or setup.process.get(key) or setup.machine.get(key) or setup.filament.get(key)
    try:
        return float(str(raw[0] if isinstance(raw, list) else raw).rstrip("%"))
    except (TypeError, ValueError, IndexError):
        return default


def grade(ctx: Context, trial: Trial, setup: Setup, load: dict[str, Work], volume: float) -> None:
    """Pone a la prueba su índice de resistencia."""
    assert trial.result
    plates = trial.result["plates"]
    useful = 0.0
    for p in plates:
        share, grams = p["share"], p["filament_g"] or 0
        useful += grams * (1 - share.get("support", 0) - share.get("skirt", 0) - (1 - SPARSE) * share.get("infill", 0))
    trial.solid = min(1.0, useful / max(_number(setup, "filament_density", 1.24) * volume / 1000, 1e-9))
    bonds = {pid: load[pid].layers(rotation(q).T @ np.array([0.0, 0.0, 1.0])) for pid, q in trial.quats.items()}
    trial.weak = min(bonds, key=lambda p: bonds[p])
    trial.layers = bonds[trial.weak]
    trial.strength = trial.solid * trial.layers


def score(trial: Trial, best: tuple[float, float, float, float], goal: Goal) -> float:
    """Cuánto peor es que el mejor en cada cosa. Cero sería ser el mejor en todo."""
    t, g, s, h = WEIGHTS[goal]
    time, grams, strength, layer = best
    return (t * math.log(trial.time / time) + g * math.log(trial.grams / grams) + s * math.log(strength / max(trial.strength, 1e-3))
            + h * math.log((trial.recipe.layer_height or layer) / layer))


def limits(trial: Trial, max_hours: float | None, max_grams: float | None) -> list[str]:
    out = []
    if max_hours and trial.time > max_hours * 3600:
        out.append("time")
    if max_grams and trial.grams > max_grams:
        out.append("material")
    return out


def over(trial: Trial, max_hours: float | None, max_grams: float | None) -> float:
    """Cuánto se pasa de los topes: 0 si los cumple, 0,5 si se pasa la mitad."""
    return max(0.0, trial.time / (max_hours * 3600) - 1 if max_hours else 0, trial.grams / max_grams - 1 if max_grams else 0)


def _extreme(kind: Goal, t: Trial) -> float:
    """Lo que se mira en cada caso, siempre «menos es mejor»."""
    return {"fast": t.time, "light": t.grams, "strong": -t.strength}.get(kind, 0.0)


def pick(trials: list[Trial], goal: Goal, max_hours: float | None, max_grams: float | None) -> tuple[list[tuple[Goal | Literal["other"], Trial]], bool]:
    """Tres opciones distintas. La primera es la mejor para lo pedido; las otras le ganan de verdad en algo. Devuelve también si alguna cumple los topes."""
    good = [t for t in trials if t.result]
    pool = [t for t in good if not over(t, max_hours, max_grams)]
    inside = bool(pool)
    if not inside:  # Ninguna cabe: valen las que menos se pasan.
        least = min(over(t, max_hours, max_grams) for t in good)
        pool = [t for t in good if over(t, max_hours, max_grams) <= least + 0.05]
    best = (min(t.time for t in pool), min(t.grams for t in pool), max(t.strength for t in pool), min(t.recipe.layer_height or 0.2 for t in pool))
    lead = min(pool, key=lambda t: score(t, best, goal))
    picked: list[tuple[Goal | Literal["other"], Trial]] = [(goal, lead)]
    for kind in ("strong", "fast", "light"):
        top = min(_extreme(kind, t) for t in pool)
        near = [t for t in pool if _extreme(kind, t) <= top + 0.03 * abs(top)]
        winner = min(near, key=lambda t: score(t, best, "balanced"))
        if len(picked) < 3 and _extreme(kind, winner) < _extreme(kind, lead) - 0.05 * abs(_extreme(kind, lead)) and all(not alike(winner, o) for _, o in picked):
            picked.append((kind, winner))
    for t in sorted(pool, key=lambda t: score(t, best, goal)):
        if len(picked) < 3 and all(not alike(t, o) for _, o in picked):
            picked.append(("other", t))
    return picked, inside


def alike(a: Trial, b: Trial) -> bool:
    """Dos opciones que a la persona le darían igual."""
    return a is b or all(abs(x / max(y, 1e-9) - 1) < 0.03 for x, y in ((a.time, b.time), (a.grams, b.grams), (a.strength, b.strength)))


def run(ctx: Context, setup: Setup, parts: list[str], now: dict[str, list[float]], *, goal: Goal, told: dict[str, tuple[float, float, float]],
        keep: bool, supports: bool | None, tries: int, max_hours: float | None, max_grams: float | None) -> dict[str, Any]:
    job, home = ctx.job, ctx.app.home
    job.progress(0.01, "Mirando las piezas")
    solids: dict[str, Solid] = {}
    for pid in parts:
        gid = ctx.part(pid).geometry
        if gid not in solids:
            solids[gid] = Solid(ctx.geometry.mesh(gid, "draft"))
            if solids[gid].volume <= 0:
                raise A3DError("not_solid", f"«{ctx.part(pid).name}» no es un sólido cerrado.", hint="Repárala en el CAD y vuelve a importarla.")
            ctx.geometry.mesh(gid, "fine")  # En memoria antes de repartir el trabajo.
    load = works(ctx, parts, solids, told)
    volume = sum(solids[ctx.part(p).geometry].volume for p in parts)
    base = setup.recipe
    layer, walls, infill = _number(setup, "layer_height", 0.2), int(_number(setup, "wall_loops", 2)), int(_number(setup, "sparse_infill_density", 15))
    nozzle = _number(setup, "nozzle_diameter", 0.4)
    top = min(_number(setup, "max_layer_height", 0) or 0.7 * nozzle, 0.7 * nozzle)

    built = together.groups(ctx.doc, parts)
    tied = {p for g in built for p in g["parts"]}

    def hangs(quats: dict[str, list[float]]) -> bool:
        for p, q in quats.items():
            if p in tied:  # Un soporte dentro lo trabaría
                continue
            s, r = solids[ctx.part(p).geometry], rotation(q)
            seen = pose_metrics(s, r, 45, layer)
            if seen["overhang"] > 4 and seen["overhang"] - small_roofs(s, r, seen["hanging"]) > 4:
                return True
        return False

    def recipe(quats: dict[str, list[float]], **change: Any) -> Recipe:
        held = supports if supports is not None else hangs(quats)
        return base.model_copy(update={"supports": held, "layer_height": layer, "walls": walls, "infill": infill, **change})

    done, lock, started = [0], threading.Lock(), max(tries, 1)

    def one(trial: Trial) -> Trial:
        job.check()
        try:
            alone = Setup(setup.exe, trial.recipe, setup.machine, setup.process, setup.filament, setup.heat, setup.remembered)
            trial.result = slicing.run(ctx, alone, parts, trial.quats, lambda _f, _m: job.check())
            if not trial.result["time_s"] or not trial.result["filament_g"]:
                slicing.discard(home, trial.result)
                trial.result, trial.error = None, "El laminador no dio tiempo o material."
            else:
                grade(ctx, trial, alone, load, volume)
        except A3DError as exc:
            trial.error = exc.message
        with lock:
            done[0] += 1
            job.progress(0.03 + 0.9 * min(done[0] / started, 1), f"Probando combinaciones: {done[0]} de {started}")
        return trial

    trials: list[Trial] = []

    def batch(new: list[Trial]) -> None:
        seen = {(t.posture, t.recipe.model_dump_json()) for t in trials}
        fresh = [t for t in new if (t.posture, t.recipe.model_dump_json()) not in seen][: tries - len(trials)]
        trials.extend(fresh)
        with ThreadPoolExecutor(TOGETHER, thread_name_prefix="a3d-explore") as pool:
            list(pool.map(one, fresh))

    try:
        # Primero, las posturas con los ajustes de siempre; después, variantes sobre las que mejor salieron.
        ways = postures(ctx, parts, solids, load, now, keep)
        batch([Trial(name, q, recipe(q)) for name, q in ways.items()])
        if not any(t.result for t in trials):
            raise A3DError("explore_failed", "Ninguna combinación se pudo laminar.", hint=trials[0].error or "Revisa la impresora y el tamaño de las piezas.")
        first = pick(trials, goal, max_hours, max_grams)[0][0][1]
        firm = pick(trials, "strong", None, None)[0][0][1]
        bases = [first] if firm is first else [first, firm]
        coarse = round(max(top, layer), 2)
        ideas: list[dict[str, Any]] = [{"walls": walls + 2}, {"layer_height": coarse}, {"walls": walls + 2, "layer_height": coarse, "infill": max(infill, 25)},
                                       {"layer_height": coarse, "infill": min(infill, 10)}, {"infill": min(infill, 10)}, {"walls": walls + 3, "infill": max(infill, 40)}]
        if goal == "fine":
            ideas.insert(0, {"layer_height": round(max(0.6 * layer, _number(setup, "min_layer_height", 0.08)), 2)})
        style = "normal" if str(setup.process.get("support_type", "")).startswith("tree") else "tree"
        new = []
        for change in ideas:
            new += [Trial(b.posture, b.quats, recipe(b.quats, **change)) for b in bases]
        for b in bases:
            if b.result and b.result["has_supports"]:
                new.insert(1, Trial(b.posture, b.quats, recipe(b.quats, support_style=style)))
        batch(new)
        # Con lo que quede, afinar alrededor de la mejor: importa sobre todo cuando hay un tope y casi ninguna cabe.
        near = pick(trials, goal, max_hours, max_grams)[0][0][1]
        w, i = near.recipe.walls or walls, near.recipe.infill or infill
        batch([Trial(near.posture, near.quats, near.recipe.model_copy(update=c)) for c in ({"walls": w + 1}, {"infill": min(i + 10, 100)}, {"walls": w + 1, "infill": min(i + 5, 100)}, {"infill": max(i - 5, 5)})])
        chosen, inside = pick(trials, goal, max_hours, max_grams)
        for _, t in chosen:
            t.keep = True
        job.progress(0.95, "Comparando")
        return report(ctx, setup, parts, solids, load, trials, chosen, goal, inside, max_hours, max_grams)
    except (Cancelled, A3DError):
        for t in trials:
            t.keep = False
        raise
    finally:
        for t in trials:
            if t.result and not t.keep:
                slicing.discard(home, t.result)


# --- Contarlo -----------------------------------------------------------------------------------


def _n(v: float, digits: int = 0) -> str:
    return f"{v:.{digits}f}".replace(".", ",")


def _versus(t: Trial, ref: Trial) -> str:
    """Frase corta que compara con la recomendada, solo con lo que se nota."""
    bits = []
    for value, other, more, less in ((t.time, ref.time, "tarda un {} % más", "tarda un {} % menos"), (t.grams, ref.grams, "gasta un {} % más", "gasta un {} % menos"),
                                     (t.strength, ref.strength, "resiste un {} % más", "resiste un {} % menos")):
        change = 100 * (value / max(other, 1e-9) - 1)
        if abs(change) >= 3:
            bits.append((more if change > 0 else less).format(_n(abs(change))))
    return ("Frente a la recomendada, " + ", ".join(bits) + ".") if bits else "Casi igual que la recomendada."


BASIS = {"told": "según la dirección que indicaste", "study": "según su estudio de resistencia", "shape": "suponiendo que se dobla a lo largo",
         "unknown": "sin una dirección de esfuerzo clara: solo cuenta cuánto material lleva"}


def report(ctx: Context, setup: Setup, parts: list[str], solids: dict[str, Solid], load: dict[str, Work], trials: list[Trial], chosen: list[tuple[Any, Trial]],
           goal: Goal, inside: bool, max_hours: float | None, max_grams: float | None) -> dict[str, Any]:
    top = max(t.strength for t in trials if t.result)
    tied = {p for g in together.groups(ctx.doc, parts) for p in g["parts"]}
    lead = chosen[0][1]
    good = [t for t in trials if t.result]
    options, ideas = [], []
    for i, (kind, t) in enumerate(chosen):
        assert t.result and t.weak
        support = sum((p["filament_g"] or 0) * p["share"].get("support", 0) for p in t.result["plates"])
        warnings: dict[tuple[str, str], dict[str, Any]] = {}
        hanging: list[tuple[float, dict[str, Any]]] = []
        material = cabin.plastic_of(setup.filament, str(setup.recipe.filament)) or "pla"
        for pid, quat in t.quats.items():
            part = ctx.part(pid)
            seen = sure(solids[part.geometry], lambda g=part.geometry: Solid(ctx.geometry.mesh(g, "fine")), quat, material=material, nozzle=_number(setup, "nozzle_diameter", 0.4), layer=t.recipe.layer_height or 0.2,
                         limit=45, bed=tuple(setup.bed))  # type: ignore[arg-type]
            for w in seen["warnings"]:
                about = {"part": pid, "name": part.name, "faces": w["faces"]}
                if pid in tied and w["code"] in together.ALONE:
                    continue
                if w["code"] == "overhang" and t.recipe.supports:
                    hanging.append((seen["overhang_mm2"], {**about, "text": "Un chaflán de 45° bajo el voladizo ahorraría sus soportes."}))
                    continue
                if (key := (part.geometry, w["code"])) in warnings:
                    warnings[key]["count"] += 1  # Piezas iguales: un solo aviso.
                    continue
                warnings[key] = {**about, "code": w["code"], "level": w["level"], "message": w["message"], "count": 1}
                if i == 0 and w["code"] == "thin_wall":
                    ideas.append({**about, "text": w["fix"]})
        for text in t.result.get("cooling", {}).get("warnings", []):
            warnings[("", text)] = {"part": parts[0], "name": str(setup.recipe.filament), "faces": [], "code": "cooling", "level": "medium", "message": text, "count": 1}
        if i == 0 and support > 0.03 * t.grams:  # Con menos soporte que eso, tocar el diseño no compensa.
            unique = {ctx.part(h["part"]).geometry: h for _, h in sorted(hanging, key=lambda x: x[0])}
            ideas += list(reversed(unique.values()))[:3]
        if kind in ("fast", "light", "strong"):
            ideal = min(_extreme(kind, x) for x in good)
            real = _extreme(kind, t) <= ideal + 0.03 * abs(ideal)
            why = f"{TITLES[kind]} de las {len(good)} probadas." if real else {"fast": "Da prioridad al tiempo.", "light": "Da prioridad a gastar menos.", "strong": "Da prioridad a la resistencia."}[kind]
        else:
            why = {"balanced": "La que mejor combina tiempo, material y resistencia.", "fine": "Da prioridad al acabado: capas más finas.", "other": "Un término medio."}[kind]
        if i == 0 and not inside:
            why += " No cumple el tope, pero es de las que menos se pasan."
        if i == 0 and t.layers < 0.99:
            why += f" Las capas de «{ctx.part(t.weak).name}» quedan en contra del esfuerzo."
        options.append({
            "id": t.result["id"], "kind": kind, "title": TITLES[kind], "recommended": i == 0, "why": why if i == 0 else f"{why} {_versus(t, lead)}",
            "time_s": t.time, "filament_g": round(t.grams, 1), "support_g": round(support, 1),
            "strength": round(100 * t.strength / top), "strength_solid": round(t.solid, 2), "strength_layers": round(t.layers, 2), "weakest": t.weak,
            "over": limits(t, max_hours, max_grams), "layer_height": t.recipe.layer_height, "walls": t.recipe.walls, "infill": t.recipe.infill, "supports": t.result["has_supports"],
            "posture": t.posture, "recipe": t.recipe.model_dump(exclude_none=True), "quats": t.quats,
            "warnings": sorted(warnings.values(), key=lambda w: w["level"] != "high")[:12], "slice": t.result,
        })
    basis = load[lead.weak or parts[0]].basis if lead.layers < 0.99 else next((b for b in ("study", "told", "shape", "unknown") if any(w.basis == b for w in load.values())), "unknown")
    return {
        "goal": goal, "options": options, "within_limits": inside, "max_hours": max_hours, "max_grams": max_grams,
        "tested": [{"posture": t.posture, "layer_height": t.recipe.layer_height, "walls": t.recipe.walls, "infill": t.recipe.infill, "supports": t.recipe.supports, "support_style": t.recipe.support_style,
                    "time_s": t.time if t.result else None, "filament_g": round(t.grams, 1) if t.result else None, "strength": round(100 * t.strength / top) if t.result else None, "error": t.error} for t in trials],
        "other_material": [ctx.part(p).name for p in parts if ctx.part(p).material and family(ctx.part(p).material) not in WARP],
        "strength_basis": basis, "load": {p: w.basis for p, w in load.items()}, "shape_ideas": ideas[:6],
        "printer": setup.recipe.printer, "printer_remembered": setup.remembered, "filament": setup.recipe.filament, "plate": setup.recipe.plate,
        "note": f"Tiempo y material: estimación de OrcaSlicer. Resistencia: índice de 0 a 100 para comparar estas opciones entre sí, {BASIS[basis]}; "
                f"supone que entre capas aguanta un {_n(100 * BOND)} %. No dice cuánta carga soporta.",
    }
