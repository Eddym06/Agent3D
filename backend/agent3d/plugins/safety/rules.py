"""Reglas de la revisión de riesgos. Cada riesgo dice en qué se basa, qué falta por saber y qué prueba física haría falta.

Ninguna regla concluye que algo es seguro. Que no salga un riesgo solo significa que estas reglas no lo ven.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Callable
from typing import Any

import numpy as np
import trimesh
from scipy.spatial import ConvexHull, QhullError

from ...core.geometry import GeometryStore
from ...core.materials import PRINTED, family
from ...core.models import Document, Part
from ..motion.kinematics import DOFS, Mechanism, pose_matrix
from ..motion.mjc import part_mass
from ..motion.shapes import solid
from .motion import FINGER_IN, FINGER_SAFE, pinches, span

# Temperatura a la que empieza a ablandarse una pieza impresa bajo carga, °C. Orientativa: depende de la marca.
SOFTENS = {"pla": 55, "petg": 70, "abs": 90, "nylon": 80, "tpu": 60, "pom": 100, "rubber": 80, "asa": 90, "pc": 105, "pc_abs": 100, "pctg": 70, "pp": 50, "pei": 165,
           "pla_cf": 50, "petg_cf": 65, "abs_cf": 90, "pa6_cf": 80, "pa6_gf": 80, "pa12_cf": 110, "paht_cf": 110, "pet_cf": 110, "ppa_cf": 110, "pps_cf": 180, "silicone": 180, "acrylic": 70}
# Cilindro de ensayo de piezas pequeñas: 31,7 mm de diámetro y fondo inclinado de 25,4 a 57,1 mm (16 CFR 1501, EN 71-1).
TUBE, DEPTH = 31.7, 57.1
ORDER = {"high": 0, "medium": 1, "low": 2}


def risk(kind: str, level: str, title: str, why: str, *, parts: list[str], basis: str, unknown: str, test: str, action: str,
         point: Any = None, key: Any = None) -> dict[str, Any]:
    # El mismo riesgo conserva su id entre revisiones: así se recuerda lo que alguien anotó sobre él.
    rid = "r_" + hashlib.sha1(repr((kind, sorted(parts), key)).encode()).hexdigest()[:10]
    return {"id": rid, "kind": kind, "level": level, "title": title, "why": why, "basis": basis, "unknown": unknown, "test": test, "action": action,
            "parts": parts, "point": None if point is None else [round(float(v), 3) for v in point]}


def names(doc: Document, ids: list[str], limit: int = 4) -> str:
    text = ", ".join(f"«{doc.parts[i].name}»" for i in ids[:limit])
    return text + (f" y {len(ids) - limit} más" if len(ids) > limit else "")


def n(v: float, digits: int = 1) -> str:
    text = f"{v:.{digits}f}"
    return (text.rstrip("0").rstrip(".") if "." in text else text).replace(".", ",")


def printed(part: Part) -> bool:
    return part.supply == "print" or (part.supply is None and family(part.material) in PRINTED)


def circle(points: np.ndarray) -> float:
    """Diámetro del menor círculo que encierra unos puntos del plano (método iterativo de Badoiu y Clarkson; se pasa menos de un 1 %)."""
    c = points.mean(axis=0)
    for i in range(1, 400):
        c = c + (points[int(np.linalg.norm(points - c, axis=1).argmax())] - c) / (i + 1)
    return 2 * float(np.linalg.norm(points - c, axis=1).max())


def fits_tube(hull: np.ndarray) -> bool:
    """¿Entra de pie, por alguno de sus tres ejes, en el cilindro de ensayo?"""
    size = np.ptp(hull, axis=0)
    return any(size[k] <= DEPTH and max(np.delete(size, k)) <= TUBE and circle(np.delete(hull, k, axis=1)) <= TUBE * 1.005 for k in range(3))


def small_parts(doc: Document, store: GeometryStore, c: dict[str, Any]) -> list[dict[str, Any]]:
    if c["children"] is False or (c["children"] is None and c["min_age"] is None):
        return []
    if c["min_age"] is not None and c["min_age"] >= 3 and not c["children"]:
        return []
    young = c["min_age"] is None or c["min_age"] < 3
    ids = [p.id for p in doc.parts.values() if fits_tube(solid(store, p.geometry, "draft").hull)]
    if not ids:
        return []
    return [risk("small_parts", "high" if young else "low", "Piezas que un niño pequeño puede tragarse",
                 f"{names(doc, ids)} {'caben' if len(ids) > 1 else 'cabe'} en el cilindro de ensayo de piezas pequeñas (Ø31,7 mm). Si se sueltan, pueden ahogar.",
                 parts=ids, basis="Tamaño de cada pieza y que lo usan niños" + ("" if c["min_age"] is not None else ", sin edad mínima declarada"),
                 unknown="Con qué fuerza se sueltan, y si al romperse una pieza grande salen trozos pequeños.",
                 test="Tirar, girar y dejar caer el conjunto como piden los ensayos de juguetes, y comprobar con el cilindro lo que se suelte.",
                 action="Agranda esas piezas, únelas de forma que no se suelten o no lo dejes al alcance de menores de 3 años.")]


def moving(doc: Document, store: GeometryStore, c: dict[str, Any], check: Callable[[], None], gaps: list[str]) -> list[dict[str, Any]]:
    out = []
    mech = Mechanism.build(doc)
    locked = {k.id for k in mech.locked}
    told: set[frozenset[str]] = set()  # En un mecanismo de lazo, varias juntas cierran el mismo hueco: se cuenta una vez.
    for j in sorted(doc.joints.values(), key=lambda j: not (j.motor and j.motor.enabled)):
        if j.type in ("fixed", "ball") or j.id in locked:
            continue
        found, complete = pinches(doc, store, j, check)
        found = [p for p in found if frozenset((p.a, p.b)) not in told]
        told |= {frozenset((p.a, p.b)) for p in found}
        if not complete:
            gaps.append(f"El recorrido de «{j.name}» no se pudo mirar entero.")
        unit = "°" if DOFS[j.type][0] == "r" else " mm"
        low, high, declared = span(j, mech.values(j)[0])
        motor = j.motor if j.motor and j.motor.enabled else None
        if found:
            worst = min(found, key=lambda p: (p.closes, -p.opens))
            tight = worst.closes < FINGER_IN
            force = f" Su motor empuja con hasta {n(motor.max_force)} {'N·m' if DOFS[j.type][0] == 'r' else 'N'}." if motor and motor.max_force else " Su motor no tiene límite de fuerza." if motor else ""
            out.append(risk("pinch", "high" if tight and (motor or c["children"]) else "medium", f"«{j.name}» puede atrapar un dedo",
                            f"Entre «{doc.parts[worst.a].name}» y «{doc.parts[worst.b].name}» el hueco pasa de {n(worst.opens)} a {n(worst.closes)} mm. "
                            f"Por {n(FINGER_IN, 0)} mm ya entra la punta de un dedo, y por debajo de {n(FINGER_SAFE, 0)} mm puede aplastarlo." + force
                            + (f" Pasa en {len(found)} parejas de piezas; esta es la que más se cierra." if len(found) > 1 else ""),
                            parts=[worst.a, worst.b], point=worst.point, key=j.id,
                            basis=f"Distancia entre piezas en 13 posiciones, de {n(low)} a {n(high)}{unit}" + ("" if declared else " (recorrido supuesto: la junta no tiene límites)"),
                            unknown="La fuerza real al cerrar y si alguien tendrá la mano ahí." if not motor else "Cuánto tarda en parar y si alguien tendrá la mano ahí.",
                            test="Cerrar el mecanismo sobre una barra blanda del grosor de un dedo y medir la fuerza con un dinamómetro.",
                            action="Limita el recorrido para dejar 25 mm, tapa la zona o avisa junto a ella."))
        elif motor and motor.max_force is None:
            out.append(risk("motor", "medium", f"El motor de «{j.name}» no tiene límite de fuerza", "Si algo se interpone, empujará con toda la fuerza que haga falta.",
                            parts=[j.child], key=j.id, basis="Datos de la junta", unknown="La fuerza y la velocidad del motor real.",
                            test="Bloquear el movimiento y medir la fuerza.", action="Pon un límite de fuerza en la junta y un motor que lo cumpla."))
    return out


def strength(doc: Document, c: dict[str, Any], results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    fresh: dict[str, dict[str, Any]] = {}
    for r in results:  # Del más reciente al más antiguo
        if not r.get("stale"):
            fresh.setdefault(r["part"], r)
    if c["holds_people"]:
        out.append(risk("people", "high", "Una persona depende de que no falle", "Declaraste que sostiene a una persona o que alguien queda debajo. Un fallo puede causar una lesión grave.",
                        parts=[], basis="Lo que declaraste", unknown="Cómo envejece, qué golpes recibirá y qué pasa si falla una sola pieza.",
                        test="Un ensayo de carga por encima de la prevista, repetido muchas veces, hecho por alguien cualificado y sin nadie debajo.",
                        action="No lo uses con personas hasta que lo revise un profesional. Añade una segunda sujeción que aguante si falla la primera."))
    if c["carries_load"] is False and not c["holds_people"]:
        return out
    loaded = c["carries_load"] or c["holds_people"]
    paper = [p.id for p in doc.parts.values() if printed(p)]
    if paper:
        level = "high" if c["holds_people"] else "medium" if loaded else "low"
        force = f" con {n(c['load_n'], 0)} N" if c["load_n"] else ""
        out.append(risk("printed_load", level, "Piezas impresas que quizá cargan peso",
                        f"{names(doc, paper)} {'son impresas' if len(paper) > 1 else 'es impresa'}. Entre capas aguanta bastante menos que el material macizo, y se deforma poco a poco si la carga{force} es continua.",
                        parts=paper, basis="Material o forma de fabricar" + ("" if loaded else "; no se sabe si carga peso"),
                        unknown="Orientación de impresión, relleno, adhesión entre capas y cuánto dura la carga.",
                        test="Imprimir la pieza tal como irá, cargarla poco a poco hasta que rompa y anotar con cuánto. Repetir con tres copias.",
                        action="Orienta las capas para que la carga no las separe, aumenta perímetros o usa otro material."))
    weak = [(p, r) for p, r in fresh.items() if p in doc.parts and isinstance(r.get("factor"), (int, float)) and r["factor"] < 2]
    for pid, r in weak:
        out.append(risk("low_factor", "high" if r["factor"] < 1 else "medium", f"«{doc.parts[pid].name}» queda cerca de su límite",
                        f"En «{r['title']}», la tensión llega a {n(r['max_von_mises'])} MPa: el límite elástico es {n(r['factor'], 2)} veces ese valor.", parts=[pid], key=r["study"],
                        basis="El último cálculo de resistencia" + (" (borrador)" if r.get("draft") else ""), unknown="Si las cargas y apoyos del estudio son los reales.",
                        test="Cargar la pieza real con esa misma fuerza y ver si vuelve a su forma.", action="Refuerza la zona marcada en el banco Resistencia o baja la carga."))
    lost = [p.id for p in doc.parts.values() if p.id not in fresh]
    if loaded and lost:
        out.append(risk("no_analysis", "medium", "Falta calcular la resistencia", f"Dices que carga peso y no hay un cálculo al día de {names(doc, lost)}.", parts=lost,
                        basis="Resultados guardados en el proyecto", unknown="Qué pieza se rompería primero y con cuánta carga.",
                        test="Cargar el conjunto por encima de lo previsto, con nadie cerca, y mirar qué cede.", action="Calcula en el banco Resistencia las piezas por las que pasa la carga."))
    return out


def tipping(doc: Document, store: GeometryStore, c: dict[str, Any]) -> list[dict[str, Any]]:
    parts = [p for p in doc.parts.values() if p.visible]
    if c["fixed"] or not parts:
        return []
    points, mass, com, unknown = [], 0.0, np.zeros(3), False
    for p in parts:
        s, m = solid(store, p.geometry, "draft"), pose_matrix(p.pose)
        points.append(s.hull @ m[:3, :3].T + m[:3, 3])
        kg, known = part_mass(doc, store, p.id)
        unknown |= not known
        mass += kg
        com += kg * (m[:3, :3] @ s.com + m[:3, 3])
    cloud = np.vstack(points)
    com /= max(mass, 1e-12)
    low = cloud[:, 2].min()
    feet = cloud[cloud[:, 2] < low + 0.3][:, :2]
    height = float(com[2] - low)
    try:
        # Distancia con signo del centro de masa a cada borde del apoyo: negativa = dentro.
        eq = ConvexHull(feet).equations
        margin = -float((eq[:, :2] @ com[:2] + eq[:, 2]).max())
    except (QhullError, ValueError):
        margin = 0.0  # Se apoya en un punto o en una línea
    angle = math.degrees(math.atan2(margin, max(height, 1e-6)))
    if angle >= 15:
        return []
    say = "Tal como está colocado, su peso cae fuera del apoyo: se vuelca solo." if margin <= 0 else f"Basta inclinarlo unos {n(angle, 0)}° para que se vuelque."
    return [risk("tipping", "high" if margin <= 0 or c["children"] else "medium", "Se puede volcar", say, parts=[p.id for p in parts][:1], point=[*com[:2], low],
                 basis="Peso y apoyo de las piezas visibles" + (", con densidades supuestas" if unknown else "") + ("" if c["fixed"] is False else "; se supone que no está atornillado"),
                 unknown="Qué carga llevará encima y si el suelo es firme.", test="Ponerlo cargado sobre una tabla e inclinarla 15°.",
                 action="Ensancha la base, baja el peso o fíjalo.")]


def edges(doc: Document, store: GeometryStore, c: dict[str, Any]) -> list[dict[str, Any]]:
    found, where = {}, None
    for gid in {p.geometry for p in doc.parts.values()}:
        s = solid(store, gid, "draft")
        if not s.closed or len(s.faces) > 400_000:
            continue
        mesh = trimesh.Trimesh(s.vertices, s.faces, process=False)
        sharp = (mesh.face_adjacency_angles > math.radians(115)) & mesh.face_adjacency_convex
        ends = mesh.vertices[mesh.face_adjacency_edges[sharp]]
        length = np.linalg.norm(ends[:, 0] - ends[:, 1], axis=1)
        if length.sum() >= 5:
            found[gid] = float(length.sum()), ends[int(length.argmax())].mean(axis=0)
    ids = [p.id for p in doc.parts.values() if p.geometry in found]
    if not ids:
        return []
    first = max(ids, key=lambda i: found[doc.parts[i].geometry][0])
    m = pose_matrix(doc.parts[first].pose)
    where = m[:3, :3] @ found[doc.parts[first].geometry][1] + m[:3, 3]
    return [risk("sharp", "medium" if c["children"] else "low", "Filos agudos", f"{names(doc, ids)} {'tienen' if len(ids) > 1 else 'tiene'} aristas de menos de 65°, que pueden cortar si quedan al alcance.",
                 parts=ids, point=where, basis="Ángulo entre las caras de cada pieza", unknown="Si esas aristas quedan tapadas al montar y si llevarán rebabas.",
                 test="Pasar por las aristas un trapo o una media: si se engancha, corta.", action="Redondea o achaflana esas aristas, y quita rebabas.")]


def surroundings(doc: Document, c: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    if c["max_temp"] is not None:
        hot = [p.id for p in doc.parts.values() if family(p.material) in SOFTENS and c["max_temp"] >= SOFTENS[family(p.material)] - 10]
        if hot:
            worst = min(SOFTENS[family(doc.parts[i].material) or ""] for i in hot)
            out.append(risk("heat", "high" if c["max_temp"] >= worst else "medium", "Puede ablandarse con el calor",
                            f"{names(doc, hot)} empieza{'n' if len(hot) > 1 else ''} a ceder hacia los {worst} °C y dijiste que llegará a {n(c['max_temp'], 0)} °C.", parts=hot,
                            basis="Material y temperatura declarada; el valor cambia según la marca", unknown="La temperatura real de la pieza al sol, dentro de un coche o junto a un motor.",
                            test="Dejar la pieza cargada a esa temperatura unas horas y medir si se ha deformado.", action="Cambia a un material que aguante más calor."))
    if c["food"]:
        ids = [p.id for p in doc.parts.values() if printed(p) or p.material is None or family(p.material) in ("brass", "steel", "steel_hard", "rubber")]
        if ids:
            out.append(risk("food", "medium", "Contacto con alimentos sin comprobar", f"No consta que {names(doc, ids)} sirva{'n' if len(ids) > 1 else ''} para alimentos. Las piezas impresas guardan bacterias entre capas.",
                            parts=ids, basis="Material y uso declarado", unknown="El grado alimentario del material, del colorante y de la boquilla.",
                            test="Pedir al fabricante el certificado del material exacto; un ensayo de migración si se va a vender.", action="Usa material certificado y sin capas al descubierto, o una funda o recipiente aparte."))
    if c["outdoors"]:
        ids = [p.id for p in doc.parts.values() if family(p.material) in ("pla", "abs", "steel", "steel_hard", "nylon")]
        if ids:
            out.append(risk("outdoors", "low", "Se estropea a la intemperie", f"{names(doc, ids)} pierde{'n' if len(ids) > 1 else ''} resistencia o se oxida{'n' if len(ids) > 1 else ''} con sol, agua o humedad.",
                            parts=ids, basis="Material y uso declarado", unknown="Cuánto tiempo estará fuera y con qué protección.", test="Dejar una copia fuera varias semanas y compararla cargada con una nueva.",
                            action="Protege la superficie o cambia de material, y revísalo cada cierto tiempo."))
    return out


def loose(doc: Document) -> list[dict[str, Any]]:
    if not doc.joints:
        return []
    joined = {x for j in doc.joints.values() for x in (j.child, j.parent) if x}
    ids = [p.id for p in doc.parts.values() if p.id not in joined]
    return [risk("loose", "low", "Piezas sin unión declarada", f"{names(doc, ids)} no {'tienen' if len(ids) > 1 else 'tiene'} ninguna junta: no consta qué {'las' if len(ids) > 1 else 'la'} sujeta.", parts=ids,
                 basis="Juntas del proyecto", unknown="Si van atornilladas, pegadas, a presión o sueltas.", test="Agitar y dar la vuelta al conjunto montado: no debe soltarse nada.",
                 action="Declara su junta o añade una sujeción.")] if ids else []


QUESTIONS = [
    ("carries_load", "¿Tiene que aguantar peso o fuerza?", "Sin saberlo no se puede valorar si las piezas resisten."),
    ("holds_people", "¿Sostiene a una persona, o alguien queda debajo?", "Cambia por completo la gravedad de un fallo."),
    ("children", "¿Lo usarán niños o estará a su alcance?", "Decide si las piezas pequeñas y los atrapamientos son graves."),
    ("fixed", "¿Va atornillado o fijado a algo?", "Si no, se mira si puede volcar."),
    ("food", "¿Tocará alimentos?", "Pocos materiales impresos sirven para eso."),
    ("outdoors", "¿Estará a la intemperie?", "El sol y la humedad debilitan varios plásticos."),
    ("max_temp", "¿Qué temperatura máxima tendrá?", "El PLA empieza a ceder hacia los 55 °C, menos que un coche al sol."),
]


def questions(c: dict[str, Any], doc: Document) -> list[dict[str, str]]:
    out = [{"field": k, "question": q, "why": why} for k, q, why in QUESTIONS if c[k] is None]
    if c["children"] and c["min_age"] is None:
        out.insert(0, {"field": "min_age", "question": "¿Desde qué edad?", "why": "Por debajo de 3 años, una pieza que quepa en la boca es un riesgo grave."})
    if (c["carries_load"] or c["holds_people"]) and c["load_n"] is None:
        out.insert(0, {"field": "load_n", "question": "¿Cuánta fuerza, en newtons?", "why": "10 N son aproximadamente 1 kg colgado."})
    return out


def blind(doc: Document) -> list[str]:
    """Lo que esta revisión no puede ver en este proyecto."""
    out = []
    if vague := [p.id for p in doc.parts.values() if p.material is None and p.density is None]:
        out.append(f"Sin material asignado: {names(doc, vague)}. Su peso y su resistencia son desconocidos.")
    if broken := [p.id for p in doc.parts.values() if not doc.geometries[p.geometry].closed or doc.geometries[p.geometry].volume <= 0]:
        out.append(f"No son sólidos cerrados: {names(doc, broken)}. Su peso y sus filos no se pueden medir bien.")
    if not doc.joints and len(doc.parts) > 1:
        out.append("No hay juntas: no se sabe qué se mueve ni qué sujeta a qué, así que no se buscaron atrapamientos.")
    if any(j.type != "fixed" for j in doc.joints.values()):
        out.append("El recorrido se mira entre los límites de cada junta. Si otra pieza o la mesa frena antes, el hueco real es otro; si no frena, puede haber golpes: compruébalo simulando hasta los dos límites.")
    if any(j.type == "ball" for j in doc.joints.values()):
        out.append("Los atrapamientos en rótulas no se miran.")
    out.append("No se valoran electricidad, baterías, productos químicos, presión, ruido, fuego ni normas legales.")
    return out
