"""Verificación geométrica: interferencias, holguras justas y paredes delgadas en un solo informe."""

from __future__ import annotations

import hashlib
import json
import math
import time
from typing import Any

import numpy as np
from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from ...core.materials import PRINTED, family
from ...core.models import Document, Part
from ..assembly.collisions import CheckParams, check_collisions, deflection
from ..assembly.select import PartsParams
from ..print import slicing
from ..print.check import rotation
from .gaps import Shapes, between
from .walls import thin_walls

KEY = "verify/informe.json"
SEVERAL = 4  # Con más huecos que estos entre las mismas dos piezas (los dientes de una rueda) sale uno solo, el menor
FITS = 0.02  # mm por lado. Un eje con este hueco en una pieza comprada (un rodamiento) entra: es su ajuste de siempre
RESTING = 0.02  # mm. Dos caras planas así de cerca están apoyadas: ningún taller corriente afina tanto
NOTE = ("Comprobación geométrica con las piezas quietas donde están ahora. No mira el movimiento, las tolerancias de fabricación ni la resistencia, "
        "y no certifica que el conjunto funcione.")


class RunParams(PartsParams):
    min_clearance: float = Field(0.2, ge=0, le=10, description="mm por lado. Un hueco mayor que cero y menor que esto se avisa; tocarse es normal y no se avisa, y dos caras planas a 0,02 mm o menos cuentan como apoyadas")
    min_wall: float | None = Field(None, gt=0, le=50, description="mm. Vacío = dos líneas de la boquilla de tu impresora en piezas impresas (0,8 con una de 0,4) y 0,5 en las demás")
    tolerance: float = Field(0.05, ge=0, le=10, description="mm. Meterse menos que esto se toma como contacto, no como interferencia")
    include_hidden: bool = Field(False, description="Incluir las piezas ocultas")


def printed(doc: Document, part: Part) -> bool:
    return part.supply == "print" or (part.supply is None and family(part.material) in PRINTED)


def _mm(v: float) -> str:
    return f"{v:.3g}".replace(".", ",") if v < 1 else f"{v:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def _id(kind: str, *names: Any) -> str:
    """El mismo hallazgo conserva su id entre comprobaciones: así se recuerda si alguien lo dio por bueno."""
    return "v_" + hashlib.sha1(repr((kind, names)).encode()).hexdigest()[:10]


def design_key(doc: Document, ids: list[str]) -> str:
    rows = [(p, doc.parts[p].geometry, [round(v, 4) for v in doc.parts[p].pose.position], [round(v, 6) for v in doc.parts[p].pose.quat]) for p in sorted(ids) if p in doc.parts]
    return hashlib.sha256(repr(rows).encode()).hexdigest()[:16]


@command("verify.run", "Verificar la geometría", kind="control", job=True, targets=lambda p: p.parts,
         examples=[{}, {"min_clearance": 0.3, "min_wall": 1.2}, {"parts": ["p_1a2b3c4d"]}])
def run(ctx: Context, p: RunParams) -> dict[str, Any]:
    """Revisa la geometría antes de fabricar y devuelve un solo informe. Sin `parts` mira todas las piezas visibles.
    Cada elemento de `findings`, del más grave al más leve, trae `kind`:
    Las paredes de lo comprado no se miran, y los dientes que engranan cuentan como un solo hueco.
    interference = dos piezas ocupan el mismo sitio, `value` mm; clearance = hueco de `value` mm por lado, menor que `limit`;
    thin_wall = pared de `value` mm, menor que `limit`. `point` (mm, mundo), `parts` y `faces` dicen dónde mirar; `same`, otros hallazgos iguales; `accuracy` es el error posible en mm
    y 0 significa medido sobre las superficies exactas. Un apriete buscado (un rodamiento a presión) también sale: dalo por bueno con verify.accept.
    Que no haya hallazgos no significa que el diseño sea correcto: di siempre con qué límites se miró. Para choques al moverse usa motion.simulate."""
    doc, job = ctx.doc, ctx.job
    ids = p.resolve(ctx) if p.parts or p.groups else [x.id for x in doc.parts.values() if x.visible or p.include_hidden]
    if not ids:
        raise A3DError("nothing_visible", "No hay piezas que verificar.", hint="Importa un STEP o muestra las piezas.")
    started = time.monotonic()
    nozzle = slicing.nozzle(ctx)[0]
    lines = round(2 * nozzle, 3)
    findings: list[dict[str, Any]] = []
    names = {x: doc.parts[x].name for x in doc.parts}
    # 1. Piezas que se cruzan o casi: la búsqueda y la medida son las de «Buscar choques».
    reach = max(p.min_clearance, p.tolerance)
    pairs = check_collisions(ctx, CheckParams(parts=ids if p.parts or p.groups else [], tolerance=reach, include_hidden=p.include_hidden))["pairs"]
    shapes = Shapes(doc, ctx.geometry)
    meshing = {frozenset((doc.joints[c.first].child, doc.joints[c.second].child)) for c in doc.couplings.values() if c.kind in ("gear", "rack") and c.first in doc.joints and c.second in doc.joints}
    for n, row in enumerate(pairs):
        job.progress(0.35 + 0.3 * n / len(pairs), f"Midiendo huecos: {row['a_name']} y {row['b_name']}")
        a, b = row["a"], row["b"]
        fixed = any(j.type == "fixed" and {j.parent, j.child} == {a, b} for j in doc.joints.values())
        gaps = between(shapes, a, b, p.min_clearance) if p.min_clearance else []
        tight = [g for g in gaps if g.kind == "cylinder" and g.gap < -1e-4]
        if row["kind"] == "touching_surface" or (row["depth"] or 0) > p.tolerance:
            best = min(tight, key=lambda g: g.gap, default=None)
            value = -best.gap if best and best.exact else row["depth"]
            text = f"«{names[a]}» y «{names[b]}» se meten {_mm(value)} mm una en otra." if value else f"«{names[a]}» y «{names[b]}» se cruzan; una no es un sólido cerrado y no se puede medir cuánto."
            if best:
                text = f"El eje de Ø{_mm(best.diameter or 0)} no entra en el agujero de Ø{_mm(best.hole or 0)}: sobran {_mm(-best.gap)} mm por lado."
            findings.append({"id": _id("interference", a, b), "kind": "interference", "level": "medium" if row["joined"] or best else "high", "parts": [a, b],
                             "faces": [*({"part": a, "face": f} for f in (best.faces_a if best else [])), *({"part": b, "face": f} for f in (best.faces_b if best else []))],
                             "point": best.point.tolist() if best else row["point"], "value": value, "limit": p.tolerance, "volume": row["volume"],
                             "accuracy": 0.0 if best and best.exact else row["accuracy"], "joined": row["joined"], "message": text,
                             "fix": "Si es un ajuste a presión buscado, dalo por bueno. Si no, agranda el agujero o adelgaza el eje." if best
                             else "Separa las piezas o recorta una de ellas."})
            continue
        few = []
        for g in gaps if not (doc.parts[a].supply == "buy" == doc.parts[b].supply) else []:  # Un tornillo en su inserto: así los venden
            # Tocarse es lo normal entre piezas apoyadas; solo interesa el hueco pequeño que quizá se cierre al fabricar.
            snug = g.gap <= max(RESTING if g.kind == "plane" else 1e-3, g.accuracy if not g.exact else 0)
            if (snug and not (g.kind == "cylinder" and g.exact and g.offset < 1e-3)) or g.gap > p.min_clearance - 1e-6:
                continue
            where = (f"entre el eje de Ø{_mm(g.diameter or 0)} y su agujero de Ø{_mm(g.hole or 0)}" if g.kind == "cylinder" else "entre dos caras planas" if g.kind == "plane" else "entre dos superficies")
            seat = g.kind == "cylinder" and g.gap >= FITS and "buy" in (doc.parts[a].supply, doc.parts[b].supply)
            few.append({"id": _id("clearance", a, b, g.faces_a[0], g.faces_b[0]), "kind": "clearance", "level": "low" if fixed or seat else "medium", "parts": [a, b],
                             "faces": [*({"part": a, "face": f} for f in g.faces_a), *({"part": b, "face": f} for f in g.faces_b)], "point": g.point.tolist(),
                             "value": max(round(g.gap, 4), 0.0), "limit": p.min_clearance, "accuracy": round(g.accuracy, 4), "joined": row["joined"],
                             "message": f"Quedan {_mm(max(g.gap, 0))} mm por lado {where} de «{names[a]}» y «{names[b]}»." if g.gap > 1e-3
                             else f"No queda hueco {where} de «{names[a]}» y «{names[b]}»: miden lo mismo.",
                             "fix": "Es el ajuste normal de una pieza comprada. Si el eje se imprime, prueba antes uno: puede salir algo más grueso." if seat
                             else "Si tiene que moverse o entrar a mano, deja más hueco. Mira Ajustes para saber cuánto con tu impresora." if g.kind == "cylinder"
                             else "Si no deben tocarse, sepáralas; si van apoyadas, júntalas del todo."})
        if frozenset((a, b)) in meshing and few:
            least = min(few, key=lambda f: f["value"])
            few = [{**least, "id": _id("clearance", a, b, "dientes"), "level": "low", "faces": least["faces"][:4], "fix": "Es el juego normal entre dientes. Cámbialo con `gap` si hace ruido o se atasca.",
                    "message": f"«{names[a]}» y «{names[b]}» engranan con {_mm(least['value'])} mm libres entre dientes."}]
        elif len(few) > SEVERAL:
            least = min(few, key=lambda f: ({"high": 0, "medium": 1, "low": 2}[f["level"]], f["value"]))
            few = [{**least, "id": _id("clearance", a, b, "varios"), "message": f"{least['message']} Es el menor de {len(few)} huecos justos entre las dos."}]
        findings += few
    # 2. Paredes delgadas, pieza a pieza; las repetidas se miden una vez.
    measured: dict[str, tuple[list[Any], float | None]] = {}
    skipped, thinnest = [], {}
    for n, pid in enumerate(ids):
        part = doc.parts[pid]
        if part.supply == "buy":
            continue  # Viene hecha: su pared no la decide quien diseña
        geo = doc.geometries[part.geometry]
        job.progress(0.65 + 0.33 * n / len(ids), f"Midiendo paredes: {part.name}")
        if not geo.closed or geo.volume <= 0:
            skipped.append({"part": pid, "name": part.name, "reason": "No es un sólido cerrado: no se puede medir el espesor."})
            continue
        limit = p.min_wall or (lines if printed(doc, part) else 0.5)
        key = f"{geo.id}/{limit}"
        if key not in measured:
            measured[key] = thin_walls(ctx.geometry.mesh(geo.id), limit)
        walls, least = measured[key]
        if least is not None:
            thinnest[pid] = round(least, 3)
        r, at = rotation(part.pose.quat), np.array(part.pose.position)
        for w in walls[:12]:
            findings.append({"id": _id("thin_wall", geo.id, w.faces[0], pid), "kind": "thin_wall", "level": "high" if w.thickness < limit / 2 else "medium", "parts": [pid],
                             "faces": [{"part": pid, "face": f} for f in w.faces[:20]], "point": (r @ w.point + at).tolist(), "value": round(w.thickness, 3), "limit": limit,
                             "accuracy": round(deflection(geo, "normal"), 4), "joined": False,
                             "message": f"«{part.name}» tiene una pared de {_mm(w.thickness)} mm.",
                             "fix": f"Engrósala a {_mm(limit)} mm o más" + (f", que son dos líneas de una boquilla de {_mm(nozzle)} mm." if printed(doc, part) and not p.min_wall else ".")})
    order = {"high": 0, "medium": 1, "low": 2}
    kinds = {"interference": 0, "clearance": 1, "thin_wall": 2}
    findings.sort(key=lambda f: (order[f["level"]], kinds[f["kind"]], f["value"] if f["kind"] != "interference" else -(f["value"] or math.inf)))
    for f in findings:
        # Cuatro tornillos iguales dan cuatro hallazgos iguales: la interfaz los junta con esto.
        f["like"] = _id("like", f["kind"], f["level"], f["value"], sorted(doc.parts[x].geometry for x in f["parts"]))
        f["point"] = [round(float(v), 4) for v in f["point"]]
    report = {"created": time.time(), "design": design_key(doc, ids), "checked": ids,
              "limits": {"min_clearance": p.min_clearance, "min_wall": p.min_wall, "min_wall_printed": lines, "nozzle": nozzle, "min_wall_other": 0.5, "tolerance": p.tolerance},
              "counts": {k: sum(f["kind"] == k for f in findings) for k in kinds}, "findings": findings, "skipped": skipped, "thinnest": thinnest, "note": NOTE,
              "seconds": round(time.monotonic() - started, 1)}
    project = ctx.app.project
    with ctx.app.bus.lock:
        if doc.id != project.document.id:
            raise A3DError("project_changed", "Se abrió otro proyecto mientras se verificaba.", hint="Vuelve a verificar.")
        project.results[KEY] = json.dumps(report, ensure_ascii=False).encode()
        project.touch()
    ctx.app.publish_project(ctx.actor)
    ctx.emit("verify.finished", {"findings": len(findings)})
    out = _present(ctx.app.project.document, report)
    return _brief(out) if ctx.actor == "agent" else out


def _present(doc: Document, report: dict[str, Any]) -> dict[str, Any]:
    accepted = doc.ext.get("verify", {}).get("accepted", {})
    findings = [{**f, "accepted": f["id"] in accepted, "reason": accepted.get(f["id"], "")} for f in report["findings"]]
    lost = [x for x in report["checked"] if x not in doc.parts]
    return {**report, "findings": findings, "open": sum(not f["accepted"] for f in findings), "stale": bool(lost) or design_key(doc, report["checked"]) != report["design"]}


def _brief(report: dict[str, Any]) -> dict[str, Any]:
    """Para la IA: los hallazgos iguales (cuatro tornillos iguales) en una fila, y sin listas largas de caras."""
    rows: dict[Any, dict[str, Any]] = {}
    for f in report["findings"]:
        key = (f["like"], f["accepted"])
        if key in rows:
            rows[key].setdefault("same", []).append({"id": f["id"], "parts": f["parts"]})
        else:
            rows[key] = {k: v for k, v in f.items() if k not in ("like", "faces")} | {"faces": f["faces"][:4]}
    listed = list(rows.values())
    thin = dict(sorted(report["thinnest"].items(), key=lambda x: x[1])[:20])
    return {**report, "findings": listed[:60], "not_listed": max(0, len(listed) - 60), "thinnest": thin, "checked": len(report["checked"])}


def _report(ctx: Context) -> dict[str, Any] | None:
    raw = ctx.app.project.results.get(KEY)
    if raw is None:
        return None
    try:
        report = json.loads(raw)
        return _present(ctx.doc, report)
    except (ValueError, KeyError, TypeError, AttributeError):
        return None  # Un archivo dañado se trata como si no se hubiera verificado.


@command("verify.get_report", "Leer la verificación")
def get_report(ctx: Context) -> dict[str, Any]:
    """Último informe de verify.run, guardado con el proyecto. `stale` = las piezas cambiaron o se movieron después; `open` = hallazgos sin dar por buenos.
    `report` es null si nunca se ha verificado."""
    report = _report(ctx)
    return {"report": _brief(report) if report and ctx.actor == "agent" else report}


class AcceptParams(Params):
    finding: str = Field(description="Id del hallazgo")
    accepted: bool = Field(True, description="false lo vuelve a poner pendiente")
    reason: str = Field("", max_length=300, description="Por qué es correcto, por ejemplo «rodamiento a presión»")


@command("verify.accept", "Dar por bueno un hallazgo", kind="edit", examples=[{"finding": "v_1a2b3c4d5e", "reason": "Rodamiento a presión"}])
def accept(ctx: Context, p: AcceptParams) -> dict[str, Any]:
    """Marca un hallazgo como intencionado para que deje de contar. Se recuerda en las siguientes verificaciones y se puede deshacer.
    La IA solo debe hacerlo si el usuario ha dicho que es a propósito."""
    report = _report(ctx)
    known = [f["id"] for f in report["findings"]] if report else []
    old = dict(ctx.doc.ext.get("verify", {}).get("accepted", {}))
    if p.finding not in known and p.finding not in old:
        raise A3DError("finding_not_found", "Ese hallazgo no está en el último informe.", status=404, hint="Mira verify.get_report.", details={"known": known[:50]})
    if p.accepted:
        old[p.finding] = p.reason
    else:
        old.pop(p.finding, None)
    ctx.doc.ext["verify"] = {**ctx.doc.ext.get("verify", {}), "accepted": old}
    return {"finding": p.finding, "accepted": p.accepted}
