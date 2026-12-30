"""Ajustes entre piezas impresas: qué holgura dejar, probetas para medirla con la propia impresora y comparación con las piezas reales."""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any, Literal

from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from ...core.materials import PRINTED, family
from ...core.models import Document, Group, Model, Part, Pose
from ...core.project import new_id
from ..assembly.bounds import world_bounds
from ..verify.gaps import Gap, Shapes, between, cylinder_gaps
from . import coupon, printing, stack

Kind = Literal["press", "snap", "turn", "slide"]
NAMES = {"press": "presión", "snap": "clic", "turn": "giro", "slide": "deslizamiento"}
PRUSA = "https://help.prusa3d.com/article/modeling-with-3d-printing-in-mind_164141"
UFL = "https://makerspace.uflib.ufl.edu/services/3dprocess/recommended-software-for-3d-printing/designing-for-3d-printing-tolerances-on-the-mk4-and-xl/"
HUBS = "https://hubs.com/knowledge-base/how-design-snap-fit-joints-3d-printing"

# Puntos de partida, mm por lado. Consultados el 23-12-2026. Las fuentes no aclaran si dan el hueco por lado o en total: se dice.
SUGGESTED: dict[str, dict[str, Any]] = {
    "press": {"clearance": 0.05, "url": None,
              "source": "Punto de partida de Agent3D, sin fuente publicada: los agujeros impresos suelen salir más estrechos que en el diseño, así que un hueco mínimo ya aprieta."},
    "slide": {"clearance": 0.2, "url": UFL, "source": "Taller de la Universidad de Florida, para Prusa MK4 y XL: 0,20 a 0,25 mm en ajustes deslizantes. No aclara si es por lado; se toma por lado."},
    "turn": {"clearance": 0.3, "url": PRUSA, "source": "Prusa: «al menos 0,3 mm» en piezas móviles. No aclara si es por lado; se toma por lado."},
    "snap": {"clearance": 0.25, "url": HUBS, "source": "Hubs: 0,5 mm para uniones de clic en FDM. No aclara si es por lado; se toma como total, 0,25 por lado."},
}
STEP, LOWEST = 0.05, {"press": -0.05, "snap": 0.05, "turn": 0.05, "slide": 0.05}


class Measure(Model):
    """Lo que funcionó de verdad en una impresora."""

    id: str
    kind: Kind
    printer: str
    material: str
    layer_height: float
    clearance: float
    size: float | None = None
    note: str = ""
    created: float


# --- Biblioteca de medidas: es de la impresora, no del proyecto ---------------------------------


def _file(home: Path) -> Path:
    return home / "ajustes.json"


def _library(ctx: Context) -> list[Measure]:
    """Medidas de este equipo y las que viajan en el proyecto; a igualdad de condiciones manda la más reciente."""
    raw: list[Any] = []
    try:
        raw = json.loads(_file(ctx.app.home).read_text("utf-8"))["measures"]
    except (OSError, ValueError, KeyError, TypeError):
        pass  # Sin archivo todavía, o ilegible: se sigue con lo del proyecto.
    found = {}
    for item in [*(raw if isinstance(raw, list) else []), *ctx.app.project.document.ext.get("fits", {}).get("measures", [])]:
        try:
            m = Measure.model_validate(item)
            found[m.id] = m
        except ValueError:
            continue
    return sorted(found.values(), key=lambda m: -m.created)


def _save(home: Path, measures: list[Measure]) -> None:
    fd, tmp = tempfile.mkstemp(suffix=".tmp", dir=home)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({"version": 1, "measures": [m.model_dump() for m in measures]}, f, ensure_ascii=False, indent=1)
    os.replace(tmp, _file(home))


def _same(a: str, b: str) -> bool:
    return a.strip().casefold() == b.strip().casefold()


class Conditions(Params):
    printer: str = Field("", max_length=120, description="Impresora con su boquilla, como en print.profiles")
    material: str = Field("pla", max_length=60, description="pla, petg, abs, nylon, tpu…")
    layer_height: float = Field(0.2, ge=0.04, le=0.8, description="Altura de capa, mm")


def recommend(ctx: Context, kind: str, c: Conditions) -> dict[str, Any]:
    """Lo medido manda; si no hay medida, la sugerencia con su fuente."""
    mine = [m for m in _library(ctx) if m.kind == kind and _same(m.printer, c.printer) and _same(m.material, c.material)]
    exact = next((m for m in mine if abs(m.layer_height - c.layer_height) < 0.011), None)
    best = exact or min(mine, key=lambda m: abs(m.layer_height - c.layer_height), default=None)
    out: dict[str, Any] = {"kind": kind, "printer": c.printer, "material": c.material, "layer_height": c.layer_height}
    if best:
        when = time.strftime("%d-%m-%Y", time.localtime(best.created))
        return {**out, "clearance": best.clearance, "basis": "measured" if exact else "measured_other_layer", "url": None, "measure": best.id,
                "source": f"Medido con tu probeta el {when}" + ("." if exact else f", pero a {best.layer_height:g} mm de capa: repite la probeta a {c.layer_height:g} mm.")}
    base = SUGGESTED[kind]
    extra = "" if _same(c.material, "pla") else f" No es un dato específico para {c.material.upper()}."
    return {**out, "clearance": base["clearance"], "basis": "suggested", "source": base["source"] + extra + " Imprime una probeta: cada impresora es distinta.", "url": base["url"], "measure": None}


class RecommendParams(Conditions):
    kind: Kind | None = Field(None, description="press = a presión, no se suelta; snap = clic; turn = gira; slide = desliza. Vacío = los cuatro")


@command("fits.recommend", "Holgura recomendada", examples=[{"kind": "turn", "printer": "Bambu Lab A1 0.4 nozzle", "material": "petg", "layer_height": 0.2}])
def recommend_(ctx: Context, p: RecommendParams) -> dict[str, Any]:
    """Qué holgura dejar entre dos piezas impresas, en mm POR LADO (en un agujero, el diámetro crece el doble).
    `basis` dice de dónde sale: measured = medida con una probeta en esa impresora, material y altura de capa; measured_other_layer = medida a otra
    altura de capa; suggested = valor general publicado, con su fuente. Di siempre cuál es: una sugerencia no está comprobada en su impresora."""
    kinds = [p.kind] if p.kind else list(NAMES)
    return {"fits": [recommend(ctx, k, p) for k in kinds]}


# --- Probeta ------------------------------------------------------------------------------------


class CouponParams(Conditions):
    kind: Kind = Field(description="press, snap, turn o slide")
    size: float = Field(8, ge=5, le=25, description="Medida del eje, la barra o la lengüeta, mm: mejor la de tus piezas")
    count: int = Field(7, ge=3, le=8, description="Cuántos huecos")
    step: float = Field(STEP, ge=0.02, le=0.2, description="Diferencia de holgura entre un hueco y el siguiente, mm por lado")
    start: float | None = Field(None, ge=-0.3, le=1, description="Holgura del primer hueco, mm por lado. Vacío = centrada en la recomendada")


@command("fits.create_coupon", "Crear probeta de ajuste", kind="edit", examples=[{"kind": "turn", "size": 8, "printer": "Bambu Lab A1 0.4 nozzle", "material": "petg"}])
def create_coupon(ctx: Context, p: CouponParams) -> dict[str, Any]:
    """Añade dos piezas para imprimir: una placa con huecos de holgura creciente y lo que se prueba en ellos.
    El hueco 1 lleva un punto y está junto a la esquina cortada; el 2 lleva dos puntos, y así sucesivamente. Lamínalas con print.slice pasando `parts`,
    con los mismos ajustes que usarás en las piezas reales. Pregunta al usuario qué hueco funcionó y anótalo con fits.record.
    Los huecos van en vertical: si en tus piezas el agujero se imprime tumbado, el resultado no vale tal cual."""
    advice = recommend(ctx, p.kind, p)
    values = [round(p.start + i * p.step, 3) for i in range(p.count)] if p.start is not None else coupon.steps(advice["clearance"], p.count, p.step, LOWEST[p.kind])
    if p.size + 2 * values[0] <= 1:
        raise A3DError("params_invalid", "Con esa holgura el primer hueco desaparece.")
    cid, gid = new_id("cp"), new_id("gr")
    names = {"press": "Eje", "turn": "Eje", "slide": "Barra", "snap": "Lengüeta"}
    shown = [x for x in ctx.doc.parts.values() if x.visible]
    x0 = world_bounds(ctx.geometry, shown)[1][0] + 25 if shown else 0.0
    ctx.doc.groups[gid] = Group(id=gid, name=f"Probeta de {NAMES[p.kind]} {len(_coupons(ctx.doc)) + 1}")
    material = p.material if p.material in ctx.doc.materials else None
    ids = []
    for name, shape in ((f"Placa de {NAMES[p.kind]}", coupon.plate(p.kind, p.size, values)), (names[p.kind], coupon.tester(p.kind, p.size))):
        geo = ctx.geometry.add(shape, name)
        ctx.doc.geometries[geo.id] = geo
        pose = Pose(position=(x0 - geo.bbox_min[0], -(geo.bbox_min[1] + geo.bbox_max[1]) / 2, -geo.bbox_min[2]))
        x0 += geo.bbox_max[0] - geo.bbox_min[0] + 10
        pid = new_id("p")
        ctx.doc.parts[pid] = Part(id=pid, name=name, geometry=geo.id, parent=gid, pose=pose, home=pose.model_copy(), material=material, supply="print")
        ids.append(pid)
    data = {"id": cid, "kind": p.kind, "size": p.size, "values": values, "parts": ids, "group": gid, "printer": p.printer, "material": p.material,
            "layer_height": p.layer_height, "worked": None}
    _put(ctx.doc, coupons=[*_coupons(ctx.doc), data])
    return {**data, "recommended": advice, "holes": [{"hole": i + 1, "clearance": v} for i, v in enumerate(values)], "how_to_test": HOW[p.kind]}


HOW = {
    "press": "Mete el eje a mano o con un golpe suave. Elige el primer hueco en el que entra entero y no se sale al tirar.",
    "turn": "Mete el eje y gíralo. Elige el más pequeño en el que gira suave con dos dedos, sin bailar.",
    "slide": "Mete la barra y suéltala. Elige el más pequeño en el que baja por su peso o con un dedo, sin bailar.",
    "snap": "Empuja la lengüeta hasta oír el clic y tira de ella. Elige el más pequeño en el que entra sin forzar y se queda sujeta.",
}


def _coupons(doc: Document) -> list[dict[str, Any]]:
    return list(doc.ext.get("fits", {}).get("coupons", []))


def _put(doc: Document, **changes: Any) -> None:
    doc.ext["fits"] = {**doc.ext.get("fits", {}), **changes}


class RemoveParams(Params):
    coupon: str


def _coupon(doc: Document, cid: str) -> dict[str, Any]:
    found = next((c for c in _coupons(doc) if c["id"] == cid), None)
    if found is None:
        raise A3DError("coupon_not_found", "Esa probeta no existe.", status=404, hint="Mira fits.list.", details={"known": [c["id"] for c in _coupons(doc)]})
    return found


@command("fits.remove_coupon", "Quitar probeta", kind="edit")
def remove_coupon(ctx: Context, p: RemoveParams) -> dict[str, Any]:
    """Quita del proyecto las piezas de una probeta. Lo que se anotó con ella se conserva. Se puede deshacer."""
    c = _coupon(ctx.doc, p.coupon)
    mine = [x for x in c["parts"] if x in ctx.doc.parts]
    if mine:
        ctx.run("parts.delete", parts=mine)
    if c["group"] in ctx.doc.groups and not any(x.parent == c["group"] for x in [*ctx.doc.parts.values(), *ctx.doc.groups.values()]):
        del ctx.doc.groups[c["group"]]
    _put(ctx.doc, coupons=[x for x in _coupons(ctx.doc) if x["id"] != p.coupon])
    return {"removed": len(mine)}


class RecordParams(Params):
    coupon: str | None = Field(None, description="Probeta impresa; con ella basta `hole`")
    hole: int | None = Field(None, ge=1, le=8, description="Número del hueco que funcionó: sus puntos")
    kind: Kind | None = Field(None, description="Sin probeta: tipo de ajuste")
    clearance: float | None = Field(None, ge=-0.5, le=2, description="Sin probeta: holgura que funcionó, mm por lado")
    printer: str | None = Field(None, max_length=120, description="Vacío = la de la probeta")
    material: str | None = Field(None, max_length=60, description="Vacío = el de la probeta")
    layer_height: float | None = Field(None, ge=0.04, le=0.8, description="mm. Vacío = la de la probeta")
    note: str = Field("", max_length=300)


@command("fits.record", "Anotar qué ajuste funcionó", kind="control", examples=[{"coupon": "cp_1a2b3c4d", "hole": 4}, {"kind": "press", "clearance": 0.08, "printer": "Ender 3", "material": "pla", "layer_height": 0.2}])
def record(ctx: Context, p: RecordParams) -> dict[str, Any]:
    """Guarda la holgura que funcionó de verdad para una impresora, un material y una altura de capa. Desde entonces manda sobre las sugerencias,
    en este proyecto y en los demás de este equipo. Anota solo lo que el usuario haya probado con la pieza en la mano, nunca una suposición."""
    doc = ctx.app.project.document
    c = _coupon(doc, p.coupon) if p.coupon else {}
    clearance = p.clearance
    if c:
        if p.hole is None:
            raise A3DError("params_invalid", "Falta qué hueco funcionó.", hint="Pasa `hole`: el número de puntos que lleva grabados.")
        if p.hole > len(c["values"]):
            raise A3DError("params_invalid", f"Esa probeta tiene {len(c['values'])} huecos.")
        clearance = c["values"][p.hole - 1]
    kind = p.kind or c.get("kind")
    if kind is None or clearance is None:
        raise A3DError("params_invalid", "Falta la probeta, o el tipo de ajuste y su holgura.")
    printer = p.printer if p.printer is not None else c.get("printer", "")
    material, layer = p.material or c.get("material", "pla"), p.layer_height or c.get("layer_height", 0.2)
    if not printer.strip():
        raise A3DError("printer_missing", "Falta la impresora: la medida solo vale para la que imprimió la probeta.", hint="Pasa `printer` con su nombre.")
    m = Measure(id=new_id("ms"), kind=kind, printer=printer.strip(), material=material.strip().lower(), layer_height=layer, clearance=clearance, size=c.get("size"), note=p.note, created=time.time())
    keep = [x for x in _library(ctx) if not (x.kind == m.kind and _same(x.printer, m.printer) and _same(x.material, m.material) and abs(x.layer_height - m.layer_height) < 0.011)]
    _save(ctx.app.home, [m, *keep])

    def put(d: Document) -> None:
        old = [x for x in d.ext.get("fits", {}).get("measures", []) if x["id"] in {k.id for k in keep}]
        _put(d, measures=[*old, m.model_dump()], coupons=[{**x, "worked": p.hole} if x["id"] == p.coupon else x for x in _coupons(d)])

    ctx.commit(put, "Anotar ajuste")
    edge = c and p.hole in (1, len(c["values"]))
    return {**m.model_dump(), "warning": "Funcionó el primer o el último hueco: el mejor puede quedar fuera de la probeta. Haz otra que empiece ahí." if edge else None}


class ForgetParams(Params):
    measure: str


@command("fits.forget", "Olvidar una medida", kind="control")
def forget(ctx: Context, p: ForgetParams) -> dict[str, Any]:
    """Borra una medida anotada. Se quita de este equipo y del proyecto, y vuelve a mandar la sugerencia."""
    every = _library(ctx)
    if p.measure not in {m.id for m in every}:
        raise A3DError("measure_not_found", "Esa medida no existe.", status=404, details={"known": [m.id for m in every]})
    _save(ctx.app.home, [m for m in every if m.id != p.measure])
    if any(x["id"] == p.measure for x in ctx.doc.ext.get("fits", {}).get("measures", [])):
        ctx.commit(lambda d: _put(d, measures=[x for x in d.ext["fits"]["measures"] if x["id"] != p.measure]), "Olvidar ajuste")
    return {"forgotten": p.measure}


@command("fits.list", "Listar probetas y medidas")
def list_(ctx: Context) -> dict[str, Any]:
    """Probetas del proyecto y medidas anotadas en este equipo."""
    return {"coupons": [{**c, "how_to_test": HOW.get(c["kind"], ""), "lost": any(x not in ctx.doc.parts for x in c["parts"])} for c in _coupons(ctx.doc)],
            "measures": [m.model_dump() for m in _library(ctx)]}


# --- Las piezas reales --------------------------------------------------------------------------

JOINT_FIT: dict[str, str] = {"revolute": "turn", "slider": "slide", "cylindrical": "turn", "pin_slot": "turn"}


class CheckParams(Conditions):
    parts: list[str] = Field([], description="Vacío = todas las juntas que giran o deslizan")
    kind: Kind | None = Field(None, description="Ajuste que se quiere. Vacío = según la junta que las une, o giro")
    warp: bool = Field(False, description="Contar lo que se curva cada pieza al imprimirla")
    air: float | None = Field(None, ge=0, le=120, description="°C de la cabina, para `warp`; vacío = según impresora y plástico")
    in_place: bool = Field(False, description="Se imprimen ya montadas, como una bisagra, en la postura de la primera")


@command("fits.check", "Comparar ajustes con las piezas", job=True, targets=lambda p: p.parts,
         examples=[{"parts": ["p_1a2b3c4d", "p_5e6f7a8b"], "kind": "turn", "printer": "Bambu Lab A1 0.4 nozzle", "material": "petg"}, {}])
def check(ctx: Context, p: CheckParams) -> dict[str, Any]:
    """Holgura de hoy entre dos piezas frente a la recomendada. `fits` trae `today` y `recommended` (mm por lado), `verdict` (tight = más justo, matches,
    loose = más suelto) y `change`: a qué medida llevar el agujero o el eje. No cambia la geometría ni sirve para `not_printed`.
    Con `warp`, `printed` da el hueco más justo en el CAD (`gap_before`) y ya deformadas (`gap_after`, borrador). Con `in_place`, `welded` = huecos que se sueldan."""
    doc = ctx.doc
    if p.parts and len(p.parts) != 2:
        raise A3DError("params_invalid", "Indica exactamente dos piezas, o ninguna para mirar todas las juntas.")
    for pid in p.parts:
        ctx.part(pid)
    joints = {frozenset((j.parent, j.child)): j for j in doc.joints.values() if j.parent}
    if p.parts:
        found = joints.get(frozenset(p.parts))
        pairs = [(p.parts[0], p.parts[1], p.kind or (JOINT_FIT.get(found.type) if found else None) or "turn")]
    else:
        pairs = [(j.parent, j.child, p.kind or JOINT_FIT[j.type]) for j in doc.joints.values() if j.parent and j.type in JOINT_FIT]
    shapes, rows, empty = Shapes(doc, ctx.geometry), [], []
    printed: list[dict[str, Any]] = []
    welded: list[dict[str, Any]] = []
    for n, (a, b, kind) in enumerate(pairs):
        ctx.job.progress(n / len(pairs), f"{doc.parts[a].name} y {doc.parts[b].name}")
        advice = recommend(ctx, kind, p)
        reach = max(1.0, 3 * advice["clearance"])
        gaps = cylinder_gaps(shapes, a, b, reach)
        if not gaps and kind != "turn":
            gaps = [g for g in between(shapes, a, b, reach) if g.kind == "plane" and g.gap > 1e-3][:4]
        if not gaps:
            empty.append({"a": a, "b": b, "a_name": doc.parts[a].name, "b_name": doc.parts[b].name, "reason": f"No se ha encontrado un eje en un agujero ni caras enfrentadas a menos de {reach:g} mm."})
        rows += [_row(doc, g, advice) for g in gaps]
        if p.warp and gaps:
            printed.append(printing.after(ctx, shapes, a, b, gaps, p, turns=kind == "turn"))
        if p.in_place and gaps:
            welded += printing.welded(ctx, shapes, a, b, gaps, p.layer_height)
    return {"fits": rows, "without_fit": empty, **({"printed": printed} if p.warp else {}), **({"welded": welded} if p.in_place else {}), "note": "La holgura es la del diseño. La pieza impresa sale algo distinta: por eso manda la probeta."}


class StackParams(Params):
    parts: list[str] = Field([], description="Vacío = todo el conjunto")
    position: float | None = Field(None, ge=0, le=2, description="± mm con que sale el sitio de un agujero en lo que fabricas; vacío = según cómo se hace")
    size: float | None = Field(None, ge=0, le=2, description="± mm con que sale un diámetro; vacío = igual")
    count: int = Field(300, ge=40, le=2000, description="Conjuntos sorteados")


STACK_NOTE = ("Borrador: solo cuenta ejes en agujeros, con errores que dependen de tu máquina. Mide una pieza tuya y da position y size. "
              "No cuenta apoyos entre caras planas, piezas curvadas ni lo que se dobla al apretar.")


@command("fits.stack", "Sumar tolerancias de todo el mecanismo", kind="control", job=True, targets=lambda p: p.parts, examples=[{}, {"position": 0.2, "size": 0.1}])
def stack_(ctx: Context, p: StackParams) -> dict[str, Any]:
    """¿Entra todo a la vez si cada pieza sale con su error? Mira la cadena completa, no pareja a pareja. `assembles_percent` = conjuntos de cada cien que
    montarían; `margin_mm` y `worst_margin_mm` = hueco que sobra por lado sin errores y en el peor caso (negativo: falta). `extra_clearance_mm` = cuánto
    abrir los ajustes de `critical_fits` para que monten el 95 %, el 99 % o siempre. `drivers` = qué medida manda. `gears` = hueco (`gap`) que necesita
    cada rueda para no trabarse. No cambia nada."""
    for pid in p.parts:
        ctx.part(pid)

    def tick(f: float) -> None:
        ctx.job.check()
        ctx.job.progress(f, "Sumando tolerancias")

    out = stack.study(ctx.doc, ctx.geometry, set(p.parts) or None, {"position": p.position, "size": p.size}, p.count, tick)
    if not out["chains"]:
        raise A3DError("no_fits", "No hay ejes dentro de agujeros con los que sumar tolerancias.", status=422, hint="Los ajustes se buscan entre cilindros con el mismo eje y menos de 1 mm de hueco por lado.")
    return {**out, "assumed": {k: {"position_mm": v[0], "diameter_mm": v[1]} for k, v in stack.MADE.items()}, "draft": True, "note": STACK_NOTE}


def _other(part: Part) -> bool:
    """No sale de una impresora 3D: lo dice su origen o, si nadie lo ha decidido, su material."""
    return part.supply in ("buy", "cut", "make") or (part.supply is None and part.material is not None and family(part.material) not in PRINTED)


def _row(doc: Document, g: Gap, advice: dict[str, Any]) -> dict[str, Any]:
    round_ = g.kind == "cylinder"
    today = (g.hole - g.diameter) / 2 if round_ and g.hole and g.diameter else g.gap  # Centrado: descentrar un eje no cambia el ajuste.
    off = today - advice["clearance"]
    verdict = "matches" if abs(off) <= 0.03 else "tight" if off < 0 else "loose"
    change = None
    if verdict != "matches":
        want = advice["clearance"]
        change = {"hole": round((g.diameter or 0) + 2 * want, 3), "shaft": round((g.hole or 0) - 2 * want, 3)} if round_ else {"move_apart": round(want - today, 3)}
    shaft = g.shaft_in if round_ else None
    return {"a": g.a, "b": g.b, "a_name": doc.parts[g.a].name, "b_name": doc.parts[g.b].name, "kind": advice["kind"], "shape": "round" if round_ else "flat",
            "shaft_in": shaft, "hole_in": (g.b if shaft == g.a else g.a) if round_ else None, "diameter": round(g.diameter, 3) if g.diameter else None, "hole": round(g.hole, 3) if g.hole else None,
            "today": round(today, 4), "recommended": advice["clearance"], "basis": advice["basis"], "source": advice["source"], "url": advice["url"], "verdict": verdict, "change": change,
            "point": [round(float(v), 3) for v in g.point], "faces": [*({"part": g.a, "face": f} for f in g.faces_a), *({"part": g.b, "face": f} for f in g.faces_b)],
            "accuracy": round(g.accuracy, 4), "not_printed": [x for x in (g.a, g.b) if _other(doc.parts[x])]}
