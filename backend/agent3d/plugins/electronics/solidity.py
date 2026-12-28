"""Un componente es un cuerpo ya armado: ni otro componente ni una pieza pueden ocupar su sitio (`solid` en la ficha).

Su volumen es el de `forma.forge`, con sus agujeros: un tornillo sigue pasando por donde de verdad pasa. Un tipo sin forma
(propio o traído de fuera) usa la caja de su `size`."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import manifold3d
import numpy as np
import trimesh

from ...core.models import Document
from ..motion.kinematics import pose_matrix
from ..motion.mjc import Extra
from ..motion.shapes import solid
from .schema import Electronics

LIBRARY = Path(__file__).with_name("library")
OBSTACLE = "componente_"  # Así empieza el nombre de su cuerpo en la física
FLUSH_MM = 0.05  # Meterse menos que esto es apoyarse
SPECK_MM3 = 0.5  # Un roce menor es ruido del mallado


def _manifold(vertices: np.ndarray, faces: np.ndarray) -> manifold3d.Manifold:
    mesh = trimesh.Trimesh(vertices, faces)
    mesh.merge_vertices()
    return manifold3d.Manifold(manifold3d.Mesh(mesh.vertices.astype(np.float32), mesh.faces.astype(np.uint32)))


@lru_cache(maxsize=256)
def _forma(name: str) -> tuple[manifold3d.Manifold, ...]:
    """Los sólidos de `forma.forge` de un tipo de la biblioteca, en sus ejes. Vacío si no tiene."""
    from ..forge import engine
    from .checking import _library_entry

    forma = LIBRARY / name / "forma.forge"
    if not forma.is_file():
        return ()
    with _library_entry(name, forma):
        built = engine.make_assembly(f'forgedown 1\nassembly "x" {{\n  use c = biblioteca.{name}\n  place c at [0, 0, 0]\n}}')
    out = []
    for piece in built.pieces:
        vertices, faces = piece.body.shape.tessellate(0.1, 0.3)
        points = np.array([tuple(v) for v in vertices], float) @ piece.matrix[:3, :3].T + piece.matrix[:3, 3]
        out.append(_manifold(points, np.array(faces)))
    return tuple(out)


def shapes(type_name: str, spec: dict[str, Any]) -> tuple[manifold3d.Manifold, ...]:
    if not (found := _forma(type_name)):
        x, y, z = spec["size"]
        found = (manifold3d.Manifold.cube([x, y, z]).translate([-x / 2, -y / 2, 0]),)
    if socket := spec.get("socket"):
        return _pierced(type_name, found, tuple(socket), tuple(tuple(p["at"]) for p in spec["pins"].values()))
    return found


@lru_cache(maxsize=16)
def _pierced(name: str, body: tuple[manifold3d.Manifold, ...], socket: tuple[float, float, float], ats: tuple[tuple[float, ...], ...]) -> tuple[manifold3d.Manifold, ...]:
    """Con `socket` (ancho, fondo, hondo), cada pin es un hueco que baja desde su sitio: una pata cabe ahí y en ningún otro lado.
    Se restan aquí y no en `forma.forge` porque en una protoboard son cientos."""
    wide, deep, down = socket
    holes = manifold3d.Manifold.batch_boolean([manifold3d.Manifold.cube([wide, deep, down + 0.1]).translate([x - wide / 2, y - deep / 2, z - down]) for x, y, z in ats], manifold3d.OpType.Add)
    return tuple(solid_ - holes for solid_ in body)


def placed(data: Electronics, doc: Document) -> dict[str, list[manifold3d.Manifold]]:
    """Dónde está cada componente macizo que se dibuja. Sin `pose` no se dibuja: su forma es la propia pieza."""
    known, out = data.known, {}
    for cid, c in data.components.items():
        spec = known.get(c.type)
        if not spec or c.pose is None or not spec.get("solid", True):
            continue
        at = pose_matrix(c.pose)
        if c.part:
            if c.part not in doc.parts:
                continue
            at = pose_matrix(doc.parts[c.part].pose) @ at
        out[cid] = [m.transform(at[:3]) for m in shapes(c.type, spec)]
    return out


def _depth(a: list[manifold3d.Manifold], b: list[manifold3d.Manifold]) -> float:
    """Espesor medio (mm) de lo que comparten dos cuerpos; 0 si solo se tocan."""
    worst = 0.0
    for x in a:
        for y in b:
            p, q = np.array(x.bounding_box()), np.array(y.bounding_box())
            if (p[:3] >= q[3:]).any() or (q[:3] >= p[3:]).any():
                continue
            common = x ^ y
            volume, area = float(common.volume()), float(common.surface_area())
            if volume > SPECK_MM3 and area > 0:
                worst = max(worst, 2 * volume / area)
    return worst if worst > FLUSH_MM else 0.0


def _part(store: Any, doc: Document, pid: str) -> manifold3d.Manifold | None:
    found = solid(store, doc.parts[pid].geometry).manifold
    return None if found is None else found.transform(pose_matrix(doc.parts[pid].pose)[:3])


def clashes(data: Electronics, doc: Document, store: Any, only: set[str] | None = None) -> list[tuple[str, str, float]]:
    """(componente, con qué choca, mm) por cada solape. `only` limita la búsqueda a esos componentes."""
    bodies = placed(data, doc)
    others = {pid: body for pid, part in doc.parts.items() if part.visible and (body := _part(store, doc, pid)) is not None} if store else {}
    name = lambda cid: data.components[cid].name or data.known[data.components[cid].type]["name"]  # noqa: E731
    out, seen = [], set()
    for cid, body in bodies.items():
        if only is not None and cid not in only:
            continue
        seen.add(cid)
        for other, shape in bodies.items():
            if other not in seen and (depth := _depth(body, shape)):
                out.append((name(cid), name(other), depth))
        drives = data.components[cid].drives
        # Lo que el componente mueve va encajado en su eje: eso es el montaje, no un solape.
        driven = doc.joints[drives.joint].child if drives and drives.joint in doc.joints else None
        for pid, shape in others.items():
            if pid != driven and (depth := _depth(body, [shape])):
                out.append((name(cid), doc.parts[pid].name, depth))
    return out


def message(a: str, b: str, depth: float) -> str:
    return f"«{a}» y «{b}» ocupan el mismo sitio: se meten {depth:.2g} mm.".replace(".", ",", 1) if depth < 10 else f"«{a}» y «{b}» ocupan el mismo sitio: se meten {depth:.0f} mm."


def obstacles(data: Electronics, doc: Document, store: Any) -> list[Extra]:
    """Los componentes sueltos como cuerpos fijos de la física: las piezas chocan con ellos en vez de atravesarlos.
    Quedan fuera los que mueven una junta (su eje entra en lo que mueven) y los que ya empiezan metidos en una pieza."""
    bodies = placed(data, doc)
    parts = [body.hull() for pid in doc.parts if (body := _part(store, doc, pid)) is not None]
    out = []
    for cid, body in bodies.items():
        c = data.components[cid]
        hulls = [m.hull() for m in body]
        if c.part or c.drives or _depth(hulls, parts):
            continue
        points = [np.array(h.to_mesh().vert_properties, float)[:, :3].tolist() for h in hulls]
        out.append(Extra(f"{OBSTACLE}{cid}", c.name or data.known[c.type]["name"], [("hull", p, (0, 0, 0)) for p in points], (0, 0, 0), (0, 0, 0, 1)))
    return out
