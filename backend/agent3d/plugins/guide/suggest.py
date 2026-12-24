"""Cómo conseguir cada pieza, deducido del nombre, el material y la forma. Es una propuesta: decide siempre una persona o la IA que la acepta."""

from __future__ import annotations

import math
import re

import numpy as np

from ...core.materials import PRINTED, family
from ...core.models import Document, Geometry, Part
from ..steps.propose import is_fastener

# Piezas que casi nunca se fabrican en casa. Solo se mira el nombre.
BOUGHT = re.compile(
    r"\b(arandela|rodamiento|cojinete|muelle|resorte|pasador el[aá]stico|circlip|anillo (el[aá]stico|de retenci[oó]n)|junta t[oó]rica|t[oó]rica|ret[eé]n|im[aá]n|correa|cadena|"
    r"polea gt2|motor|servo|bomba|v[aá]lvula|racor|abrazadera|brida|bisagra|varilla roscada|sensor|interruptor|bater[ií]a|pila|cable|manguera|remache|inserto|"
    r"washer|bearing|bushing|spring|o-?ring|magnet|belt|chain|motor|pump|valve|fitting|clamp|hinge|threaded rod|lead ?screw|switch|battery|hose|rivet|heat.?set|insert)(e?s)?\b", re.IGNORECASE)
# «Soporte del motor» no es un motor: lo que manda es de qué es la pieza, no lo que lleva.
HOLDS = re.compile(r"^\s*(soporte|tapa|placa|base|carcasa|caja|cuerpo|brazo|alojamiento|gu[ií]a|asiento|sujeci[oó]n|adaptador|separador|probeta)\b|"
                   r"\b(bracket|mount|holder|plate|cover|housing|support|block|spacer|adapter|case|box)\b", re.IGNORECASE)
METAL = {"steel", "steel_hard", "stainless", "aluminum", "brass", "cast_iron"}
SHEET, BAR = 0.2, 4.0  # Una chapa mide de grueso menos de la quinta parte del ancho; una barra, más de cuatro veces su sección.


def stock(g: Geometry) -> tuple[str, float] | None:
    """¿Sale de un corte recto? («sheet», grueso) o («bar», largo) si su sección es constante entre dos caras planas paralelas e iguales."""
    if g.volume <= 0 or g.solids != 1:
        return None
    planes = sorted((f for f in g.faces if f.kind == "plane" and f.normal), key=lambda f: -f.area)[:12]
    for i, a in enumerate(planes):
        for b in planes[i + 1:]:
            if np.dot(a.normal, b.normal) > -0.9999 or abs(a.area - b.area) > 0.002 * a.area:
                continue
            far = abs(float(np.dot(np.subtract(a.center, b.center), a.normal)))
            if far < 1e-3 or abs(a.area * far - g.volume) > 0.01 * g.volume:
                continue
            across = math.sqrt(a.area)
            if far < SHEET * across and far <= 25:
                return "sheet", far
            k = int(np.argmax(np.abs(a.normal)))
            wide = max((h - w for i, (w, h) in enumerate(zip(g.bbox_min, g.bbox_max, strict=True)) if i != k), default=0) if abs(a.normal[k]) > 0.9999 else across
            if far > BAR * across and far > 1.5 * wide:  # Un perfil en Z tan ancho como largo no sale de una barra.
                return "bar", far
    return None


def suggest(doc: Document, part: Part) -> dict[str, str] | None:
    """{supply, why, reason}: `why` es un código para la interfaz. None si no hay base para proponer nada."""
    g = doc.geometries[part.geometry]
    holder = HOLDS.search(part.name) is not None
    if is_fastener(part.name) and not holder:
        return {"supply": "buy", "why": "fastener", "reason": "Por el nombre parece un tornillo, una tuerca o similar."}
    if not holder and (m := BOUGHT.search(part.name)) and (not part.name[: m.start()].strip() or not re.search(r"\b(de|del|para)\b", part.name[: m.start()])):
        return {"supply": "buy", "why": "catalog", "reason": f"Por el nombre («{m.group(0)}») parece una pieza de catálogo."}
    if family(part.material) in PRINTED:
        return {"supply": "print", "why": "plastic", "reason": f"Su material, {doc.materials[part.material].name}, se suele imprimir."}
    if g.source == "mesh":
        return {"supply": "print", "why": "mesh", "reason": "Viene de un STL o 3MF, formatos pensados para imprimir."}
    if part.material and (found := stock(g)):
        kind, size = found
        mm = f"{size:.1f}".rstrip("0").rstrip(".").replace(".", ",")
        if kind == "sheet":
            return {"supply": "cut", "why": "sheet", "reason": f"Es una plancha de {mm} mm con el mismo grosor en toda la pieza."}
        return {"supply": "cut", "why": "bar", "reason": f"Es una barra o perfil de {mm} mm de largo con la misma sección."}
    if family(part.material) in METAL:
        return {"supply": "make", "why": "metal", "reason": f"Es de {doc.materials[part.material].name} y no sale de un corte recto: habrá que mecanizarla o encargarla."}
    return None
