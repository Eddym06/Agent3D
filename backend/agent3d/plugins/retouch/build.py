"""Ejecuta una receta paso a paso sobre una pieza, exacta (STEP) o de malla (STL, 3MF). Nada se guarda aquí: o sale entera o no sale."""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from typing import Any

import numpy as np
from build123d import Compound, Edge, Face, FontStyle, Location, Plane, Shape, Solid, Vector, Wire, draft
from manifold3d import Manifold, ManifoldError, Mesh
from nanocct.BOPAlgo import BOPAlgo_PaveFiller
from nanocct.BRepAlgoAPI import BRepAlgoAPI_Common, BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from nanocct.BRepBuilderAPI import BRepBuilderAPI_Transform
from nanocct.gp import gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf
from nanocct.NCollection import NCollection_List__TopoDS_Shape as ShapeList

from ...core.errors import A3DError
from ...core.geometry import MeshData, _face_table, tessellate
from ...core.models import Geometry
from ...core.words import mm
from ..importer.mesh_check import repair
from ..importer.mesh_regions import build as describe_mesh
from ..measure.edges import exact_edges
from . import recipe as r
from . import record, solid

SECONDS = 60
SCREWS = {"M2": (2.4, 4.3, 2.4), "M2.5": (2.9, 5.0, 2.9), "M3": (3.4, 6.5, 3.4), "M4": (4.5, 8.0, 4.4), "M5": (5.5, 10.0, 5.4), "M6": (6.6, 11.0, 6.4), "M8": (9.0, 15.0, 8.6), "M10": (11.0, 18.0, 10.6), "M12": (13.5, 20.0, 12.6)}
MODES = {"add": BRepAlgoAPI_Fuse, "cut": BRepAlgoAPI_Cut, "keep": BRepAlgoAPI_Common}
# Macho de roscar (paso grueso); tuerca hexagonal ISO 4032: entrecaras y alto; paso. Inserto térmico: agujero y hondura habituales.
TAP = {"M2": 1.6, "M2.5": 2.05, "M3": 2.5, "M4": 3.3, "M5": 4.2, "M6": 5.0, "M8": 6.8, "M10": 8.5, "M12": 10.2}
NUT = {"M2": (4, 1.6), "M2.5": (5, 2), "M3": (5.5, 2.4), "M4": (7, 3.2), "M5": (8, 4.7), "M6": (10, 5.2), "M8": (13, 6.8), "M10": (16, 8.4), "M12": (18, 10.8)}
INSERT = {"M2": (3.2, 4.0), "M2.5": (4.0, 5.7), "M3": (4.0, 5.7), "M4": (5.6, 8.1), "M5": (6.4, 9.5), "M6": (8.0, 12.7), "M8": (9.7, 12.7)}
PITCH = {"M2": 0.4, "M2.5": 0.45, "M3": 0.5, "M4": 0.7, "M5": 0.8, "M6": 1.0, "M8": 1.25, "M10": 1.5, "M12": 1.75}


def bad(code: str, message: str, hint: str | None = None, **details: Any) -> A3DError:
    return A3DError(code, message, status=422, hint=hint, details=details or None)


# --- Formas -----------------------------------------------------------------------------------------


def outline(points: list[tuple[float, ...]]) -> Face:
    """Cara plana en XY con el contorno dado. El tercer número de un punto redondea esa esquina."""
    p = np.array([q[:2] for q in points], float)
    if np.allclose(p[0], p[-1]):
        p, points = p[:-1], points[:-1]
    n = len(p)
    if n < 3 or min(np.linalg.norm(p - np.roll(p, 1, axis=0), axis=1)) < 1e-6:
        raise bad("outline_invalid", "El contorno repite un punto o tiene menos de tres.")
    for i in range(n):
        for j in range(i + 2, n):
            if (i, j) != (0, n - 1) and _cross(p[i], p[(i + 1) % n], p[j], p[(j + 1) % n]):
                raise bad("outline_crossed", "El contorno se cruza consigo mismo.", "Da los puntos en orden, recorriendo el borde.")
    starts, arcs = [], []
    for i in range(n):
        round_ = float(points[i][2]) if len(points[i]) > 2 else 0.0
        a, b = (p[i - 1] - p[i]), (p[(i + 1) % n] - p[i])
        la, lb = float(np.linalg.norm(a)), float(np.linalg.norm(b))
        a, b = a / la, b / lb
        half = math.acos(float(np.clip(a @ b, -1, 1))) / 2
        if round_ <= 0 or half > math.pi / 2 - 1e-6:
            starts.append((p[i], p[i]))
            arcs.append(None)
            continue
        back = round_ / math.tan(half)
        if back > la + 1e-9 or back > lb + 1e-9:
            raise bad("corner_big", f"El radio {mm(round_)} no cabe en la esquina {i + 1} del contorno.")
        way = (a + b) / np.linalg.norm(a + b)
        starts.append((p[i] + a * back, p[i] + b * back))
        arcs.append(p[i] + way * (round_ / math.sin(half) - round_))
    v = lambda q: Vector(float(q[0]), float(q[1]), 0)  # noqa: E731
    lines = []
    for i in range(n):
        if arcs[i] is not None:
            lines.append(Edge.make_three_point_arc(v(starts[i][0]), v(arcs[i]), v(starts[i][1])))
        a, b = starts[i][1], starts[(i + 1) % n][0]
        gap = float(np.linalg.norm(b - a))
        if gap > 1e-7:
            if (b - a) @ (p[(i + 1) % n] - p[i]) < 0:
                raise bad("corner_big", f"Los radios de las esquinas {i + 1} y {(i + 1) % n + 1} no caben juntos.")
            lines.append(Edge.make_line(v(a), v(b)))
    face = Face(Wire(lines))
    return face if face.normal_at().Z > 0 else -face


def _cross(a: np.ndarray, b: np.ndarray, c: np.ndarray, d: np.ndarray) -> bool:
    side = lambda p, q, x: (q[0] - p[0]) * (x[1] - p[1]) - (q[1] - p[1]) * (x[0] - p[0])  # noqa: E731
    return side(a, b, c) * side(a, b, d) < -1e-12 and side(c, d, a) * side(c, d, b) < -1e-12


def _polygon(sides: int, across: float) -> list[tuple[float, float]]:
    """Polígono por su medida entre caras (con lados impares, dos veces el radio interior)."""
    radius = across / 2 / math.cos(math.pi / sides)
    return [(radius * math.cos(2 * math.pi * (k + 0.5) / sides), radius * math.sin(2 * math.pi * (k + 0.5) / sides)) for k in range(sides)]


def _rect(x: float, y: float, radius: float = 0) -> list[tuple[float, ...]]:
    return [(-x / 2, -y / 2, radius), (x / 2, -y / 2, radius), (x / 2, y / 2, radius), (-x / 2, y / 2, radius)]


def _tube(path: list[np.ndarray], d: float, bend: float, hole: float | None) -> Shape:
    """Barra que sigue una línea quebrada, con las esquinas curvadas."""
    lines, last = [], path[0]
    for i in range(1, len(path)):
        end = path[i]
        if i + 1 < len(path):
            a, b = solid._u(path[i - 1] - end), solid._u(path[i + 1] - end)
            half = math.acos(float(np.clip(a @ b, -1, 1))) / 2
            if half < math.pi / 2 - 1e-6:
                if half < 1e-3:
                    raise bad("path_folds", "El recorrido vuelve sobre sí mismo.")
                back = bend / math.tan(half)
                if back > np.linalg.norm(end - last) + 1e-9 or back > np.linalg.norm(path[i + 1] - end) + 1e-9:
                    raise bad("bend_big", f"La curva de radio {mm(bend)} no cabe en el punto {i + 1} del recorrido.", "Baja `bend` o separa los puntos.")
                p, q = end + a * back, end + b * back
                if np.linalg.norm(p - last) > 1e-7:
                    lines.append(Edge.make_line(Vector(*last), Vector(*p)))
                lines.append(Edge.make_three_point_arc(Vector(*p), Vector(*(end + solid._u(a + b) * (bend / math.sin(half) - bend))), Vector(*q)))
                last = q
                continue
        if np.linalg.norm(end - last) > 1e-7:
            lines.append(Edge.make_line(Vector(*last), Vector(*end)))
        last = end
    wire = Wire(lines)
    start = Plane(origin=tuple(path[0]), z_dir=tuple(solid._u(path[1] - path[0])))
    ring = lambda x: Solid.sweep(Face(Wire(Edge.make_circle(x / 2, start))), wire)  # noqa: E731
    out: Shape | None = ring(d)
    if hole:
        out = solid.cut(ring(d), ring(hole))
    if not solid._ok(out):
        raise bad("shape_failed", "Ese recorrido no da un sólido sano.", "Usa una curva más amplia que medio diámetro.")
    return out  # type: ignore[return-value]


def _solid(s: r.Solid, high: float, inward: bool) -> Shape:
    """La forma en su sitio local: base en z=0, crece hacia +z, o hacia −z si entra."""
    k = -1.0 if inward else 1.0

    def raised(face: Any) -> Shape:
        faces = face.faces()
        out = [Solid.extrude(f, Vector(0, 0, k * high)) for f in faces]
        return out[0] if len(out) == 1 else Compound(children=out)

    def spun(points: list[tuple[float, ...]], angle: float) -> Shape:
        flat = outline([(q[0], k * q[1], *q[2:]) for q in points])
        if min(q[0] for q in points) < -1e-9:
            raise bad("outline_invalid", "En «revolve» el radio no puede ser negativo.")
        up = flat.moved(Plane((0, 0, 0), x_dir=(1, 0, 0), z_dir=(0, -1, 0)).location)
        from build123d import Axis

        return Solid.revolve(up, angle, Axis.Z)

    if s.shape == "box":
        return raised(outline(_rect(*s.size, s.r or 0)))  # type: ignore[misc]
    if s.shape == "cylinder":
        return Solid.make_cylinder(s.d / 2, high, Plane((0, 0, -high if inward else 0)))  # type: ignore[operator]
    if s.shape == "cone":
        if abs(s.d - s.d2) < 1e-9:  # type: ignore[operator]
            return Solid.make_cylinder(s.d / 2, high, Plane((0, 0, -high if inward else 0)))  # type: ignore[operator]
        return Solid.make_cone(s.d / 2, s.d2 / 2, high, Plane((0, 0, 0), x_dir=(1, 0, 0), z_dir=(0, 0, k)))  # type: ignore[operator]
    if s.shape == "sphere":
        return Solid.make_sphere(s.d / 2, angle1=-90, angle2=90, angle3=360)  # type: ignore[operator]
    if s.shape == "prism":
        return raised(outline(_polygon(s.sides, s.across)))  # type: ignore[arg-type]
    if s.shape == "slot":
        if s.length < s.width - 1e-9:  # type: ignore[operator]
            raise bad("slot_short", "En una ranura `length` es el largo total: no puede ser menor que `width`.")
        if s.length - s.width < 1e-6:  # type: ignore[operator]
            return Solid.make_cylinder(s.width / 2, high, Plane((0, 0, -high if inward else 0)))  # type: ignore[operator]
        return raised(outline(_rect(s.length, s.width, s.width / 2)))  # type: ignore[arg-type,operator]
    if s.shape == "profile":
        return raised(outline(s.points))  # type: ignore[arg-type]
    if s.shape == "revolve":
        return spun(s.points, s.angle or 360)  # type: ignore[arg-type]
    if s.shape == "loft":
        top = outline(s.points2).moved(Location((0, 0, k * high)))  # type: ignore[arg-type]
        return Solid.loft([outline(s.points).outer_wire(), top.outer_wire()], True)  # type: ignore[arg-type]
    font = s.font or "Arial"
    capital = Compound.make_text("H", 10, font=font, font_style=FontStyle.BOLD).bounding_box().size.Y or 10  # `size` es el alto de una mayúscula, no el cuerpo de la letra
    text = Compound.make_text(s.text, s.size * 10 / capital, font=font, font_style=FontStyle.BOLD)  # type: ignore[arg-type,operator]
    if not text.faces():
        raise bad("text_empty", "Ese texto no tiene ningún trazo que dibujar.")
    drawn = text.bounding_box()
    return raised(text.moved(Location((-(drawn.min.X + drawn.max.X) / 2, -(drawn.min.Y + drawn.max.Y) / 2, 0))))  # Centrado por lo que se ve


def _moved(shape: Shape, t: gp_Trsf) -> Shape:
    return Shape.cast(BRepBuilderAPI_Transform(shape.wrapped, t, True).Shape())


def _place(shape: Shape, m: np.ndarray) -> Shape:
    return shape.moved(Plane(origin=tuple(m[:3, 3]), x_dir=tuple(m[:3, 0]), z_dir=tuple(m[:3, 2])).location)


def _mirror(at: np.ndarray, normal: np.ndarray) -> gp_Trsf:
    t = gp_Trsf()
    t.SetMirror(gp_Ax2(gp_Pnt(*map(float, at)), gp_Dir(*map(float, normal))))
    return t


def _boolean(op: str, shape: Any, tools: list[Any], fuzzy: float) -> Shape | None:
    try:
        args, others = ShapeList(), ShapeList()
        args.Append(shape.wrapped)
        for t in tools:
            others.Append(t.wrapped)
        job = MODES[op]()
        job.SetArguments(args)
        job.SetTools(others)
        job.SetRunParallel(True)  # Reparte el trabajo por dentro; el resultado es el mismo, cara por cara
        if fuzzy:
            job.SetFuzzyValue(fuzzy)
        job.Build()
        return Shape.cast(job.Shape()) if job.IsDone() and not job.HasErrors() else None
    except Exception:
        return None


def _made(job: Any) -> Shape | None:
    return Shape.cast(job.Shape()) if job is not None else None


def crossed(shape: Any, tools: list[Any], fuzzy: float) -> Callable[[str], Any] | None:
    """El cruce de dos formas, hecho una vez. Lo que devuelve da el trabajo de cada operación (`add`, `cut`, `keep`) sobre ese mismo cruce:
    buscarlo es buena parte de lo que cuesta, y comprobar un volumen por dos caminos pide dos operaciones."""
    whole, args, others = ShapeList(), ShapeList(), ShapeList()
    args.Append(shape.wrapped)
    whole.Append(shape.wrapped)
    for t in tools:
        others.Append(t.wrapped)
        whole.Append(t.wrapped)
    filler = BOPAlgo_PaveFiller()
    filler.SetArguments(whole)
    filler.SetRunParallel(True)
    if fuzzy:
        filler.SetFuzzyValue(fuzzy)
    filler.Perform()
    if filler.HasErrors():
        return None

    def run(op: str, history: bool = True) -> Any:
        job = MODES[op](filler)
        job.SetArguments(args)
        job.SetTools(others)
        job.SetRunParallel(True)
        job.SetToFillHistory(history)
        if fuzzy:
            job.SetFuzzyValue(fuzzy)
        job.Build()
        return job if job.IsDone() and not job.HasErrors() else None

    return run


# --- Cuerpos ----------------------------------------------------------------------------------------


class Exact:
    """Pieza de STEP."""

    def __init__(self, shape: Shape | None) -> None:
        self.shape = shape
        self._meta: Geometry | None = None

    def set(self, shape: Shape) -> None:
        self.shape, self._meta = shape, None

    @property
    def meta(self) -> Geometry:
        if self._meta is None:
            s = self.shape
            box = s.bounding_box()  # type: ignore[union-attr]
            self._meta = Geometry(id="g_receta", name="", bbox_min=tuple(box.min), bbox_max=tuple(box.max), volume=self.volume, area=0, center_of_mass=(0, 0, 0), solids=1, faces=_face_table(s, None))  # type: ignore[arg-type]
        return self._meta

    @property
    def volume(self) -> float:
        return solid.volume(self.shape) if self.shape is not None else 0.0

    @property
    def pieces(self) -> int:
        return len(self.shape.solids()) if self.shape is not None else 0

    def box(self) -> tuple[np.ndarray, np.ndarray]:
        b = self.shape.bounding_box()  # type: ignore[union-attr]
        return np.array(tuple(b.min)), np.array(tuple(b.max))

    def combine(self, op: str, tools: list[Any]) -> None:
        if self.shape is None:
            first, tools = tools[0], tools[1:]
            self.set(first)
            if not tools:
                return
        # El núcleo geométrico puede dar un sólido sano con el volumen mal. Se calcula por dos caminos y, si no cuadran, se repite con más tolerancia o se niega.
        had, close = self.volume, 1e-4
        for fuzzy in (0.0, 1e-4, 1e-3):
            whole = tools[0] if len(tools) == 1 else _boolean("add", tools[0], tools[1:], fuzzy)
            common = (run := lambda what, whole=whole, cross=crossed(self.shape, [whole], fuzzy): _made(cross and cross(what)))("keep") if whole is not None else None
            if whole is None or common is None:
                continue
            both, extra = solid.volume(common), solid.volume(whole)
            if op == "keep":
                out, other = common, run("cut")
                fine = other is not None and abs(solid.volume(other) + both - had) < close * had
            else:
                out = run(op)
                fine = out is not None and abs(solid.volume(out) - (had + extra - both if op == "add" else had - both)) < close * (had + extra)
            if fine and not out.solids():  # type: ignore[union-attr]
                raise bad("nothing_left", "No quedaría nada de la pieza.")
            if fine and solid._ok(out := solid._tidy(out)):
                self.set(out)  # type: ignore[arg-type]
                return
        raise solid._failed("No se pudo hacer esa operación con un resultado fiable.", "Mueve la forma unas centésimas: suele pasar cuando las superficies solo se tocan por una línea.")

    def ray(self, p: np.ndarray, d: np.ndarray) -> list[float]:
        return solid.crossings(self.shape, p, d)  # type: ignore[arg-type]

    def inside(self, p: np.ndarray) -> bool:
        return solid.inside(self.shape, p)  # type: ignore[arg-type]

    def move(self, t: gp_Trsf) -> None:
        self.set(_moved(self.shape, t))  # type: ignore[arg-type]

    def scale(self, at: np.ndarray, by: float) -> None:
        t = gp_Trsf()
        t.SetScale(gp_Pnt(*map(float, at)), by)
        self.move(t)

    def copy(self) -> Any:
        return self.shape

    def result(self, store: Any, name: str) -> Geometry:
        shape = self.shape
        if shape.wrapped.ShapeType().name == "TopAbs_COMPOUND" and len(shape.solids()) == 1:  # type: ignore[union-attr]
            shape = shape.solids()[0]  # type: ignore[union-attr]
        return store.add(shape, name)


class Mold:
    """Pieza de malla. Suma y resta igual que la exacta, pero sus superficies son triángulos."""

    def __init__(self, mesh: MeshData, name: str) -> None:
        body = to_manifold(mesh)
        if body is None:
            raise A3DError("mesh_open", f"«{name}» no es un sólido cerrado: tiene huecos o paredes que se cruzan.", status=422, hint="Repárala en el programa de origen o importa la pieza en STEP. mesh.info dice qué le pasa.")
        self.body = body

    @property
    def volume(self) -> float:
        return float(self.body.volume())

    @property
    def pieces(self) -> int:
        return sum(1 for x in self.body.decompose() if x.volume() > 1e-6)

    def box(self) -> tuple[np.ndarray, np.ndarray]:
        b = np.array(self.body.bounding_box(), float)
        return b[:3], b[3:]

    def combine(self, op: str, tools: list[Any]) -> None:
        solids = [t if isinstance(t, Manifold) else to_manifold(tessellate(t, _face_table(t, None), "fine")) for t in tools]
        if any(t is None for t in solids):
            raise bad("shape_failed", "Esa forma no se pudo convertir en malla cerrada.")
        whole = solids[0]
        for t in solids[1:]:
            whole = whole + t  # type: ignore[operator]
        self.keep(self.body + whole if op == "add" else self.body - whole if op == "cut" else self.body ^ whole)  # type: ignore[operator]

    def keep(self, body: Manifold) -> None:
        if body.is_empty() or body.volume() < 1e-6:
            raise bad("nothing_left", "No quedaría nada de la pieza.")
        self.body = body

    def ray(self, p: np.ndarray, d: np.ndarray) -> list[float]:
        m = self.body.to_mesh()
        v = np.asarray(m.vert_properties, float)[:, :3][np.asarray(m.tri_verts)]
        # La recta se aparta una millonésima de la pieza para no caer justo en una arista.
        side = solid._u(np.cross(d, (0.36, 0.48, 0.8)))
        p = p + (side + 0.7 * np.cross(d, side)) * 1e-6 * float(np.linalg.norm(np.subtract(*self.box())))
        e1, e2 = v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]
        h = np.cross(d, e2)
        a = np.einsum("ij,ij->i", e1, h)
        ok = np.abs(a) > 1e-14
        with np.errstate(divide="ignore", invalid="ignore"):
            s = p - v[:, 0]
            u = np.einsum("ij,ij->i", s, h) / a
            q = np.cross(s, e1)
            w = (q @ d) / a
            t = np.einsum("ij,ij->i", e2, q) / a
            found = np.sort(t[ok & (u >= 0) & (w >= 0) & (u + w <= 1)])
        out: list[float] = []
        for x in found:
            if not out or x - out[-1] > solid.NEAR:
                out.append(float(x))
        return out

    def inside(self, p: np.ndarray) -> bool:
        return sum(t > 0 for t in self.ray(p, np.array([0.267, 0.535, 0.802]))) % 2 == 1

    def move(self, t: gp_Trsf) -> None:
        self.keep(self.body.transform(np.array([[t.Value(i, j) for j in range(1, 5)] for i in range(1, 4)])))

    def scale(self, at: np.ndarray, by: float) -> None:
        self.keep(self.body.translate(tuple(-at)).scale((by, by, by)).translate(tuple(at)))

    def copy(self) -> Any:
        return self.body

    def result(self, store: Any, name: str) -> Geometry:
        m = self.body.to_mesh()
        v, f, _, report = repair(np.asarray(m.vert_properties, float)[:, :3], np.asarray(m.tri_verts, np.int64))
        mesh, faces = describe_mesh(v, f)
        return store.add_mesh(mesh, name, faces=faces, closed=report.closed)


def halves(mesh: MeshData, name: str, at: np.ndarray, normal: np.ndarray) -> tuple[Mold, Mold]:
    """Una malla cortada en dos: la primera mitad, hacia donde mira `normal`."""
    a, b = Mold(mesh, name), Mold(mesh, name)
    up, down = a.body.split_by_plane(tuple(normal), float(normal @ at))
    if up.is_empty() or down.is_empty() or min(up.volume(), down.volume()) < 1e-6:
        raise bad("split_misses", "Ese plano no corta la pieza.", "Da un punto que quede dentro de la pieza.")
    a.keep(up)
    b.keep(down)
    return a, b


def to_manifold(mesh: MeshData) -> Manifold | None:
    p = mesh.positions.astype(np.float64)
    step = max(float(np.ptp(p, axis=0).max()) * 1e-6, 1e-6)
    _, first, inverse = np.unique(np.round(p / step).astype(np.int64), axis=0, return_index=True, return_inverse=True)
    tri = inverse.reshape(-1)[mesh.triangles.astype(np.int64)]
    tri = tri[(tri[:, 0] != tri[:, 1]) & (tri[:, 1] != tri[:, 2]) & (tri[:, 0] != tri[:, 2])]
    try:
        body = Manifold(Mesh(p[first].astype(np.float32), tri.astype(np.uint32)))
        return body if not body.is_empty() and body.volume() > 0 else None
    except ManifoldError:
        return None


# --- La receta --------------------------------------------------------------------------------------


class Run:
    """`frame` lleva del mundo a los ejes de la pieza. `spots` y `snaps` dicen dónde estaban las caras y aristas nombradas por id, para
    repetir la receta en otra versión. `other` da la forma de otra pieza ya colocada en los ejes de esta."""

    def __init__(self, body: Exact | Mold, frame: np.ndarray, spots: dict[str, Any], snaps: dict[str, Any], other: Callable[[str], Any]) -> None:
        self.body, self.frame, self.spots, self.snaps, self.other = body, frame, spots, snaps, other
        self.before: Geometry | Any = None
        self.notes: list[str] = []
        self.fresh: list[Any] = []

    # Del mundo a la pieza
    def p(self, q: Any) -> np.ndarray:
        return (self.frame @ [*map(float, q), 1.0])[:3]

    def d(self, q: Any) -> np.ndarray:
        return solid._u(self.frame[:3, :3] @ np.asarray(q, float))

    def middle(self) -> np.ndarray:
        lo, hi = self.body.box()
        return (lo + hi) / 2

    def exact(self, what: str) -> Exact:
        if isinstance(self.body, Mold):
            raise bad("step_only", f"«{what}» necesita superficies exactas y esta pieza es una malla.", "En un STL valen add, cut, keep, hole, slice, scale y mirror.")
        return self.body

    def face(self, ref: r.Ref) -> int:
        body = self.exact("face")
        g = body.meta
        if isinstance(ref, str):
            if ref not in self.spots:
                raise A3DError("face_not_found", f"La pieza no tiene la cara {ref}.", status=404, hint="Los ids son los de la pieza antes de la receta. Lo que crean los pasos se señala con un punto [x,y,z] sobre ello.")
            i = next((k for k, f in enumerate(g.faces) if f.id == ref), None)
            i = record.find(g, self.spots[ref]) if i is None else i
            if i is None:
                raise bad("face_missing", f"La cara {ref} ya no está o ha cambiado mucho en un paso anterior.", "Señálala con un punto [x,y,z] sobre ella.")
            return i
        q = Vector(*self.p(ref))
        gaps = [f.distance_to(q) for f in body.shape.faces()]  # type: ignore[union-attr]
        near = int(np.argmin(gaps))
        if gaps[near] > 0.05:
            raise bad("point_off", f"El punto {list(ref)} no está sobre ninguna cara: la más cercana queda a {mm(gaps[near])} mm.")
        if sum(x < 1e-4 for x in gaps) > 1:
            raise bad("point_shared", f"El punto {list(ref)} cae en el borde entre dos caras.", "Da uno que quede dentro de la cara.")
        return near

    def edge_table(self) -> list[Any]:
        body = self.exact("edges")
        lo, hi = body.box()
        return exact_edges(body.shape, float(max(hi - lo)))  # type: ignore[arg-type]

    def edge(self, table: list[Any], ref: r.Ref) -> Any:
        if isinstance(ref, str):
            if ref not in self.snaps:
                raise A3DError("edge_not_found", f"La pieza no tiene la arista {ref}.", status=404, hint="Los ids son los de la pieza antes de la receta, de measure.entities.")
            snap = self.snaps[ref]
            near = sorted(((float(np.linalg.norm(e.mid - np.array(snap["mid"]))) + abs(e.length - snap["length"]), i) for i, e in enumerate(table) if e.kind == snap["kind"]))
            if not near or near[0][0] > 0.05 + 0.1 * snap["length"]:
                raise bad("edge_missing", f"La arista {ref} ya no está en su sitio.", "Señálala con un punto [x,y,z] sobre ella.")
            return table[near[0][1]]
        q = Vector(*self.p(ref))
        gaps = [Edge(e.shape).distance_to(q) for e in table]
        i = int(np.argmin(gaps))
        if gaps[i] > 0.05:
            raise bad("point_off", f"El punto {list(ref)} no está sobre ninguna arista: la más cercana queda a {mm(gaps[i])} mm.")
        return table[i]

    # Sitio
    def seat(self, s: r.Placed) -> tuple[np.ndarray, bool]:
        """Matriz de la forma en los ejes de la pieza, y si se apoya en una cara. Mirando la cara de frente, x va a la derecha e y hacia arriba."""
        turn = np.linalg.inv(self.frame)[:3, :3]
        at = self.p(s.at) if s.at is not None else None
        if s.on is not None:
            n, c = self._flat(s.on)
            at = c if at is None else at - n * float((at - c) @ n)
        else:
            n = self.d(s.dir or (0, 0, 1))
        w = turn @ n  # En el mundo, para que «derecha» y «arriba» sean las de quien mira.
        x = np.array([1.0, 0, 0]) if abs(w[2]) > 0.999 else solid._u(np.cross((0, 0, 1), w))
        x = solid._u(x - w * float(x @ w))
        y = np.cross(w, x)
        a = math.radians(s.turn)
        m = np.eye(4)
        m[:3, 0] = turn.T @ (x * math.cos(a) + y * math.sin(a))
        m[:3, 2] = n
        m[:3, 1] = np.cross(m[:3, 2], m[:3, 0])
        m[:3, 3] = at
        return m, s.on is not None

    def _flat(self, ref: r.Ref) -> tuple[np.ndarray, np.ndarray]:
        if isinstance(self.body, Mold):
            if isinstance(ref, str):
                if ref not in self.spots:
                    raise A3DError("face_not_found", f"La pieza no tiene la cara {ref}.", status=404)
                f = self.spots[ref]
                if f["kind"] != "plane" or not f["normal"]:
                    raise bad("not_flat", "Esa cara no es plana.", "Da `at` y `dir` en lugar de `on`.")
                return np.array(f["normal"], float), np.array(f["center"], float)
            raise bad("step_only", "En un STL `on` va con el id de la cara, no con un punto.", "O usa `at` y `dir`.")
        f = self.body.meta.faces[self.face(ref)]
        if f.kind != "plane" or f.normal is None:
            raise bad("not_flat", "Esa cara no es plana.", "Da `at` y `dir` en lugar de `on`.")
        return np.array(f.normal), np.array(f.center)

    def copies(self, tools: list[Any], repeats: list[Any]) -> list[Any]:
        for x in repeats:
            moves = []
            if isinstance(x, r.Line):
                step = self.frame[:3, :3] @ np.array(x.line, float)
                for k in range(1, x.count):
                    t = gp_Trsf()
                    from nanocct.gp import gp_Vec

                    t.SetTranslation(gp_Vec(*map(float, step * k)))
                    moves.append(t)
            elif isinstance(x, r.Circle):
                from nanocct.gp import gp_Ax1

                axis = gp_Ax1(gp_Pnt(*map(float, self.p(x.circle))), gp_Dir(*map(float, self.d(x.axis))))
                each = x.angle / (x.count if abs(abs(x.angle) - 360) < 1e-9 else x.count - 1)
                for k in range(1, x.count):
                    t = gp_Trsf()
                    t.SetRotation(axis, math.radians(each * k))
                    moves.append(t)
            else:
                moves.append(_mirror(self.p(x.at) if x.at is not None else self.middle(), self.d(x.mirror)))
            if len(tools) * (len(moves) + 1) > r.MAX_COPIES:
                raise bad("too_many", f"Son {len(tools) * (len(moves) + 1)} copias: el máximo es {r.MAX_COPIES}.")
            tools = [*tools, *(_moved(s, t) if isinstance(s, Shape) else _turned(s, t) for t in moves for s in tools)]
        return tools

    # Pasos
    def step(self, s: Any) -> str:
        return getattr(self, "_" + {"add": "solid", "cut": "solid", "keep": "solid", "round": "soften", "chamfer": "soften", "mirror": "flip"}.get(s.op, s.op))(s)

    def _solid(self, s: r.Solid) -> str:
        if s.shape == "part":
            tool, name = self.other(s.part)  # type: ignore[arg-type]
            if s.gap:
                if not isinstance(tool, Shape):
                    raise bad("step_only", "La holgura solo se puede calcular alrededor de una pieza de STEP.")
                grown = [x.offset_3d(None, s.gap) for x in tool.solids()]
                tool = grown[0] if len(grown) == 1 else Compound(children=grown)
            if isinstance(tool, Manifold) and isinstance(self.body, Exact):
                raise bad("step_only", f"«{name}» es una malla y no se puede combinar con una pieza de STEP.")
            text = f"«{name}»" + (f" con {mm(s.gap)} mm de holgura" if s.gap else "")
        elif s.shape == "tube":
            tool = _tube([self.p(q) for q in s.path], s.d, s.bend or s.d, s.hole)  # type: ignore[union-attr,arg-type,operator]
            text = f"{'tubo' if s.hole else 'barra'} de Ø{mm(s.d)}"  # type: ignore[arg-type]
        else:
            m, on = self.seat(s)
            inward = s.op == "cut" and on
            high = s.h
            if high is None and s.shape != "sphere":
                lo, hi = self.body.box()
                high = float(np.linalg.norm(hi - lo) + np.linalg.norm(m[:3, 3] - (lo + hi) / 2)) + 1
            try:
                shape = _solid(s, high or 0, inward)
            except A3DError:
                raise
            except Exception as exc:
                raise bad("shape_failed", "Esa forma no da un sólido sano.", "Revisa las medidas y el orden de los puntos.") from exc
            if not solid._ok(shape):
                raise bad("shape_failed", "Esa forma no da un sólido sano.", "Revisa las medidas y el orden de los puntos.")
            tool = _place(shape, m)
            size = {"box": lambda: " × ".join(mm(x) for x in s.size), "cylinder": lambda: f"Ø{mm(s.d)}", "cone": lambda: f"Ø{mm(s.d)} a Ø{mm(s.d2)}", "sphere": lambda: f"Ø{mm(s.d)}", "prism": lambda: f"de {s.sides} lados, {mm(s.across)} entre caras",  # type: ignore[union-attr,arg-type]
                    "slot": lambda: f"{mm(s.length)} × {mm(s.width)}", "text": lambda: f"«{s.text}»"}.get(s.shape, lambda: "")()  # type: ignore[arg-type]
            kind = {"box": "caja", "cylinder": "cilindro", "cone": "cono", "sphere": "esfera", "prism": "prisma", "slot": "ranura", "profile": "perfil", "revolve": "pieza torneada", "loft": "transición", "text": "texto"}[s.shape]
            text = f"{kind} {size}".strip() + ("" if s.shape in ("sphere", "revolve") else f", {'hondura' if inward else 'alto'} {mm(s.h)}" if s.h else ", de lado a lado")
        tools = self.copies([tool], s.repeats)
        had = self.body.volume
        self.body.combine(s.op, tools)
        if s.op == "cut" and s.h and s.shape != "part" and len(tools) == 1:  # Con hondura pedida, lo que cae fuera suele ser un giro o un sitio equivocado.
            whole = solid.volume(tools[0])
            if (inside := (had - self.body.volume) / whole) < 0.98:
                self.notes.append(f"Restar {text}: solo el {math.floor(100 * inside)} % de la forma cae dentro de la pieza. Si no lo querías así, revisa `at`, `turn` y la hondura.")
        many = f" ({len(tools)} veces)" if len(tools) > 1 else ""
        return f"{ {'add': 'Añadir', 'cut': 'Restar', 'keep': 'Dejar solo'}[s.op]} {text}{many}"

    def _hole(self, s: r.Hole) -> str:
        m, on = self.seat(s)
        at, into = m[:3, 3], -m[:3, 2] if on else m[:3, 2]

        size, depth, seat = s.d or SCREWS[s.screw or "M3"][0], s.depth, None
        what = f"Ø{mm(size)}"
        if s.screw:
            nominal = float(s.screw[1:])
            what = f"para {s.screw}"
            if s.kind == "tap":
                size, what = TAP[s.screw], f"para roscar {s.screw}"
            elif s.kind == "insert":
                if s.screw not in INSERT:
                    raise bad("no_insert", f"No tengo medida de inserto para {s.screw}.", f"Hay de {', '.join(INSERT)}. Con otro, usa `d` y `depth` de su ficha.")
                size, deep = INSERT[s.screw]
                depth, what = depth or deep + 1, f"para inserto {s.screw}"
                self.notes.append(f"Medida habitual de un inserto térmico {s.screw} (Ø{mm(size)}): comprueba la ficha del tuyo.")
            elif s.head == "counterbore":
                seat = ("counterbore", SCREWS[s.screw][1], SCREWS[s.screw][2])
            elif s.head == "countersink":
                seat = ("countersink", round(2.24 * nominal + size - nominal, 2), 90.0)
        tools, _, _ = solid.drill(self.body.ray(at, into), self.body.inside(at + into * 1e-2), at, into, size, depth, seat)
        if s.kind == "nut" and s.screw:
            across, high = NUT[s.screw]
            pocket = Solid.extrude(outline(_polygon(6, across + 0.3)), Vector(0, 0, high + 0.3))
            q = m.copy()
            q[:3, 2], q[:3, 1] = into, np.cross(into, m[:3, 0])
            tools.append(_place(pocket, q))
            what = f"para {s.screw} con hueco de tuerca"
        tools = self.copies(tools, s.repeats)
        count = max(1, math.prod(2 if isinstance(x, r.Mirror) else x.count for x in s.repeats))
        self.body.combine("cut", tools)
        return f"Agujero {what}" + (f", {mm(depth)} de hondo" if depth else "") + (f" ({count} veces)" if count > 1 else "")

    def _resize(self, s: r.Resize) -> str:
        body = self.exact("resize")
        i = self.face(s.face)
        if any(i in h.faces for h in solid.holes(body.shape, body.meta)):  # type: ignore[arg-type]
            out, old = solid.resize_hole(body.shape, body.meta, i, s.d)  # type: ignore[arg-type]
            what = "Agujero"
        else:
            out, old = solid.resize_shaft(body.shape, body.meta, i, s.d)  # type: ignore[arg-type]
            what = "Eje"
        body.set(out)
        return f"{what} de Ø{mm(old)} a Ø{mm(s.d)}"

    def _thread(self, s: r.Thread) -> str:
        body = self.exact("thread")
        i = self.face(s.face)
        g, shape = body.meta, body.shape
        inner = any(i in h.faces for h in solid.holes(shape, g))  # type: ignore[arg-type]
        if (s.screw is None) == (s.pitch is None):
            raise bad("one_size", "Da `screw` o `pitch`, uno de los dos.")
        wall = solid.hole_of(shape, g, i).segment(i) if inner else None  # type: ignore[arg-type]
        if inner and (wall is None or not wall.cylinder):
            raise A3DError("not_a_cylinder", "Elige la pared recta del agujero.", status=422)
        shaft = None if inner else solid.shaft_of(shape, g, i)  # type: ignore[arg-type]
        now = 2 * (wall.ra if wall else shaft.ra)  # type: ignore[union-attr]
        pitch = s.pitch or PITCH[s.screw]  # type: ignore[index]
        major = float(s.screw[1:]) if s.screw else (now + 1.0825 * pitch if inner else now)
        major += s.gap if inner else -s.gap
        if s.screw and abs(now - major) > max(1.5 * pitch, 0.6) + s.gap:
            raise bad("thread_mismatch", f"Ese {'agujero' if inner else 'eje'} mide Ø{mm(now)}: no es para {s.screw}.", "Cambia antes el diámetro con resize.")
        origin, axis = (solid.hole_of(shape, g, i).origin, solid.hole_of(shape, g, i).axis) if inner else (shaft.origin, shaft.axis)  # type: ignore[union-attr,arg-type]
        a, b = (wall.a, wall.b) if wall else (shaft.a, shaft.b)  # type: ignore[union-attr]
        body.set(solid.thread(shape, origin, axis, a, b, now, major, pitch, inner))  # type: ignore[arg-type]
        return f"Rosca {'interior' if inner else 'exterior'} de Ø{mm(major)} y paso {mm(pitch)}"

    def _remove(self, s: r.Remove) -> str:
        body = self.exact("remove")
        body.set(solid.remove(body.shape, body.meta, [self.face(f) for f in s.faces]))  # type: ignore[arg-type]
        return f"Quitar un detalle ({len(s.faces)} {'cara' if len(s.faces) == 1 else 'caras'})"

    def _soften(self, s: r.Soften) -> str:
        body = self.exact(s.op)
        table = self.edge_table()
        if s.all:
            chosen = table
        elif s.last:
            chosen = [e for e in table if e.id in {x.id for x in self.fresh}]
            if not chosen:
                raise bad("nothing_new", "El paso anterior no creó aristas.", "Usa `edges` con puntos sobre ellas.")
        elif s.edges:
            chosen = [self.edge(table, e) for e in s.edges]
        else:
            faces = body.shape.faces()  # type: ignore[union-attr]
            picked = [faces[self.face(f)] for f in s.faces]
            sides = [[e.wrapped for e in (f.outer_wire() if len(picked) == 1 else f).edges()] for f in picked]
            chosen = [e for e in table if sum(any(e.shape.IsSame(x) for x in side) for side in sides) >= (1 if len(sides) == 1 else 2)]
            if not chosen:
                raise bad("no_shared_edge", "Esas caras no comparten ninguna arista.")
        unique = list({id(e): e for e in chosen}.values())
        body.set(solid.soften(body.shape, [e.shape for e in unique], s.size, s.op == "chamfer", [e.id for e in unique]))  # type: ignore[arg-type]
        return f"{'Chaflán' if s.op == 'chamfer' else 'Redondeo'} de {mm(s.size)} en {len(unique)} {'arista' if len(unique) == 1 else 'aristas'}"

    def _move_face(self, s: r.MoveFace) -> str:
        body = self.exact("move_face")
        i = self.face(s.face)
        if body.meta.faces[i].kind != "plane":
            raise bad("not_flat", "Solo se pueden mover caras planas.", "Para un diámetro usa resize.")
        if abs(s.by) < 1e-6:
            raise bad("nothing_changes", "La distancia es cero.")
        body.set(solid.move_face(body.shape, i, s.by))  # type: ignore[arg-type]
        return f"Cara {'sacada' if s.by > 0 else 'metida'} {mm(abs(s.by))}"

    def _slice(self, s: r.Slice) -> str:
        at, n = self.p(s.at), self.d(s.dir)
        if isinstance(self.body, Mold):
            self.body.keep(self.body.body.trim_by_plane(tuple(-n), float(-(n @ at))))
        else:
            self.body.set(solid.split(self.body.shape, at, n)[1])  # type: ignore[arg-type]
        return "Recortar por un plano"

    def _hollow(self, s: r.Hollow) -> str:
        body = self.exact("hollow")
        faces = body.shape.faces()  # type: ignore[union-attr]
        body.set(solid.hollow(body.shape, [faces[self.face(f)] for f in s.open], s.wall))  # type: ignore[arg-type]
        if not s.open:
            self.notes.append("El hueco ha quedado cerrado por dentro: con resina o polvo no se podría vaciar.")
        return f"Vaciar con pared de {mm(s.wall)}"

    def _draft(self, s: r.Draft) -> str:
        body = self.exact("draft")
        faces = body.shape.faces()  # type: ignore[union-attr]
        try:
            out = draft([faces[self.face(f)] for f in s.faces], Plane(origin=tuple(self.p(s.at)), z_dir=tuple(self.d(s.dir))), s.angle)
        except A3DError:
            raise
        except Exception:
            out = None
        out = Shape.cast(out.wrapped) if out is not None and out.wrapped is not None else None
        if not solid._ok(out):
            raise solid._failed("No se pudieron inclinar esas caras.", "Elige paredes planas que crucen el plano de `at` y `dir`, o un ángulo menor.")
        body.set(out)  # type: ignore[arg-type]
        return f"Inclinar {len(s.faces)} {'cara' if len(s.faces) == 1 else 'caras'} {mm(s.angle)}°"

    def _scale(self, s: r.Scale) -> str:
        self.body.scale(self.p(s.at) if s.at is not None else self.middle(), s.by)
        self.notes.append("Al escalar cambian también los agujeros de los tornillos.")
        return f"Escalar × {mm(s.by)}"

    def _flip(self, s: r.Flip) -> str:
        t = _mirror(self.p(s.at) if s.at is not None else self.middle(), self.d(s.dir))
        old = self.body.copy()
        self.body.move(t)
        if s.both:
            self.body.combine("add", [old])
        return "Hacer simétrica" if s.both else "Reflejar en espejo"


def _turned(m: Manifold, t: gp_Trsf) -> Manifold:
    return m.transform(np.array([[t.Value(i, j) for j in range(1, 5)] for i in range(1, 4)]))


def run(job: Run, steps: list[Any]) -> list[dict[str, Any]]:
    """Hace los pasos en orden. Un fallo dice en cuál y no deja nada a medias."""
    out, start = [], time.monotonic()
    wants = [getattr(s, "last", False) for s in steps]
    for n, s in enumerate(steps, 1):
        before = job.body.volume
        old = {e.id for e in job.edge_table()} if isinstance(job.body, Exact) and job.body.shape is not None and n < len(steps) and wants[n] else set()
        try:
            text = job.step(s)
            if isinstance(job.body, Exact) and n < len(steps) and wants[n]:
                job.fresh = [e for e in job.edge_table() if e.id not in old]
        except A3DError as exc:
            hint = " ".join(x for x in (exc.hint, "No se ha cambiado nada.") if x)
            raise A3DError(exc.code, f"Paso {n} ({s.op}): {exc.message}", status=exc.status, hint=hint, details={**(exc.details if isinstance(exc.details, dict) else {}), "step": n}) from exc
        change = job.body.volume - before
        if s.op in ("add", "cut", "keep", "hole") and abs(change) < 1e-6:
            raise A3DError("nothing_changes", f"Paso {n} ({s.op}): esa forma no toca material, así que no cambia nada.", status=422, hint="Revisa `at`, `on` y `dir`: los puntos van en el mundo. No se ha cambiado nada.", details={"step": n})
        out.append({"n": n, "op": s.op, "text": text, "volume_change_mm3": round(change, 2)})
        if time.monotonic() - start > SECONDS:
            raise A3DError("too_slow", f"La receta lleva más de {SECONDS} s en el paso {n}.", status=422, hint="Divídela en varias, con menos copias en cada una. No se ha cambiado nada.")
    return out
