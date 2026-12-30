"""Piezas compradas: puntos de montaje buscados por lo que son sus caras, hueco con holgura y patrón de agujeros."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from build123d import Location, Plane, Shape, Solid
from build123d import offset as _offset

from ...retouch import solid
from ...retouch.build import SCREWS
from ..body import Body, Root, center, combine, named
from ..engine import Engine, MountOut, transform
from ..evaluate import Wrong
from ..registry import Field, assembly_op

FACE_TOL = 1e-3  # mm: misma cota o misma recta
DIRECTION_TOL = 1e-6  # 1 - cos(ángulo): misma dirección


def _mm(v: float) -> str:
    return f"{v:.6g}".replace(".", ",")


def _vector(v: Any) -> str:
    return "[" + ", ".join(_mm(float(x)) for x in v) + "]"


def _unit(v: Any) -> np.ndarray:
    return solid._u(np.asarray(v, float))


def _axis_of(face: Any) -> tuple[np.ndarray, np.ndarray]:
    axis = face.axis_of_rotation
    return np.array(tuple(axis.position), float), _unit(tuple(axis.direction))


def _canonical(v: np.ndarray) -> np.ndarray:
    """La misma recta con un sentido estable: el primer componente no nulo, positivo."""
    for x in v:
        if abs(float(x)) > 1e-9:
            return -v if x < 0 else v
    return v


def _diameter(face: Any) -> float | None:
    kind = face.geom_type.name
    if kind in ("CYLINDER", "SPHERE"):
        return 2 * float(face.radius)
    return None


def _plane_point(face: Any) -> np.ndarray:
    return np.array(tuple(face.position_at(0.5, 0.5)), float)


def _centre(face: Any) -> np.ndarray:
    if face.geom_type.name == "SPHERE":
        bb = face.bounding_box()
        return np.array([(bb.min.X + bb.max.X) / 2, (bb.min.Y + bb.max.Y) / 2, (bb.min.Z + bb.max.Z) / 2], float)
    return np.array(tuple(face.center()), float)


def _direction_matches(face: Any, direction: np.ndarray) -> bool:
    kind = face.geom_type.name
    if kind == "PLANE":
        return float(_unit(tuple(face.normal_at())) @ direction) > 1 - DIRECTION_TOL
    if kind in ("CYLINDER", "CONE", "TORUS"):
        return abs(float(_axis_of(face)[1] @ direction)) > 1 - DIRECTION_TOL
    return False


def _position_matches(face: Any, point: np.ndarray) -> bool:
    kind = face.geom_type.name
    if kind == "PLANE":
        n, p = _unit(tuple(face.normal_at())), _plane_point(face)
        return abs(float((point - p) @ n)) <= FACE_TOL
    if kind in ("CYLINDER", "CONE", "TORUS"):
        origin, direction = _axis_of(face)
        v = point - origin
        return float(np.linalg.norm(v - direction * float(v @ direction))) <= FACE_TOL
    if kind == "SPHERE":
        bb = face.bounding_box()
        c = np.array([(bb.min.X + bb.max.X) / 2, (bb.min.Y + bb.max.Y) / 2, (bb.min.Z + bb.max.Z) / 2], float)
        return float(np.linalg.norm(point - c)) <= FACE_TOL
    return False


FACE_WORDS = {"plane": "planas", "cylinder": "cilíndricas", "cone": "cónicas", "sphere": "esféricas", "torus": "toroidales"}
FACE_ONE = {"plane": "plana", "cylinder": "cilíndrica", "cone": "cónica", "sphere": "esférica", "torus": "toroidal"}


def _detail(expected: str, diameter: float | None, at: Any, direction: np.ndarray | None) -> str:
    parts = []
    if diameter is not None:
        parts.append(f"de diámetro {_mm(diameter)} mm")
    if direction is not None:
        parts.append(f"con {'normal' if expected == 'plane' else 'eje'} en la dirección {_vector(direction)}")
    if at is not None:
        parts.append(f"que pasa por {_vector(at)}")
    return " ".join(parts)


def _criteria(kind: str, expected: str, diameter: float | None, at: Any, direction: np.ndarray | None) -> str:
    return f"cara {FACE_ONE[expected]} {_detail(expected, diameter, at, direction)}".rstrip()


def _available(shape: Any, expected: str) -> str:
    faces = [f for f in shape.faces() if f.geom_type.name.lower() == expected]
    if not faces:
        return f"No hay ninguna cara {FACE_ONE[expected]}: la forma tiene {len(shape.faces())} caras de otros tipos."
    if expected in ("cylinder", "sphere"):
        diameters = sorted({round(_diameter(f) or 0.0, 3) for f in faces})
        return f"Hay {len(faces)} caras {FACE_WORDS[expected]} con diámetros (mm): {', '.join(_mm(x) for x in diameters)}."
    return f"Hay {len(faces)} caras {FACE_WORDS[expected]}."


@assembly_op("mount", "Punto de montaje con nombre sobre las caras de la pieza: axis (eje), face (cara de apoyo) o pattern (patrón de agujeros)", [
    Field("kind", "word", "Qué punto es: axis, face o pattern", True, bare=True, words=("axis", "face", "pattern")),
    Field("type", "word", "Tipo de cara a buscar", words=("plane", "cylinder", "cone", "sphere", "torus")),
    Field("d", "size", "Diámetro de una cara redonda"),
    Field("at", "point", "Un punto de la cara, del eje o del centro del patrón"),
    Field("dir", "direction", "Normal de la cara plana o dirección del eje"),
], "pie = add box [40, 30, 10] mm at [0, 0, 0]\ntaladro = hole 5 mm on pie.top at [10, 0] mm\nsalida = mount axis d 5 mm dir -z\napoyo = mount face dir -z at [0, 0, 0] mm",
    {"axis": "la cara redonda del eje", "face": "la cara plana de apoyo", "pattern": "las caras de los agujeros del patrón"})
def mount(e: Engine, step: str, a: Any) -> str:
    e.need("mount")
    kind = a.kind
    expected = a.type or ("plane" if kind == "face" else "cylinder")
    if kind == "face" and expected != "plane":
        raise Wrong("una cara de apoyo (face) es plana: `type` tiene que ser plane.", "Quita type o escribe type plane.")
    if kind == "pattern" and expected != "cylinder":
        raise Wrong("un patrón de agujeros (pattern) son caras cilíndricas: `type` tiene que ser cylinder.", "Quita type o escribe type cylinder.")
    if kind == "axis" and expected not in ("cylinder", "cone", "torus"):
        raise Wrong(f"un eje (axis) no sale de una cara {FACE_ONE.get(expected, expected)}.", "Usa una cara cilíndrica, cónica o toroidal.")
    if a.d is not None and expected not in ("cylinder", "sphere"):
        raise Wrong("`d` solo se puede buscar en caras cilíndricas o esféricas.", "Quita d o busca esas caras.")
    direction = _unit(a.dir) if a.dir is not None else None
    at = np.asarray(a.at, float) if a.at is not None else None
    faces = e.body.shape.faces()
    cands = [f for f in faces if f.geom_type.name.lower() == expected]
    if a.d is not None:
        cands = [f for f in cands if _diameter(f) is not None and abs(float(_diameter(f)) - a.d) <= FACE_TOL]
    if direction is not None:
        cands = [f for f in cands if _direction_matches(f, direction)]
    if at is not None and kind != "pattern":
        cands = [f for f in cands if _position_matches(f, at)]

    def missing() -> Wrong:
        where = _criteria(kind, expected, a.d, a.at, direction)
        return Wrong(f"no encuentra ninguna {where}.", _available(e.body.shape, expected) + " Revisa el diámetro, el punto y la dirección; la forma comprada pudo cambiar.")

    if kind != "pattern":
        if not cands:
            raise missing()
        if len(cands) > 1:
            raise Wrong(f"encuentra {len(cands)} caras {FACE_WORDS[expected]} {_detail(expected, a.d, a.at, direction)} y tiene que ser una.".replace("  ", " "), "Acota con d, at o dir; si es un patrón de tornillos usa mount pattern.")
        face = cands[0]
        if kind == "axis":
            origin, raw = _axis_of(face)
            out_dir = direction if direction is not None else _canonical(raw)
            value = MountOut("axis", tuple(float(x) for x in origin), tuple(float(x) for x in out_dir), float(face.radius) if face.geom_type.name == "CYLINDER" else None)
        else:
            origin, raw = _plane_point(face), _unit(tuple(face.normal_at()))
            value = MountOut("face", tuple(float(x) for x in origin), tuple(float(x) for x in (direction if direction is not None else raw)))
        chosen = [face]
    else:
        if not cands:
            raise missing()
        origin0, raw0 = _axis_of(cands[0])
        for face in cands[1:]:
            if abs(float(_axis_of(face)[1] @ raw0)) <= 1 - DIRECTION_TOL:
                raise Wrong("encuentra caras cilíndricas con ejes que no son paralelos.", "Acota con `dir` la dirección de los agujeros del patrón.")
        common = direction if direction is not None else _canonical(raw0)
        lines: list[np.ndarray] = []
        for face in cands:
            origin, _ = _axis_of(face)
            spot = origin - common * float(origin @ common)  # Un punto de la recta, en el plano perpendicular al eje por el origen
            if not any(float(np.linalg.norm(spot - was)) <= FACE_TOL for was in lines):
                lines.append(spot)
        lines.sort(key=lambda q: tuple(round(float(x), 6) for x in q))
        centroid = sum(lines, np.zeros(3)) / len(lines)
        if at is not None:
            v = at - centroid
            off = float(np.linalg.norm(v - common * float(v @ common)))
            if off > FACE_TOL:
                raise Wrong(f"el centro del patrón queda a {off:.3g} mm de {_vector(at)}.".replace(".", ",", 1),
                            "Quita `at` o pon un punto sobre el eje del centro del patrón.")
        value = MountOut("pattern", tuple(float(x) for x in centroid), tuple(float(x) for x in common), None,
                         tuple(tuple(float(x) for x in spot) for spot in lines))
        chosen = list(cands)
    roots = [Root(frozenset([f"{step}|{kind}"]), center(face), (face,)) for face in chosen]
    e.body = Body(e.body.shape, (*e.body.roots, *roots), e.body.sheet)
    e.out.mounts[step] = value
    return f"Punto de montaje {kind}: {len(chosen)} {'cara' if len(chosen) == 1 else 'caras'}"


@assembly_op("pocket", "Hueco para alojar otra pieza anterior del conjunto, con la holgura declarada por lado", [
    Field("piece", "piece", "Pieza anterior que se aloja", True, bare=True),
    Field("clearance", "length", "Holgura por lado", True),
    Field("at", "point", "Dónde se lleva el origen de la pieza alojada"),
    Field("turn", "angle", "Giro del hueco alrededor de Z", default=0.0),
], "assembly \"Prueba\" {\n  piece pin \"Pin\" { c = add cylinder d 10 mm h 20 mm at [0, 0, 0] }\n  piece base \"Base\" { b = add box [40, 40, 30] mm at [0, 0, 0]\n    h = pocket pin clearance 1 mm }\n  place pin at [0, 0, 0]\n  place base at [0, 0, 0]\n}",
    {"wall": "las caras del hueco"})
def pocket(e: Engine, step: str, a: Any) -> str:
    e.need("pocket")
    if not e.assembly:
        raise Wrong("«pocket» solo vale dentro de un assembly.", "Aloja otra pieza anterior del mismo conjunto.")
    if a.clearance < 0:
        raise Wrong(f"la holgura no puede ser negativa ({_mm(a.clearance)} mm).", "Da una holgura mayor o igual que cero.")
    target = e.known.get(a.piece)
    if target is None:
        raise Wrong(f"no hay ninguna pieza anterior llamada «{a.piece}».", f"Declara y construye antes la pieza que se aloja. Hay: {', '.join(e.known) or 'ninguna'}.")
    if target.body.shape is None:
        raise Wrong(f"la pieza «{a.piece}» no tiene forma que alojar.")
    if target.body.mesh:
        raise Wrong(f"«{a.piece}» está esculpida y pocket necesita superficies exactas.", "Haz el hueco con una forma sencilla, como cut box, dejando holgura.")
    shape = target.body.shape
    if a.clearance > 0:
        try:
            expanded = _offset(shape, amount=a.clearance)
        except Exception as exc:
            raise Wrong(f"no se pudo dar {_mm(a.clearance)} mm de holgura alrededor de «{a.piece}».", "Prueba una holgura menor o revisa la forma comprada.") from exc
        expanded = Shape.cast(expanded.wrapped)
        if not solid._ok(expanded) or len(expanded.solids()) != 1 or solid.volume(expanded) <= solid.volume(shape) + 1e-6:
            raise Wrong(f"la holgura de {_mm(a.clearance)} mm no da un sólido sano alrededor de «{a.piece}».", "Prueba una holgura menor.")
    else:
        expanded = shape
    turn = math.radians(a.turn)
    if a.at is not None or abs(turn) > 1e-12:
        m = np.eye(4)
        m[:3, :3] = np.array([[math.cos(turn), -math.sin(turn), 0.0], [math.sin(turn), math.cos(turn), 0.0], [0.0, 0.0, 1.0]])
        m[:3, 3] = e.p(a.at or (0, 0, 0))
        expanded = expanded.moved(Location(transform(m)))
    tool = named(expanded, step, "wall")
    e.apply(step, "cut", tool)
    return f"Aloja «{a.piece}» con {_mm(a.clearance)} mm de holgura por lado"


@assembly_op("pattern", "Taladra en esta pieza el patrón de agujeros de un punto de montaje de otra pieza anterior, con el diámetro de paso que se dé", [
    Field("of", "mount", "Pieza.punto, un punto de montaje de tipo pattern", True, bare=True),
    Field("d", "bore", "Diámetro de paso (M3 = de paso, o un diámetro)", True),
], "assembly \"Prueba\" {\n  piece servo \"Servo\" {\n    c = add box [40, 20, 30] mm at [0, 0, 0]\n    agujeros = cut cylinder d 3.2 mm h 40 mm at [[-10, -5, 0], [10, -5, 0], [-10, 5, 0], [10, 5, 0]] mm\n    tornillos = mount pattern d 3.2 mm dir z\n  }\n  piece soporte \"Soporte\" {\n    placa = add box [60, 40, 8] mm at [0, 0, -8 mm]\n    taladros = pattern servo.tornillos d M3\n  }\n  place servo at [0, 0, 0]\n  place soporte at [0, 0, 0]\n}",
    {"side": "la pared de cada agujero", "mouth": "las bocas"})
def pattern(e: Engine, step: str, a: Any) -> str:
    e.need("pattern")
    if not e.assembly:
        raise Wrong("«pattern» solo vale dentro de un assembly.", "Copia el patrón de otra pieza anterior del mismo conjunto.")
    piece_name, mount_name = a.of
    target = e.known.get(piece_name)
    if target is None:
        raise Wrong(f"no hay ninguna pieza anterior llamada «{piece_name}».", f"Declara y construye antes la pieza del patrón. Hay: {', '.join(e.known) or 'ninguna'}.")
    point = target.mounts.get(mount_name)
    if point is None:
        raise Wrong(f"la pieza «{piece_name}» no tiene el punto de montaje «{mount_name}».", f"Tiene: {', '.join(sorted(target.mounts)) or 'ninguno'}.")
    if point.kind != "pattern" or not point.centers:
        raise Wrong(f"«{piece_name}.{mount_name}» es un punto de tipo {point.kind}, no es un patrón de agujeros.", "Declara el patrón con mount pattern.")
    diameter = float(SCREWS[a.d][0]) if isinstance(a.d, str) else float(a.d)
    if diameter <= 0:
        raise Wrong(f"el diámetro de paso tiene que ser mayor que 0 ({_mm(diameter)} mm).")
    direction = _unit(point.direction)
    bb = e.body.shape.bounding_box(optimal=False)
    corners = np.array([(x, y, z) for x in (bb.min.X, bb.max.X) for y in (bb.min.Y, bb.max.Y) for z in (bb.min.Z, bb.max.Z)], float)
    along = corners @ direction
    lo, hi = float(along.min()), float(along.max())
    length = hi - lo + 2.0

    def label(face: Any) -> list[str]:
        return ["side"] if face.geom_type.name != "PLANE" else ["mouth"]

    bodies = []
    for index, spot in enumerate(point.centers):
        origin = np.asarray(spot, float)
        start = origin + direction * ((lo - 1.0) - float(origin @ direction))
        cylinder = Solid.make_cylinder(diameter / 2, length, Plane(origin=tuple(float(x) for x in start), z_dir=tuple(float(x) for x in direction)))
        body = named(cylinder, step, label)
        touched = combine("keep", e.body, body)
        if touched is None:
            e.notes.append(f"No se pudo comprobar si «{step}[{index}]», del patrón «{piece_name}.{mount_name}», toca la pieza.")
        elif touched.shape is None or touched.volume <= 1e-9:
            raise Wrong(f"el agujero «{step}[{index}]», del patrón «{piece_name}.{mount_name}» (Ø{_mm(diameter)} mm) no toca la pieza.",
                        "Revisa el tamaño de la pieza o que las dos piezas compartan los mismos ejes locales.")
        bodies.append(body)
    tool = e.merge(e.many(step, bodies))
    e.apply(step, "cut", tool)
    e.out.copied.append((step, piece_name, mount_name))
    return f"{len(bodies)} agujeros del patrón «{piece_name}.{mount_name}», Ø{_mm(diameter)} de paso"
