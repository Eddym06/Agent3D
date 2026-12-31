"""Exportar contornos planos DXF y SVG a 1:1 en mm: caras de pieza o desplegados de chapa de ForgeDown."""

from __future__ import annotations

import io
import math
import re
from typing import Any, Literal
from xml.sax.saxutils import escape

import numpy as np
from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from ..forge import drawing as dr
from ..forge.evaluate import Wrong
from .files import file_info, write_unique

LAYERS = (("corte", "#111111", 1), ("plegado", "#1f6feb", 3), ("grabado", "#a05a00", 5))
DEFAULT_CURVE_TOLERANCE = 0.02  # mm, cota de cuerda para curvas que no son rectas ni arcos


class OutlineParams(Params):
    part: str = Field(description="Pieza")
    face: str | None = Field(None, description="Cara plana por id; vacío = la mayor")
    format: Literal["dxf", "svg"] = Field("dxf", description="En mm")
    name: str | None = Field(None, description="Nombre del archivo")
    curve_tolerance_mm: float = Field(DEFAULT_CURVE_TOLERANCE, gt=0, le=1, description="Para curvas que no son arcos")


@command("export.outline", "Exportar contorno DXF o SVG", kind="control", blocking=True, targets=lambda p: [p.part],
         examples=[{"part": "p_1a2b3c4d"}, {"part": "p_1a2b3c4d", "format": "svg", "face": "f_9c8b7a6d"}])
def export_outline(ctx: Context, p: OutlineParams) -> dict[str, Any]:
    """Exporta una cara o desplegado a DXF o SVG en mm.

    Visto desde fuera de la pieza, sin espejo, en capas `corte`, `plegado` y `grabado`. Rectas y arcos exactos; otra curva se aproxima y
    lo dice. Una chapa de ForgeDown sin `face` da su desplegado con sus pliegues, como borrador."""
    part = ctx.part(p.part)
    from ..forge import designs

    design = designs(ctx.doc).get(p.part)
    sheet = _forge_sheet(ctx, part, design) if design and not p.face else None
    if sheet is not None:
        data, notes = sheet
        contour = [_unfold_prim(s) for s in data.get("contour", [])]
        holes = [[_unfold_prim(s) for s in wire] for wire in data.get("holes", [])]
        folds = [_line_prim(b["line"][0], b["line"][1]) for b in data.get("bends", []) if b.get("line")]
        layers = {"corte": [contour, *holes], "plegado": [[f] for f in folds], "grabado": []}
        counts = _counts([contour, *holes])
        approx = None
        draft, note = True, data.get("note") or "Borrador: depende del material y de la plegadora."
        warnings = list(dict.fromkeys(notes))
        if not any("borrador" in warning.lower() for warning in warnings):
            warnings.append(note)
        if counts["approximated"]:
            approx = {"curves": counts["approximated"], "tolerance_mm": None, "max_deviation_mm": None}
            warnings.append(f"El desplegado trae {counts['approximated']} curva{'s' if counts['approximated'] != 1 else ''} dada por puntos: no es exacta.")
        skipped = []
        if data.get("cut_bends"):
            for step in data["cut_bends"]:
                reason = "Un corte que atraviesa un pliegue no se puede llevar al plano con exactitud: el desplegado enseña ese tramo entero."
                skipped.append({"what": f"Corte sobre el pliegue de {step}", "reason": reason})
                warning = f"El corte que atraviesa el pliegue de {step} no se puede llevar al plano con exactitud."
                if warning not in warnings:
                    warnings.append(warning)
        area = data.get("area_mm2")
        extra = {"unfold": True, "k": data.get("k"), "thickness_mm": data.get("thickness_mm"),
                 "bends": data.get("bends", []), "reliefs": data.get("reliefs", [])}
    else:
        if ctx.geometry.meta(part.geometry).source == "mesh":
            raise A3DError("mesh_has_no_face", f"«{part.name}» es una malla y no tiene caras con un contorno exacto.",
                           status=422, hint="Descárgala en 3MF o STL. Un contorno necesita una pieza exacta: de un STEP, o hecha sin esculpir.")
        face_id, prims, holes, face_meta = _face_outline(ctx, part, p.face, p.curve_tolerance_mm)
        layers = {"corte": [prims, *holes], "plegado": [], "grabado": []}
        counts = _counts([prims, *holes])
        area = round(float(face_meta.area), 3)
        draft, note = counts["approximated"] > 0, None
        warnings = _not_a_plate(ctx, part, face_meta)
        skipped = []
        approx = None
        if counts["approximated"]:
            approx = {"curves": counts["approximated"], "tolerance_mm": p.curve_tolerance_mm,
                      "max_deviation_mm": round(max(counts["max_deviation"], 0.0), 6)}
            draft = True
            if counts["approximated"] == 1:
                warnings.append(f"Se aproximó 1 curva que no es recta ni arco: desviación máxima {approx['max_deviation_mm']:g} mm "
                                f"(cota {p.curve_tolerance_mm:g} mm).")
            else:
                warnings.append(f"Se aproximaron {counts['approximated']} curvas que no son rectas ni arcos: desviación máxima "
                                f"{approx['max_deviation_mm']:g} mm (cota {p.curve_tolerance_mm:g} mm).")
        extra = {"face": face_id, "face_auto": p.face is None, "face_area_mm2": area,
                 "face_normal": [round(float(v), 6) + 0.0 for v in face_meta.normal] if face_meta.normal else None}
    if not any(layers.values()):
        raise A3DError("outline_empty", f"«{part.name}» no da ningún contorno que exportar.", status=422)
    bounds = _bounds([prim for stack in layers.values() for loop in stack for prim in loop])
    if bounds is None or bounds[2] - bounds[0] < 1e-9 or bounds[3] - bounds[1] < 1e-9:
        raise A3DError("outline_empty", f"El contorno de «{part.name}» no tiene área.", status=422)
    x0, y0, x1, y1 = bounds
    size = [round(x1 - x0, 6), round(y1 - y0, 6)]
    if p.format == "dxf":
        data_bytes = _dxf_bytes(layers)
        suffix = ".dxf"
    else:
        data_bytes = _svg_bytes(layers, bounds, part.name)
        suffix = ".svg"
    folder = ctx.app.home / "exportes"
    path = write_unique(folder, p.name or part.name, suffix, data_bytes)
    out: dict[str, Any] = {
        "format": p.format, "unit": "mm", "scale": "1:1", **file_info(path),
        "part": part.id, "name": part.name, "layers": [name for name, _, _ in LAYERS],
        "layer_counts": {name: _count_loops(layers[name]) for name, _, _ in LAYERS},
        "holes": len(holes), "area_mm2": area,
        "bounds": [round(float(v), 6) + 0.0 for v in bounds], "size_mm": size,
        "segments": {k: counts[k] for k in ("lines", "arcs", "circles", "approximated")},
        "draft": draft, "warnings": warnings, "skipped": skipped, **extra,
    }
    if approx is not None:
        out["approximated"] = approx
    if note:
        out["note"] = note
    return out


def _not_a_plate(ctx: Context, part: Any, face_meta: Any) -> list[str]:
    """Cortar este contorno solo da la pieza si es una placa recta con esa cara. Si no, se dice."""
    normal = np.array(face_meta.normal, float)
    ends = [np.array(tuple(v), float) @ normal for v in ctx.geometry.shape(part.geometry).vertices()]
    thickness, volume = float(max(ends) - min(ends)) if ends else 0.0, float(ctx.geometry.meta(part.geometry).volume)
    if volume <= 0 or abs(volume - float(face_meta.area) * thickness) <= 1e-3 * volume:
        return []
    return ["La pieza no es una placa recta con esta cara: el archivo lleva solo el contorno de la cara, sin rebajes, avellanados ni otros cuerpos."]


def _face_outline(ctx: Context, part: Any, wanted: str | None, tolerance: float) -> tuple[str, list[dict[str, Any]], list[list[dict[str, Any]]], Any]:
    meta = ctx.geometry.meta(part.geometry)
    planes = [(i, f) for i, f in enumerate(meta.faces) if f.kind == "plane"]
    if wanted is not None:
        found = next(((i, f) for i, f in enumerate(meta.faces) if f.id == wanted), None)
        if found is None:
            raise A3DError("face_not_found", f"«{part.name}» no tiene la cara {wanted}.", status=404,
                           hint="Mira los ids vigentes con project.get_state con faces=true o measure.entities.", details={"known": [f.id for f in meta.faces[:50]]})
        if found[1].kind != "plane":
            raise A3DError("face_not_planar", f"La cara {wanted} de «{part.name}» es {found[1].kind}, no plana.", status=422,
                           hint="Elige una cara plana; sin `face` se propone la plana más grande.")
        index, face_meta = found
    else:
        if not planes:
            raise A3DError("no_planar_face", f"«{part.name}» no tiene ninguna cara plana.", status=422,
                           hint="Elige otra pieza o importa una en STEP.")
        index, face_meta = sorted(planes, key=lambda pair: (-pair[1].area, pair[1].id))[0]
    faces = ctx.geometry.shape(part.geometry).faces()
    if len(faces) != len(meta.faces) or index >= len(faces):
        raise A3DError("geometry_changed", f"La geometría de «{part.name}» no coincide con sus caras guardadas.", status=409,
                       hint="Vuelve a importar el STEP o actualiza el proyecto.")
    face = faces[index]
    normal = np.array(face_meta.normal if face_meta.normal else tuple(face.normal_at()), float)
    length = float(np.linalg.norm(normal))
    if length < 1e-9:
        raise A3DError("face_normal_missing", f"La cara {face_meta.id} de «{part.name}» no tiene normal.", status=422)
    normal = normal / length
    if abs(normal[0]) < 0.9:
        ref = np.array([1.0, 0.0, 0.0])
    else:
        ref = np.array([0.0, 1.0, 0.0])
    u = ref - normal * float(ref @ normal)
    u = u / float(np.linalg.norm(u))
    v = np.cross(normal, u)

    def xy(point: Any) -> list[float]:
        p = np.array(point, float)
        return [round(float(p @ u), 9) + 0.0, round(float(p @ v), 9) + 0.0]

    def wire_prims(wire: Any) -> list[dict[str, Any]]:
        try:
            edges = dr._loop_edges(list(wire.edges()))
        except Wrong as exc:
            raise A3DError("outline_open", f"El contorno de la cara {face_meta.id} de «{part.name}» no cierra: {exc.message}", status=422,
                           hint=exc.hint or "Revisa la geometría de la pieza en su STEP.") from None
        out = []
        for edge in edges:
            out.append(_edge_prim(edge, xy, tolerance))
        return out

    outer = wire_prims(face.outer_wire())
    holes = [wire_prims(wire) for wire in face.inner_wires()]
    return face_meta.id, outer, holes, face_meta


def _edge_prim(edge: Any, xy: Any, tolerance: float) -> dict[str, Any]:
    kind = edge.geom_type.name
    p0 = np.array(tuple(edge.position_at(0)), float)
    p1 = np.array(tuple(edge.position_at(1)), float)
    if kind == "LINE":
        return {"kind": "line", "from": xy(p0), "to": xy(p1)}
    if kind == "CIRCLE":
        center = np.array(tuple(edge.arc_center), float)
        c2 = xy(center)
        if float(np.linalg.norm(p0 - p1)) < 1e-6:
            return {"kind": "circle", "center": c2, "radius": round(float(edge.radius), 9)}
        mid = np.array(tuple(edge.position_at(0.5)), float)
        return {"kind": "arc", "from": xy(p0), "to": xy(p1), "through": xy(mid), "center": c2,
                "radius": round(float(edge.radius), 9)}
    points, deviation = _sample_edge(edge, xy, tolerance)
    return {"kind": "points", "points": points, "approximated": True, "deviation": deviation}


def _sample_edge(edge: Any, xy: Any, tolerance: float) -> tuple[list[list[float]], float]:
    from nanocct.BRepAdaptor import BRepAdaptor_Curve
    from nanocct.GCPnts import GCPnts_TangentialDeflection

    curve = BRepAdaptor_Curve(edge.wrapped)
    try:
        pts = GCPnts_TangentialDeflection(curve, 0.05, float(tolerance))
        parameters = [float(pts.Parameter(i)) for i in range(1, pts.NbPoints() + 1)]
        points3d = [np.array((pts.Value(i).X(), pts.Value(i).Y(), pts.Value(i).Z()), float) for i in range(1, pts.NbPoints() + 1)]
        if len(points3d) < 2:
            raise ValueError("pocos puntos")
    except Exception:
        n = max(8, min(4000, int(float(edge.length) / max(tolerance, 1e-3)) + 1))
        parameters = [float(edge.length) * i / n for i in range(n + 1)]
        points3d = [np.array(tuple(edge.position_at(i / n)), float) for i in range(n + 1)]
    points = [xy(p) for p in points3d]
    deviation = 0.0
    for i in range(len(points) - 1):
        a, b, ta, tb = points[i], points[i + 1], parameters[i], parameters[i + 1]
        if tb <= ta:
            continue
        try:
            mid = curve.Value((ta + tb) / 2)
            m2 = xy(np.array((mid.X(), mid.Y(), mid.Z()), float))
        except Exception:
            m2 = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]
        deviation = max(deviation, _point_segment(m2, a, b))
    return points, deviation


def _point_segment(p: list[float], a: list[float], b: list[float]) -> float:
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    size = dx * dx + dy * dy
    if size < 1e-18:
        return math.hypot(p[0] - ax, p[1] - ay)
    t = max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / size))
    return math.hypot(p[0] - (ax + t * dx), p[1] - (ay + t * dy))


def _line_prim(a: Any, b: Any) -> dict[str, Any]:
    return {"kind": "line", "from": [float(a[0]), float(a[1])], "to": [float(b[0]), float(b[1])]}


def _unfold_prim(item: dict[str, Any]) -> dict[str, Any]:
    kind = item.get("kind")
    if kind == "line":
        return _line_prim(item["from"], item["to"])
    if kind == "circle":
        return {"kind": "circle", "center": [float(v) for v in item["center"][:2]], "radius": float(item["radius"])}
    if kind == "arc":
        return {"kind": "arc", "from": [float(v) for v in item["from"][:2]], "to": [float(v) for v in item["to"][:2]],
                "through": [float(v) for v in item.get("through", item["from"])[:2]],
                "center": [float(v) for v in item["center"][:2]], "radius": float(item["radius"])}
    if kind == "points":
        return {"kind": "points", "points": [[float(p[0]), float(p[1])] for p in item["points"]], "approximated": True, "deviation": None}
    raise A3DError("outline_primitive", f"El desplegado trae un tramo que no se entiende: {kind}.", status=422)


def _counts(loops: list[list[dict[str, Any]]]) -> dict[str, Any]:
    out = {"lines": 0, "arcs": 0, "circles": 0, "approximated": 0, "max_deviation": 0.0}
    for loop in loops:
        for prim in loop:
            kind = prim["kind"]
            if kind == "line":
                out["lines"] += 1
            elif kind == "arc":
                out["arcs"] += 1
            elif kind == "circle":
                out["circles"] += 1
            elif kind == "points":
                out["approximated"] += 1
                if prim.get("deviation") is not None:
                    out["max_deviation"] = max(out["max_deviation"], float(prim["deviation"]))
    return out


def _count_loops(layers: list[list[dict[str, Any]]]) -> dict[str, int]:
    counts = _counts(layers)
    return {"loops": len(layers), "lines": counts["lines"], "arcs": counts["arcs"], "circles": counts["circles"],
            "approximated": counts["approximated"]}


def _arc_angles(prim: dict[str, Any]) -> tuple[float, float, float]:
    cx, cy = prim["center"]
    a0 = math.atan2(prim["from"][1] - cy, prim["from"][0] - cx)
    am = math.atan2(prim["through"][1] - cy, prim["through"][0] - cx)
    a1 = math.atan2(prim["to"][1] - cy, prim["to"][0] - cx)
    return a0, am, a1


def _arc_ccw(prim: dict[str, Any]) -> bool:
    a0, am, a1 = _arc_angles(prim)
    span = (a1 - a0) % (2 * math.pi)
    mid = (am - a0) % (2 * math.pi)
    return 0 < mid < span


def _arc_sweep(prim: dict[str, Any]) -> float:
    a0, _, a1 = _arc_angles(prim)
    if _arc_ccw(prim):
        return (a1 - a0) % (2 * math.pi)
    return (a0 - a1) % (2 * math.pi)


def _prim_bounds(prim: dict[str, Any]) -> list[tuple[float, float]]:
    kind = prim["kind"]
    if kind == "line":
        return [tuple(prim["from"]), tuple(prim["to"])]
    if kind == "points":
        return [tuple(p) for p in prim["points"]]
    if kind == "circle":
        cx, cy = prim["center"]
        r = prim["radius"]
        return [(cx - r, cy - r), (cx + r, cy + r)]
    cx, cy = prim["center"]
    r = prim["radius"]
    a0, _, _ = _arc_angles(prim)
    sweep = _arc_sweep(prim)
    sign = 1.0 if _arc_ccw(prim) else -1.0
    angles = [a0, a0 + sign * sweep]
    for k in range(4):
        angle = k * math.pi / 2
        delta = (angle - a0) % (2 * math.pi) if sign > 0 else (a0 - angle) % (2 * math.pi)
        if delta <= abs(sweep) + 1e-9:
            angles.append(angle)
    return [(cx + r * math.cos(a), cy + r * math.sin(a)) for a in angles]


def _bounds(prims: list[dict[str, Any]]) -> tuple[float, float, float, float] | None:
    points = [p for prim in prims for p in _prim_bounds(prim)]
    if not points:
        return None
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def _fmt(v: float) -> str:
    text = f"{float(v):.6f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def _dxf_arc(prim: dict[str, Any]) -> tuple[tuple[float, float], float, float, float]:
    a0, am, a1 = _arc_angles(prim)
    span = (a1 - a0) % (2 * math.pi)
    mid = (am - a0) % (2 * math.pi)
    if 0 < mid < span:
        start, end = a0, a1
    else:
        start, end = a1, a0
    return (float(prim["center"][0]), float(prim["center"][1])), float(prim["radius"]), math.degrees(start) % 360.0, math.degrees(end) % 360.0


def _dxf_bytes(layers: dict[str, list[list[dict[str, Any]]]]) -> bytes:
    import ezdxf

    doc = ezdxf.new("R2010", units=ezdxf.units.MM)
    doc.header["$INSUNITS"] = 4
    doc.header["$MEASUREMENT"] = 1
    for name, _, color in LAYERS:
        if name not in doc.layers:
            doc.layers.add(name, color=color)
    msp = doc.modelspace()
    for name, _, _ in LAYERS:
        for loop in layers[name]:
            for prim in loop:
                attribs = {"layer": name}
                kind = prim["kind"]
                if kind == "line":
                    msp.add_line(tuple(prim["from"]), tuple(prim["to"]), dxfattribs=attribs)
                elif kind == "circle":
                    msp.add_circle(tuple(prim["center"]), float(prim["radius"]), dxfattribs=attribs)
                elif kind == "arc":
                    center, radius, start, end = _dxf_arc(prim)
                    msp.add_arc(center, radius, start, end, dxfattribs=attribs)
                elif kind == "points":
                    msp.add_lwpolyline([tuple(p) for p in prim["points"]], dxfattribs=attribs)
    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue().encode("utf-8")


def _svg_loop(loop: list[dict[str, Any]]) -> list[str]:
    if len(loop) == 1 and loop[0]["kind"] == "circle":
        prim = loop[0]
        cx, cy = prim["center"]
        return [f'<circle cx="{_fmt(cx)}" cy="{_fmt(-cy)}" r="{_fmt(prim["radius"])}"/>']
    commands: list[str] = []
    elements: list[str] = []
    current: list[float] | None = None
    approximated = False
    for prim in loop:
        kind = prim["kind"]
        if kind == "line":
            a, b = prim["from"], prim["to"]
            if current is None or math.hypot(a[0] - current[0], a[1] - current[1]) > 1e-4:
                commands.append(f"M {_fmt(a[0])} {_fmt(-a[1])}")
            commands.append(f"L {_fmt(b[0])} {_fmt(-b[1])}")
            current = b
        elif kind == "arc":
            a, b = prim["from"], prim["to"]
            if current is None or math.hypot(a[0] - current[0], a[1] - current[1]) > 1e-4:
                commands.append(f"M {_fmt(a[0])} {_fmt(-a[1])}")
            large = 1 if _arc_sweep(prim) > math.pi + 1e-9 else 0
            sweep = 0 if _arc_ccw(prim) else 1
            r = float(prim["radius"])
            commands.append(f"A {_fmt(r)} {_fmt(r)} 0 {large} {sweep} {_fmt(b[0])} {_fmt(-b[1])}")
            current = b
        elif kind == "points":
            points = prim["points"]
            approximated = True
            if not points:
                continue
            if current is None or math.hypot(points[0][0] - current[0], points[0][1] - current[1]) > 1e-4:
                commands.append(f"M {_fmt(points[0][0])} {_fmt(-points[0][1])}")
            for point in points[1:]:
                commands.append(f"L {_fmt(point[0])} {_fmt(-point[1])}")
            current = points[-1]
        elif kind == "circle":
            cx, cy = prim["center"]
            elements.append(f'<circle cx="{_fmt(cx)}" cy="{_fmt(-cy)}" r="{_fmt(prim["radius"])}"/>')
    if commands:
        commands.append("Z")
        extra = ' data-approximated="true"' if approximated else ""
        elements.insert(0, f'<path d="{" ".join(commands)}"{extra}/>')
    return elements


def _svg_bytes(layers: dict[str, list[list[dict[str, Any]]]], bounds: tuple[float, float, float, float], title: str) -> bytes:
    x0, y0, x1, y1 = bounds
    width, height = x1 - x0, y1 - y0
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           f'<svg xmlns="http://www.w3.org/2000/svg" width="{_fmt(width)}mm" height="{_fmt(height)}mm" '
           f'viewBox="{_fmt(x0)} {_fmt(-y1)} {_fmt(width)} {_fmt(height)}">',
           f'<title>{escape(title[:120])}</title>',
           "<!-- Unidades: mm. Escala 1:1. Vista desde fuera de la pieza, sin espejo. Capas: corte, plegado, grabado. -->"]
    for name, stroke, _ in LAYERS:
        out.append(f'<g id="{name}" fill="none" stroke="{stroke}" stroke-width="0.08">')
        for loop in layers[name]:
            out.extend(_svg_loop(loop))
        out.append("</g>")
    out.append("</svg>")
    return ("\n".join(out) + "\n").encode("utf-8")


# --- Chapa de ForgeDown -----------------------------------------------------------------------------


def _pick_flat(mapping: Any) -> dict[str, Any] | None:
    if not isinstance(mapping, dict):
        return None
    if "contour" in mapping and "bends" in mapping:
        return mapping
    for value in reversed(list(mapping.values())):
        if isinstance(value, dict) and "contour" in value and "bends" in value:
            return value
    return None


def _make_forge(ctx: Context, source: str, design: dict[str, Any]) -> Any:
    from ..forge import _bought, _make

    return _make(ctx, source, design.get("original"), bought=_bought(ctx, design), partial=True)


def _forge_sheet(ctx: Context, part: Any, design: dict[str, Any]) -> tuple[dict[str, Any], list[str]] | None:
    """El desplegado de una chapa de ForgeDown: el guardado, o rehecho desde el texto del diseño."""
    source = design.get("source")
    saved = _pick_flat(design.get("flat") or design.get("unfold") or design.get("unfolds"))
    if saved is not None:
        return saved, list(design.get("notes", []))
    if not source:
        return None
    if not re.search(r"(?m)(?:^|[^A-Za-z0-9_])sheet(?:\s|\[)", source):
        return None
    result = _make_forge(ctx, source, design)
    body, flat, notes = _forge_parts(result, design)
    if getattr(body, "sheet", None) is None:
        return None
    if part.geometry != design.get("geometry"):
        raise A3DError("design_drifted", f"«{part.name}» cambió por otro lado después de su último diseño: su desplegado ya no es el de la pieza.", status=409,
                       hint="Pon el diseño al día con forge.edit, o da `face` para exportar solo una cara.")
    data = _pick_flat(flat)
    if data is None:
        augmented = _add_unfold(source)
        if augmented != source:
            result = _make_forge(ctx, augmented, design)
            body, flat, more = _forge_parts(result, design)
            notes = list(dict.fromkeys([*notes, *more]))
            data = _pick_flat(flat)
    if data is None:
        raise A3DError("no_unfold", f"«{part.name}» es una chapa de ForgeDown pero su diseño no da desplegado.", status=422,
                       hint="Añade al final del diseño «plano = unfold» y repite el exporte.")
    return data, notes


def _forge_parts(result: Any, design: dict[str, Any]) -> tuple[Any, dict[str, Any], list[str]]:
    from ..forge import engine

    if isinstance(result, engine.AssemblyResult):
        piece = next((p for p in result.pieces if p.name == design.get("piece")), None)
        if piece is None:
            raise A3DError("piece_missing", "El diseño del conjunto ya no tiene esa pieza.", status=409, hint="Actualiza el diseño con forge.read.")
        return piece.body, piece.flat, list(dict.fromkeys([*result.notes, *piece.notes]))
    return result.body, result.flat, list(result.notes)


def _add_unfold(source: str) -> str:
    if re.search(r"(?m)^\s*assembly\b", source):
        return source
    at = source.rfind("}")
    if at < 0:
        return source
    name = "plano_exportacion"
    while re.search(rf"\b{re.escape(name)}\b", source):
        name = "_" + name
    return source[:at] + f"  {name} = unfold\n" + source[at:]
