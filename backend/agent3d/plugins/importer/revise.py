"""Nueva versión de un STEP sobre el proyecto abierto: cambia las formas y conserva lo que se decidió sobre ellas.

Cada pieza del archivo nuevo se empareja con la que ya estaba (por ruta y nombre; después por producto y cercanía, o por forma
idéntica). La pieza conserva su id, y con él material, color, juntas, pasos, comentarios y estudios. Las caras a las que algo
apuntaba se buscan en la forma nueva; lo que no se puede asegurar se dice, no se adivina en silencio.
"""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Any

import numpy as np

from ...core.errors import A3DError
from ...core.models import Document, Face, Geometry, Group, Part
from ..motion.kinematics import inverse, matrix_pose, pose_matrix
from .matching import Leaf, Tree, _norm

SAME = 0.35  # coste máximo para dar dos caras por la misma, en fracción del tamaño de la pieza
OFF_AXIS = 0.05  # mm


def remember(doc: Document, leaves: list[Leaf], stem: str) -> None:
    """Guarda cómo se llamaba cada pieza en su archivo: el usuario o el JSON pueden renombrarla después."""
    old = doc.ext.get("importer", {})
    doc.ext["importer"] = {**old, "sources": {**{k: v for k, v in old.get("sources", {}).items() if k in doc.parts}, **{
        x.id: {"file": stem, "name": x.name, "product": x.product, "path": x.groups} for x in leaves}}}


def _candidates(doc: Document, leaves: list[Leaf], stem: str) -> dict[str, dict[str, Any]]:
    """Piezas que vinieron de este archivo, con el nombre que tenían en él."""
    known = {k: v for k, v in doc.ext.get("importer", {}).get("sources", {}).items() if k in doc.parts}
    if not known:  # Proyecto anterior a que se guardara el origen
        return {p.id: {"name": p.name, "product": doc.geometries[p.geometry].name, "path": []} for p in doc.parts.values()
                if doc.geometries[p.geometry].source == "brep"}
    files: dict[str, dict[str, Any]] = defaultdict(dict)
    for k, v in known.items():
        files[v["file"]][k] = v
    if stem in files:
        return files[stem]
    names = {_norm(x.name) for x in leaves}
    return max(files.values(), key=lambda f: sum(_norm(v["name"]) in names for v in f.values()))


def pair(doc: Document, leaves: list[Leaf], geometries: dict[int, Geometry], stem: str) -> tuple[dict[int, str], list[str]]:
    """(hoja -> pieza que ya estaba, piezas que ya no vienen en el archivo)."""
    old = _candidates(doc, leaves, stem)
    free, out = dict(old), {}
    at = {pid: np.array(doc.parts[pid].home.position) for pid in old}

    def take(key_old: Any, key_new: Any, near: bool) -> None:
        pool: dict[Any, list[str]] = defaultdict(list)
        for pid, v in free.items():
            for k in key_old(pid, v):
                pool[k].append(pid)
        for i, leaf in enumerate(leaves):
            if i in out:
                continue
            k = key_new(leaf)
            hits = [p for p in pool.get(k, []) if p in free] if k else []
            if not hits or (len(hits) > 1 and not near):
                continue
            here = np.array([row[3] for row in leaf.matrix[:3]])
            best = min(hits, key=lambda p: float(np.linalg.norm(at[p] - here)))
            out[i] = best
            del free[best]

    path = lambda groups, name: "/".join(map(_norm, [*groups, name]))  # noqa: E731
    take(lambda _, v: [path(v["path"], v["name"])], lambda x: path(x.groups, x.name), False)
    take(lambda _, v: [_norm(v["name"])], lambda x: _norm(x.name), False)
    take(lambda p, _: [_norm(doc.parts[p].name)], lambda x: _norm(x.name), False)
    take(lambda _, v: [_norm(v["product"])] if v["product"] else [], lambda x: _norm(x.product), True)
    take(lambda p, _: [doc.parts[p].geometry], lambda x: geometries[x.shape].id, True)
    return out, list(free)


def congruent(a: Geometry, b: Geometry) -> bool:
    """La misma forma aunque el archivo la escriba con otro origen o con otros decimales."""
    if a.id == b.id:
        return True
    if len(a.faces) != len(b.faces) or a.solids != b.solids or not np.allclose((a.volume, a.area), (b.volume, b.area), rtol=1e-5):
        return False
    key = lambda g: sorted((f.kind, round(f.radius or 0, 3), f.area) for f in g.faces)  # noqa: E731
    return all(x[:2] == y[:2] and math.isclose(x[2], y[2], rel_tol=1e-4, abs_tol=1e-4) for x, y in zip(key(a), key(b), strict=True))


def _in_place(a: Geometry, b: Geometry) -> bool:
    return np.allclose((*a.bbox_min, *a.bbox_max, *a.center_of_mass), (*b.bbox_min, *b.bbox_max, *b.center_of_mass), atol=2e-3)


def _face_places(geo: Geometry, pose: np.ndarray) -> np.ndarray:
    return np.array([f.center for f in geo.faces]) @ pose[:3, :3].T + pose[:3, 3]


def middle(center: Any, axis: Any, origin: Any) -> np.ndarray:
    """Centro de una cara para compararla. En una pared redonda completa el punto medio puede caer en cualquier lado: cuenta sobre todo su eje."""
    c = np.array(center, float)
    if not axis or not origin:
        return c
    o, d = np.array(origin, float), np.array(axis, float)
    on = o + d * float((c - o) @ d)
    return on + 0.1 * (c - on)


def match_faces(old: Geometry, new: Geometry) -> dict[str, str | None]:
    """Cara vieja -> la misma cara en la forma nueva; None si ya no hay ninguna que lo parezca."""
    if old.id == new.id:
        return {f.id: f.id for f in old.faces}
    present, out = {f.id for f in new.faces}, {}
    lo, hi = (np.array([g.bbox_min for g in (old, new)]), np.array([g.bbox_max for g in (old, new)]))
    span = np.maximum(hi - lo, 1e-6)
    size = float(np.linalg.norm(span[0]))

    def cost(a: Face, b: Face) -> float:
        if a.kind != b.kind:
            return math.inf
        if a.normal and b.normal and a.kind == "plane" and float(np.dot(a.normal, b.normal)) < 0.97:
            return math.inf
        if a.axis and b.axis and abs(float(np.dot(a.axis, b.axis))) < 0.97:
            return math.inf
        ca, cb = middle(a.center, a.axis, a.axis_origin), middle(b.center, b.axis, b.axis_origin)
        # La misma cara se queda en su sitio o en el mismo lugar relativo de una pieza que creció.
        gap = min(float(np.linalg.norm(ca - cb)) / size, float(np.linalg.norm((ca - lo[0]) / span[0] - (cb - lo[1]) / span[1])) / math.sqrt(3))
        return gap + abs(math.sqrt(max(a.area, 0)) - math.sqrt(max(b.area, 0))) / size + abs((a.radius or 0) - (b.radius or 0)) / size

    for f in old.faces:
        if f.id in present:
            out[f.id] = f.id
    used = set(out.values())
    rows = sorted((cost(a, b), a.id, b.id) for a in old.faces if a.id not in out for b in new.faces if b.id not in used)
    for c, a, b in rows:
        if c > SAME:
            break
        if a not in out and b not in used:
            out[a] = b
            used.add(b)
    return {f.id: out.get(f.id) for f in old.faces}


def _remap(value: Any, part: str | None, faces: dict[str, dict[str, str | None]], lost: set[tuple[str, str]], moved: set[tuple[str, str]]) -> Any:
    """Recorre datos cualesquiera y cambia `face`/`faces` según la pieza a la que pertenecen."""
    if isinstance(value, dict):
        here = value["part"] if isinstance(value.get("part"), str) else part
        table = faces.get(here or "")

        def swap(fid: str) -> str:
            if table is None or fid not in table:
                return fid
            new = table[fid]
            if new is None:
                lost.add((here or "", fid))
                return fid
            if new != fid:
                moved.add((here or "", fid))
            return new

        out = {}
        for k, v in value.items():
            if k == "face" and isinstance(v, str):
                out[k] = swap(v)
            elif k == "faces" and isinstance(v, list) and all(isinstance(x, str) for x in v):
                out[k] = [swap(x) for x in v]
            else:
                out[k] = _remap(v, here, faces, lost, moved)
        return out
    if isinstance(value, list):
        return [_remap(v, part, faces, lost, moved) for v in value]
    return value


def _coaxial(geo: Geometry, home: np.ndarray, origin: np.ndarray, axis: np.ndarray) -> float | None:
    """Distancia del eje de la junta al cilindro paralelo más cercano de la pieza, mm."""
    best = None
    for f in geo.faces:
        if f.kind != "cylinder" or not (f.axis and f.axis_origin):
            continue
        d, o = home[:3, :3] @ np.array(f.axis), home[:3, :3] @ np.array(f.axis_origin) + home[:3, 3]
        if abs(float(d @ axis)) < 0.9999:
            continue
        gap = float(np.linalg.norm(np.cross(o - origin, axis)))
        best = gap if best is None else min(best, gap)
    return best


def apply(doc: Document, tree: Tree, leaves: list[Leaf], geometries: dict[int, Geometry], stem: str, new_id: Any, pose_of: Any, drop_missing: bool) -> dict[str, Any]:
    from ..retouch.record import pending, revised  # retouch usa match_faces: se cargan en este orden

    found, missing = pair(doc, leaves, geometries, stem)
    if not found:
        raise A3DError("revise_no_match", "Ninguna pieza del archivo coincide con las del proyecto.",
                       hint="Comprueba que es otra versión del mismo diseño. Para sumar piezas usa mode=merge.")
    name = lambda pid: doc.parts[pid].name  # noqa: E731
    before = {pid: (doc.parts[pid].geometry, pose_matrix(doc.parts[pid].home)) for pid in found.values()}
    shift: dict[str, np.ndarray] = {}
    faces: dict[str, dict[str, str | None]] = {}
    updated, moved = [], []
    for i, pid in found.items():
        leaf, part = leaves[i], doc.parts[pid]
        leaf.id = pid
        geo, (old_geo, old_home) = geometries[leaf.shape], before[pid]
        home = pose_of(leaf.matrix)
        was = doc.geometries[old_geo]
        if revised(doc, pid, geo):
            geo = was  # En el archivo no cambió: se queda la retocada.
        same = congruent(was, geo)
        if same and _in_place(was, geo):
            geo = was  # No se toca: los resultados calculados con ella siguen valiendo.
        shift[pid] = pose_matrix(home) @ inverse(old_home)
        real = shift[pid]
        if same:  # Con otro origen u otros ejes en el archivo, lo que cuenta es si la pieza se movió en el mundo.
            there, here = _face_places(was, old_home), _face_places(geo, pose_matrix(home))
            step = here.mean(axis=0) - there.mean(axis=0)
            if all(np.linalg.norm(here - x - step, axis=1).min() < 2e-3 for x in there):
                real = np.eye(4)
                real[:3, 3] = step
        away = not np.allclose(shift[pid], np.eye(4), atol=1e-5)
        shift[pid] = real
        if away:
            part.pose = matrix_pose(pose_matrix(part.pose) @ inverse(old_home) @ pose_matrix(home))
            part.home = home
            if not np.allclose(real, np.eye(4), atol=2e-3):
                moved.append({"part": pid, "name": part.name, "moved_mm": round(float(np.linalg.norm(real[:3, 3])), 3)})
        if geo.id != old_geo:
            faces[pid] = match_faces(was, geo)
            doc.geometries[geo.id] = geo
            part.geometry = geo.id
            if same:
                continue
            updated.append({"part": pid, "name": part.name, "volume_before": round(was.volume, 2), "volume_after": round(geo.volume, 2),
                            "size_before": [round(b - a, 3) for a, b in zip(was.bbox_min, was.bbox_max, strict=True)],
                            "size_after": [round(b - a, 3) for a, b in zip(geo.bbox_min, geo.bbox_max, strict=True)]})

    # Piezas nuevas, en el grupo del mismo nombre si ya existe.
    added = []
    parents = {gid: (n, up) for gid, n, up in tree.groups}
    placed: dict[str, str] = {}

    def group(gid: str | None) -> str | None:
        if gid is None:
            return None
        if gid not in placed:
            n, up = parents[gid]
            above = group(up)
            same = next((g.id for g in doc.groups.values() if g.name == n and g.parent == above), None)
            if same is None:
                doc.groups[gid] = Group(id=gid, name=n, parent=above)
            placed[gid] = same or gid
        return placed[gid]

    taken = {_norm(p.name) for p in doc.parts.values()}
    for i, leaf in enumerate(leaves):
        if i in found:
            continue
        leaf.id, pose, geo = new_id("p"), pose_of(leaf.matrix), geometries[leaf.shape]
        label, n = leaf.name, 2
        while _norm(label) in taken:
            label, n = f"{leaf.name} ({n})", n + 1
        taken.add(_norm(label))
        doc.geometries[geo.id] = geo
        doc.parts[leaf.id] = Part(id=leaf.id, name=label, geometry=geo.id, parent=group(leaf.parent), pose=pose, home=pose.model_copy(), color=leaf.color)
        added.append({"part": leaf.id, "name": label})

    # Las juntas acompañan a sus piezas si las dos se movieron igual. Si no, o si el agujero ya no está en su eje, se avisa.
    check = []
    for j in doc.joints.values():
        ends = [p for p in (j.parent, j.child) if p]
        if not any(p in shift for p in ends):
            continue
        a, b = (shift.get(p, np.eye(4)) if p else np.eye(4) for p in (j.parent, j.child))
        origin, axis = np.array(j.origin), np.array(j.axis)
        was = {p: _coaxial(doc.geometries[before[p][0]], before[p][1], origin, axis) for p in ends if p in before} if j.type != "fixed" else {}
        if np.allclose(a, b, atol=2e-3):
            origin, axis = a[:3, :3] @ origin + a[:3, 3], a[:3, :3] @ axis
            j.origin, j.axis = tuple(origin.tolist()), tuple(axis.tolist())
            if j.axis2:
                j.axis2 = tuple((a[:3, :3] @ np.array(j.axis2)).tolist())
        elif j.type != "fixed":
            check.append({"joint": j.id, "name": j.name, "reason": "Sus dos piezas ya no guardan la misma posición entre sí."})
            continue
        for p, gap in was.items():
            if gap is None or gap > OFF_AXIS:
                continue
            now = _coaxial(doc.geometries[doc.parts[p].geometry], pose_matrix(doc.parts[p].home), origin, axis)
            if now is None or now > OFF_AXIS:
                check.append({"joint": j.id, "name": j.name, "reason": f"El eje ya no coincide con ningún cilindro de «{name(p)}»"
                              + (f": el más cercano está a {now:.2f} mm." if now is not None else ".")})
                break

    lost: set[tuple[str, str]] = set()
    swapped: set[tuple[str, str]] = set()
    doc.ext = {k: v if k == "importer" else _remap(v, None, faces, lost, swapped) for k, v in doc.ext.items()}
    for a in doc.annotations.values():
        x = a.anchor
        if x.part in faces and x.face in faces[x.part]:
            new = faces[x.part][x.face]
            if new is None:
                lost.add((x.part, x.face))
                x.face = None
            elif new != x.face:
                swapped.add((x.part, x.face))
                x.face = new

    gone = [{"part": p, "name": name(p), "joints": [j.name for j in doc.joints.values() if p in (j.parent, j.child)]} for p in missing]
    remember(doc, leaves, stem)
    if not drop_missing:  # Lo que se queda sigue siendo de este archivo: la próxima versión puede volver a traerlo.
        for p in missing:
            doc.ext["importer"]["sources"][p] = {"name": doc.parts[p].name, "product": "", "path": [], **doc.ext["importer"]["sources"].get(p, {}), "file": stem}
    return {"updated": updated, "moved": moved, "added": added, "missing": gone, "unchanged": len(found) - len({x["part"] for x in [*updated, *moved]}),
            "retouches_pending": [{"part": p, "name": name(p)} for p in pending(doc)], "suspect_joints": check, "faces_followed": len(swapped),
            "faces_lost": [{"part": p, "name": name(p), "face": f} for p, f in sorted(lost)]}


def keep_choices(doc: Document, known: set[str]) -> Any:
    """Para aplicar el JSON del archivo nuevo sin pisar lo que ya se decidió: devuelve cómo deshacer lo que toque de lo conocido."""
    parts = {p: doc.parts[p].model_copy(deep=True) for p in known}
    joints, steps = dict(doc.joints), list(doc.steps)

    def restore() -> int:
        for p, old in parts.items():
            now = doc.parts[p]
            now.material, now.density, now.color, now.name = old.material, old.density, old.color, old.name
        links = {(j.parent, j.child) for j in joints.values()}
        for jid in [k for k, j in doc.joints.items() if k not in joints and (j.parent, j.child) in links]:
            del doc.joints[jid]
        doc.drop_loose_couplings()
        if steps:
            doc.steps = steps
        return len(doc.joints) - len(joints)

    return restore
