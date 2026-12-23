"""steps.bom: lista de materiales y su exportación a CSV."""

from __future__ import annotations

import csv
import io
import os
import re
from typing import Any, Literal

from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from ..cables.rows import KIND
from ..cables.rows import rows as cable_rows
from ..motion.mjc import DEFAULT_DENSITY, part_mass
from ..motion.shapes import solid

_COPY = re.compile(r"\s*[\(\[#]?\d+[\)\]]?$")


def stem(names: list[str]) -> str:
    """Nombre común de piezas iguales: «Tornillo M6×44 (1)» y «(2)» dan «Tornillo M6×44»; «Pomo derecho» e «izquierdo», «Pomo»."""
    if len(names) == 1:
        return names[0]
    cut = {re.sub(r"\s*\(\d+\)$", "", n) for n in names}
    if len(cut) > 1:
        cut = {_COPY.sub("", n).strip() for n in names}
    if len(cut) == 1 and "" not in cut:
        return cut.pop()
    words = os.path.commonprefix([n.split() for n in names])
    while words and len(words[-1]) < 4 and words[-1].isalpha():  # No acabar en «de», «del», «la».
        words.pop()
    return " ".join(words) or names[0]


def rows(ctx: Context, only: set[str] | None = None) -> list[dict[str, Any]]:
    doc, groups = ctx.doc, {}
    for p in doc.parts.values():
        if only is None or p.id in only:
            bought = p.purchase.model_dump_json() if p.purchase else ""
            groups.setdefault((p.geometry, p.material, p.density, p.supply, bought), []).append(p)
    when = {pid: i for i, s in reversed(list(enumerate(doc.steps))) for pid in s.parts}
    out = []
    for (gid, material, _, supply, _), parts in groups.items():
        mass, known = part_mass(doc, ctx.geometry, parts[0].id)
        m = doc.materials.get(material or "")
        g = doc.geometries[gid]
        out.append({"name": stem([p.name for p in parts]), "quantity": len(parts), "material": m.name if m else None,
                    "size_mm": [round(b - a, 2) for a, b in zip(g.bbox_min, g.bbox_max, strict=True)],
                    "mass_g": round(mass * 1000, 2), "total_g": round(mass * 1000 * len(parts), 2),
                    "assumed": not known or not solid(ctx.geometry, gid).closed, "parts": [p.id for p in parts], "supply": supply,
                    "spec": parts[0].purchase.spec if parts[0].purchase else "",
                    "_order": min(when.get(p.id, 1e9) for p in parts)})
    out.sort(key=lambda r: (r["_order"], r["name"]))
    for i, r in enumerate(out):
        del r["_order"]
        r["item"] = i + 1
    return out


SUPPLY = {"buy": "Comprar", "print": "Imprimir", "cut": "Cortar", "make": "Fabricar", None: "Sin decidir"}


def safe(text: str | None) -> str:
    """Una celda que empieza por = + - @ se ejecutaría como fórmula al abrir el CSV: se antepone un apóstrofo."""
    text = re.sub(r"[\x00-\x1f\x7f]+", " ", text or "")
    return "'" + text if re.match(r"\s*[=+\-@＝＋－＠]", text) else text


class BomParams(Params):
    csv: bool = Field(False, description="Guarda además un archivo CSV en la carpeta de exportes")
    separator: Literal[";", ","] = Field(";", description="; con coma decimal, como Excel en español; , con punto decimal")
    parts: list[str] | None = Field(None, description="Limitar a estas piezas")


@command("steps.bom", "Lista de materiales", kind="control", examples=[{}, {"csv": True}])
def bom(ctx: Context, p: BomParams) -> dict[str, Any]:
    """Lista de materiales en orden de montaje: las piezas con la misma forma y material van en una sola fila, con cantidad,
    material, medidas de su caja (mm), masa (g) y cómo se consigue (`supply`: buy, print, cut, make o null si no se ha decidido). `assumed` marca las masas estimadas porque falta el material o el sólido no es
    cerrado. `cables` son los cables y mangueras, con su largo de corte (mm, holgura incluida). Con `csv` devuelve también `url` para descargar el archivo."""
    for pid in p.parts or []:
        ctx.part(pid)
    items = rows(ctx, set(p.parts) if p.parts else None)
    if not items:
        raise A3DError("no_parts", "No hay piezas que listar.", hint="Importa un STEP primero.")
    out: dict[str, Any] = {"items": items, "kinds": len(items), "pieces": sum(r["quantity"] for r in items),
                           "total_kg": round(sum(r["total_g"] for r in items) / 1000, 6)}
    if lines := cable_rows(ctx) if not p.parts else []:
        out["cables"] = lines
    if any(r["assumed"] for r in items):
        out["warning"] = f"Algunas masas son estimadas: sin material se usan {DEFAULT_DENSITY:.0f} kg/m³."
    if p.csv:
        number = (lambda v: str(v).replace(".", ",")) if p.separator == ";" else str
        buf = io.StringIO()
        w = csv.writer(buf, delimiter=p.separator, lineterminator="\r\n")
        w.writerow(["N.º", "Pieza", "Cantidad", "Material", "Medidas (mm)", "Masa (g)", "Masa total (g)", "Masa estimada", "Cómo se consigue", "Qué comprar"])
        for r in items:
            w.writerow([r["item"], safe(r["name"]), r["quantity"], safe(r["material"]), " x ".join(number(v) for v in r["size_mm"]),
                        number(r["mass_g"]), number(r["total_g"]), "sí" if r["assumed"] else "", SUPPLY[r["supply"]], safe(r["spec"])])
        for i, c in enumerate(lines):
            w.writerow([len(items) + i + 1, safe(c["name"]), 1, "", f"Ø{number(c['diameter_mm'])}" + (f" x {number(c['cut_mm'])}" if c["cut_mm"] else ""), "", "", "", KIND[c["kind"]], safe(c["spec"])])
        name = re.sub(r"[^\w\- ]+", "_", ctx.doc.name).strip()[:60] or "proyecto"
        path = ctx.app.home / "exportes" / f"{name} - materiales.csv"
        try:
            path.write_text(buf.getvalue(), "utf-8-sig", newline="")
        except PermissionError as exc:
            raise A3DError("file_busy", f"No se puede escribir «{path.name}»: está abierto en otro programa.",
                           hint="Ciérralo y repite.") from exc
        out |= {"file": str(path), "url": f"/api/files/{path.name}"}
    return out
