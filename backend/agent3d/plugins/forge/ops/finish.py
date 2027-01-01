"""Lo que se hace sobre una pieza ya formada: bordes, vaciado, paredes inclinadas, roscas y planos."""

from __future__ import annotations

from typing import Any

import numpy as np
from build123d import Axis, Face, Location, Plane, Shape, Solid, Vector, Wire
from nanocct.BRepFilletAPI import BRepFilletAPI_MakeChamfer, BRepFilletAPI_MakeFillet
from nanocct.BRepOffsetAPI import BRepOffsetAPI_DraftAngle, BRepOffsetAPI_MakeThickSolid
from nanocct.gp import gp_Dir, gp_Pln, gp_Pnt
from nanocct.NCollection import NCollection_List__TopoDS_Shape as ShapeList

from ....core.errors import A3DError
from ...retouch import solid
from .. import bind as b
from ..body import Body, Root, _inner_point, adopt, center, combine, named, volume
from ..engine import Engine
from ..evaluate import Wrong
from ..registry import Field, op

BLOCK = "pie = add box [40, 30, 10] mm at [0, 0, 0]\n"
EDGES = [Field("size", "size", "Radio, o lado del chaflán", True, bare=True), Field("edges", "edges", "a.top & b.front (entre dos caras), a.top (todas las suyas) o all", True, bare=True),
         Field("convex", "flag", "Solo las que sobresalen"), Field("concave", "flag", "Solo los rincones"), Field("fitting", "flag", "Donde quepa: deja vivas las aristas que no lo admiten y dice cuáles")]


def _bevel_teeth(e: Engine, step: str, size: float, edges: list[Any]) -> list[Any]:
    """Los dientes de una rueda helicoidal no admiten el chaflán arista por arista: OpenCascade se queda minutos en sus flancos. Se les quita la esquina de
    la punta torneándola a 45°, que es como se hace en un taller. Devuelve las aristas que quedan por achaflanar."""
    for gear in e.out.gears:
        if gear.kind != "wheel" or abs(gear.helix) < 1e-9:
            continue
        tip, root = gear.module * (gear.teeth / 2 + 1 + gear.shift), gear.module * (gear.teeth / 2 - 1.25 + gear.shift)
        for raw in gear.frames:
            frame = np.array(raw, float).reshape(4, 4)
            back = np.linalg.inv(frame)
            ends: dict[float, list[Any]] = {}
            for x in edges:
                spots = np.array([[*x.position_at(t), 1.0] for t in (0.0, 0.5, 1.0)]) @ back.T
                z = float(spots[0, 2])
                if np.ptp(spots[:, 2]) < 1e-4 and min(abs(abs(z) - gear.height), abs(z)) < 1e-4 and np.linalg.norm(spots[:, :2], axis=1).min() > 0.97 * root:
                    ends.setdefault(round(z, 3), []).append(x)
            for z, mine in ends.items():
                if size >= min(tip - root, gear.height / 2):
                    raise Wrong("ese chaflán es más grande que el diente.", f"Usa menos de {min(tip - root, gear.height / 2):g} mm.".replace(".", ","))
                far = z if abs(z) > 1e-6 else next((v for v in (gear.height, -gear.height) if e.body.shape.is_inside(tuple((frame @ [0.98 * root, 0, v / 2, 1])[:3]))), gear.height)
                way = (-1.0 if far > 0 else 1.0) if abs(z) > 1e-6 else (1.0 if far > 0 else -1.0)  # Hacia dentro de la rueda
                over = 0.05
                corners = [(tip - size, 0, z), (tip + over, 0, z), (tip + over, 0, z + way * (size + over))]
                ring = Solid.revolve(Face(Wire.make_polygon([Vector(*c) for c in corners])), 360, Axis.Z)
                ring = ring.moved(Location(Plane(origin=tuple(frame[:3, 3]), x_dir=tuple(frame[:3, 0]), z_dir=tuple(frame[:3, 2]))))
                cut = combine("cut", e.body, named(ring, step, "new"))
                if cut is None or cut.shape is None:
                    raise Wrong("ese chaflán no sale en los dientes.", "Prueba con una medida menor.")
                e.body = cut
                edges = [x for x in edges if x not in mine]
            if ends:
                e.notes.append(f"{step}: en los dientes helicoidales el chaflán va solo en la punta, torneado a 45°.")
    return edges


def _soften(e: Engine, step: str, a: Any, tool: Any, word: str) -> str:
    e.need(word)
    if a.convex and a.concave:
        raise Wrong("convex y concave no van juntos.")
    edges = e.edges(a.edges, "convex" if a.convex else "concave" if a.concave else None)
    total = len(edges)
    if word == "chamfer" and any(abs(g.helix) > 1e-9 for g in e.out.gears):
        edges = _bevel_teeth(e, step, a.size, edges)
        if not edges:
            return f"Chaflán de {a.size:g} mm en la punta de los dientes".replace(".", ",")
        if len(edges) < total:  # Al tornear los dientes la pieza es otra: se buscan las mismas aristas en ella
            spots = [tuple(x.position_at(0.5)) for x in edges]
            edges = [x for x in e.body.shape.edges() if any(sum((u - v) ** 2 for u, v in zip(tuple(x.position_at(0.5)), s, strict=True)) < 1e-8 for s in spots)]
    try:
        job = tool(e.body.shape.wrapped)
        for x in edges:
            job.Add(a.size, x.wrapped)
        job.Build()
        shape = Shape.cast(job.Shape()) if job.IsDone() else None
    except Exception:
        shape = None
    if not solid._ok(shape) or abs(volume(shape) - e.body.volume) < 1e-9:  # type: ignore[arg-type]
        if e.quick:
            raise Wrong("esa medida no cabe en esas aristas.")
        names, job = _edge_names(e, edges), None
        if a.fitting:
            shape, left = solid.soften_fitting(e.body.shape, [x.wrapped for x in edges], a.size, word == "chamfer")
            if left:
                e.notes.append(f"{step}: quedan vivas {len(left)} de {len(edges)} aristas, donde no cabe: {'; '.join(names[i] for i in left[:6])}{'…' if len(left) > 6 else ''}.")
                edges = [x for i, x in enumerate(edges) if i not in left]
        else:
            try:  # Vuelve a intentarlo y, si no cabe, dice el mayor que sale y en qué aristas
                shape = solid.soften(e.body.shape, [x.wrapped for x in edges], a.size, word == "chamfer", names)
            except A3DError as error:
                if error.code == "retouch_failed" and len(edges) > 1:
                    raise A3DError(error.code, error.message, status=error.status, details=error.details, hint=f"{error.hint or ''} Con «fitting» al final de la línea se hacen las que lo admiten.".strip()) from None
                raise
    e.body = adopt(e.body, shape, step, *([job] if job else []))
    turned = "en la punta de todos los dientes y " if len(edges) < total else ""
    return f"{'Chaflán' if word == 'chamfer' else 'Redondeo'} de {a.size:g} mm {turned}en {len(edges)} {'arista' if len(edges) == 1 else 'aristas'}".replace(".", ",")


def _edge_names(e: Engine, edges: list[Any]) -> list[str]:
    """Cada arista como se escribiría en el texto: las dos caras entre las que está, y por dónde cae."""
    named: dict[Any, str] = {}
    for root in e.body.roots:
        good = sorted((n.replace("|", ".") for n in root.names if "|f_" not in n and not n.endswith("|new")), key=lambda n: (n.count("["), len(n)))
        for f in root.faces:
            if good:
                named.setdefault(f, good[0])
    around: dict[Any, list[str]] = {}
    for f in e.body.shape.faces():
        for x in f.edges():
            around.setdefault(x, []).append(named.get(f, "?"))
    out = []
    for x in edges:
        p = x.position_at(0.5)
        out.append(f"{' & '.join(dict.fromkeys(around.get(x, ['?'])))} en [{', '.join(f'{v:.4g}' for v in (p.X, p.Y, p.Z))}]")
    return out


def _unfolded(shape: Any, hint: str) -> None:
    """El núcleo da por válida una pieza cuyas paredes se cruzan entre sí (un cono que pasa de su punta): se mira en su malla."""
    from ...importer.mesh_check import crossings
    from ..travel import mesh_of

    mesh = mesh_of(shape)
    if crossings(mesh.vertices, mesh.triangles)[0]:
        raise Wrong("las paredes se cruzarían entre sí.", hint)


@op("round", "Redondea aristas. Hazlo al final: no se puede copiar", EDGES, BLOCK + "suave = round 2 mm edges pie.top", {"new": "las caras redondeadas"})
def round_(e: Engine, step: str, a: Any) -> str:
    return _soften(e, step, a, BRepFilletAPI_MakeFillet, "round")


@op("chamfer", "Achaflana aristas a 45°", EDGES, BLOCK + "bisel = chamfer 1 mm edges pie.bottom", {"new": "los chaflanes"})
def chamfer(e: Engine, step: str, a: Any) -> str:
    return _soften(e, step, a, BRepFilletAPI_MakeChamfer, "chamfer")


@op("hollow", "Vacía la pieza y deja una pared. Va antes de lo que tenga que quedar macizo", [Field("wall", "size", "Grosor de la pared", True, bare=True), Field("open", "faces", "Caras que quedan abiertas")],
    BLOCK + "hueco = hollow 2 mm open pie.top", {"new": "todas las caras de dentro", "bottom": "la de dentro de pie.bottom: el fondo. Cada una se llama como la de fuera"})
def hollow(e: Engine, step: str, a: Any) -> str:
    e.need("hollow")
    if e.body.mesh:
        from .sculpt import hollow as clay_hollow

        return clay_hollow(e, step, a)
    if len(e.body.shape.solids()) != 1:
        raise Wrong("solo se puede vaciar una pieza de un cuerpo.")
    faces, job = e.faces(a.open) if a.open else [], None
    if faces:
        try:
            shut = ShapeList()
            for f in faces:
                shut.Append(f.wrapped)
            job = BRepOffsetAPI_MakeThickSolid()
            job.MakeThickSolidByJoin(e.body.shape.solids()[0].wrapped, shut, -a.wall, 1e-3)
            job.Build()
            shape = Shape.cast(job.Shape()) if job.IsDone() else None
        except Exception:
            shape = None
        if not solid._ok(shape) or not 1e-6 < volume(shape) < e.body.volume - 1e-6:  # type: ignore[arg-type]
            shape, job = solid.hollow(e.body.shape, faces, a.wall), None
    else:
        shape = solid.hollow(e.body.shape, [], a.wall)
        e.notes.append("El hueco ha quedado cerrado por dentro: con resina o polvo no se podría vaciar.")
    if not e.quick:
        _unfolded(shape, "Prueba con una pared más fina, o vacía antes de añadir lo que sobresale.")
    # Por sitio y no por historial: en un vaciado `Modified` puede dar también la cara de dentro.
    was, e.body = e.body, adopt(e.body, shape, step)
    e.body = _insides(was, e.body, step, a.wall)
    return f"Vacía con pared de {a.wall:g} mm".replace(".", ",")


def _insides(was: Body, now: Body, step: str, wall: float) -> Body:
    """Cada cara de dentro se llama como la de fuera que tiene enfrente, a una pared de distancia: `hueco.bottom` es el fondo. Si dos pasos dan el mismo nombre, hace falta decir de cuál: `hueco.pie.bottom`."""
    outer = [(f, r.names, f.bounding_box(optimal=False)) for r in was.roots for f in r.faces]
    found: dict[int, set[str]] = {}
    owners: dict[str, set[str]] = {}
    for i, r in enumerate(now.roots):
        if f"{step}|new" not in r.names or len(r.faces) != 1:
            continue
        inner = _inner_point(r.faces[0])
        normal = np.array(tuple(r.faces[0].normal_at(inner)))
        p = np.array(tuple(inner)) - normal * wall
        for f, names, box in outer:
            if (p < np.array(tuple(box.min)) - 1e-3).any() or (p > np.array(tuple(box.max)) + 1e-3).any():
                continue
            if f.distance_to(tuple(p)) < 1e-3 and float(np.array(tuple(f.normal_at(tuple(p)))) @ normal) < -0.999:
                found.setdefault(i, set()).update(names)
    for _, names, _ in outer:  # También las que quedaron abiertas: si `top` era de dos pasos, `hueco.top` no dice de cuál
        for n in names:
            own, label = n.split("|", 1)
            owners.setdefault(label, set()).add(own)
    roots = list(now.roots)
    for i, names in found.items():
        mine = set()
        for n in names:
            own, label = n.split("|", 1)
            mine |= {f"{step}|{own}.{label}"} | ({f"{step}|{label}"} if len(owners[label]) == 1 and label != "new" else set())
        roots[i] = Root(roots[i].names | mine, roots[i].center, roots[i].faces)
    return Body(now.shape, tuple(roots), now.sheet)


@op("draft", "Inclina paredes, para que la pieza salga de un molde", [Field("angle", "angle", "Inclinación", True, bare=True), Field("faces", "faces", "Qué paredes", True), Field("from", "face", "Cara plana que no cambia de tamaño", True)],
    BLOCK + "molde = draft 3 deg faces pie.sides from pie.bottom")
def draft(e: Engine, step: str, a: Any) -> str:
    base = e.face(getattr(a, "from"))
    if base.geom_type.name != "PLANE":
        raise Wrong("la cara de «from» tiene que ser plana.")
    n, p = -np.array(tuple(base.normal_at())), np.array(tuple(base.position_at(0.5, 0.5)))
    way = gp_Dir(*map(float, n))
    try:
        job = BRepOffsetAPI_DraftAngle(e.body.shape.wrapped)
        for f in e.faces(a.faces):
            job.Add(f.wrapped, way, float(np.radians(a.angle)), gp_Pln(gp_Pnt(*map(float, p)), way), True)
        job.Build()
        shape = Shape.cast(job.Shape()) if job.IsDone() else None
    except Exception:
        shape = None
    if not solid._ok(shape):
        raise Wrong("no se pudieron inclinar esas caras.", "Elige paredes que lleguen hasta «from», un ángulo menor, o inclina antes de redondear.")
    if not e.quick:
        _unfolded(shape, "Usa un ángulo menor: con ese, las paredes llegan a juntarse antes de acabar.")
    e.body = adopt(e.body, shape, step, job)
    return f"Inclina {a.angle:g}°".replace(".", ",")


@op("push", "Saca (+) o mete (−) una cara plana, con sus paredes", [Field("face", "face", "Cuál", True, bare=True), Field("by", "length", "Cuánto", True)], BLOCK + "mas = push pie.top by 3 mm")
def push(e: Engine, step: str, a: Any) -> str:
    face = e.face(a.face)
    if face.geom_type.name != "PLANE":
        raise Wrong("solo se puede mover una cara plana.")
    if abs(a.by) < 1e-6:
        raise Wrong("la distancia es cero.")
    n, was = np.array(tuple(face.normal_at())), e.body
    shape = solid.move_face(was.shape, e.index(face), a.by)
    out = adopt(was, shape, step)
    # La cara movida no está en su sitio de antes: es la nueva que mira igual, a esa distancia.
    goal = np.array(center(face)) + n * a.by
    here = [f for r in out.roots if f"{step}|new" in r.names for f in r.faces if f.geom_type.name == "PLANE" and float(np.array(tuple(f.normal_at())) @ n) > 1 - 1e-6 and abs(float((np.array(center(f)) - goal) @ n)) < 1e-4]
    roots = []
    for r, before in zip(out.roots, was.roots, strict=False):
        mine = face in before.faces
        roots.append(Root(r.names | ({f"{step}|new"} if mine else set()), tuple(float(x) for x in np.array(r.center) + n * a.by) if mine else r.center, tuple(here) if mine else r.faces))  # type: ignore[arg-type]
    roots += [Root(r.names, r.center, tuple(f for f in r.faces if f not in here)) for r in out.roots[len(was.roots):]]
    e.body = Body(shape, tuple(roots), was.sheet)
    return f"{'Saca' if a.by > 0 else 'Mete'} una cara {abs(a.by):g} mm".replace(".", ",")


@op("slice", "Corta por un plano y quita lo que queda hacia su dirección", [Field("plane", "plane", "xy, xz o yz", True, bare=True), Field("shift", "length", "Mueve el plano: +z en xy, −y en xz, +x en yz", default=0.0), Field("other", "flag", "Quita el otro lado")],
    BLOCK + "plano = slice xy shift 6 mm", {"new": "la cara del corte"})
def slice_(e: Engine, step: str, a: Any) -> str:
    e.need("slice")
    n = np.array(b.PLANES[a.plane.name], float)
    shape = solid.split(e.body.shape, e.p(n * a.shift), e.d(-n if a.other else n))[1]
    e.body = adopt(e.body, shape, step)
    return f"Corta por {a.plane.name}"


@op("thread", "Talla una rosca de verdad en un agujero o un eje. Lento: solo si se va a imprimir", [Field("face", "face", "La pared redonda", True, bare=True), Field("screw", "screw", "Rosca de paso grueso"),
    Field("pitch", "size", "Paso, si no es una métrica"), Field("gap", "length", "Holgura al imprimir, en el diámetro", default=0.0)],
    "pomo = add cylinder d 20 mm h 6 mm at [0, 0, 0]\nvastago = add cylinder d 8 mm h 15 mm on pomo.top\nrosca = thread vastago.side screw M8 gap 0.2 mm", {"new": "las caras del filete"})
def thread(e: Engine, step: str, a: Any) -> str:
    shape, said = e.legacy("thread", face=e.index(e.face(a.face)), screw=a.screw, pitch=a.pitch, gap=a.gap)
    e.body = adopt(e.body, shape, step)
    return said


# --- Piezas de fuera --------------------------------------------------------------------------------


@op("import", "Parte de una forma original o comprada", [
    Field("what", "word", "original o bought", True, bare=True, words=("original", "bought")),
    Field("id", "text", "Identificador de la comprada", bare=True),
], "base = import original",
    {"f_…": "cada cara por su id o su número; en una comprada, f_0, f_1…", "top": "la plana más alta, y lo mismo bottom, left, right, front y back"})
def import_(e: Engine, step: str, a: Any) -> str:
    from ..engine import SIDES

    if a.what == "original":
        if a.id:
            raise Wrong("«import original» no lleva identificador.", "Escribe solo: base = import original")
        if e.original is None:
            raise Wrong("este diseño no parte de ninguna pieza importada.", "Usa forge.adopt sobre una pieza del proyecto.")
        if e.body.shape is not None:
            raise Wrong("«import» tiene que ser el primer paso.")
        shape, ids = e.original
        faces = shape.faces()
        names: list[set[str]] = [{i} for i in ids]
    elif a.what == "bought":
        if e.body.shape is not None:
            raise Wrong("«import» tiene que ser el primer paso.")
        if not e.assembly:
            raise Wrong("«import bought» solo vale dentro de un assembly.",
                        "Una pieza comprada se coloca respecto de las demás: declárala como piece dentro de un assembly.")
        if not a.id:
            raise Wrong("a «import bought» le falta el identificador de la forma comprada.", 'Ejemplo: cuerpo = import bought "servo35"')
        shape = e.bought_shape(a.id)
        faces = shape.faces()
        names = [{f"f_{i}"} for i in range(len(faces))]
    else:
        raise Wrong(f"«import {a.what}» no vale.", "Usa import original o import bought \"identificador\".")
    for side, way in SIDES.items():
        flat = [(float(np.array(center(f)) @ np.array(way)), i) for i, f in enumerate(faces) if f.geom_type.name == "PLANE" and float(np.array(tuple(f.normal_at())) @ np.array(way)) > 0.9999]
        if flat:
            best = max(flat)[0]
            for v, i in flat:
                if v > best - 1e-4:
                    names[i].add(side)
    e.body = Body(shape, tuple(Root(frozenset(f"{step}|{n}" for n in names[i]), center(f), (f,)) for i, f in enumerate(faces)))
    if a.what == "bought":
        e.locked = True
        e.out.bought = a.id
        return f"Parte de la pieza comprada «{a.id}» de {len(faces)} caras"
    return f"Parte de una pieza importada de {len(faces)} caras"


@op("face", "Pone nombre a la cara que pasa por un punto, para usarla después", [Field("near", "point", "Un punto sobre ella, en los ejes del diseño", True)], BLOCK + "apoyo = face near [0, 0, 10] mm\ntaladro = hole 4 mm on apoyo",
    {"face": "esa cara; también vale el nombre solo"})
def face_(e: Engine, step: str, a: Any) -> str:
    from build123d import Vector

    e.need("face")
    q = Vector(*map(float, e.p(a.near)))
    gaps = sorted(((f.distance_to(q), i, f) for i, f in enumerate(e.body.shape.faces())), key=lambda x: x[:2])
    if gaps[0][0] > 0.05:
        raise Wrong(f"ese punto no está sobre ninguna cara: la más cercana queda a {gaps[0][0]:.3g} mm.".replace(".", ",", 1))
    if len(gaps) > 1 and gaps[1][0] < 1e-4:
        raise Wrong("ese punto cae en el borde entre dos caras.", "Da uno que quede dentro de la cara.")
    e.body = Body(e.body.shape, (*e.body.roots, Root(frozenset([f"{step}|face"]), center(gaps[0][2]), (gaps[0][2],))), e.body.sheet)
    return "Pone nombre a una cara"


@op("remove", "Quita un detalle (redondeo, saliente, agujero) y cierra la pieza", [Field("faces", "faces", "Todas las caras del detalle", True, bare=True)], BLOCK + "taladro = hole 5 mm on pie.top\nfuera = remove taladro.side")
def remove(e: Engine, step: str, a: Any) -> str:
    faces = e.faces(a.faces)
    shape, _ = e.legacy("remove", faces=[e.index(f) for f in faces])
    e.body = adopt(e.body, shape, step)
    return f"Quita un detalle de {len(faces)} {'cara' if len(faces) == 1 else 'caras'}"


@op("resize", "Cambia el diámetro de un agujero o eje ya hecho. Útil en piezas importadas", [Field("face", "face", "Su pared redonda", True, bare=True), Field("d", "size", "Diámetro nuevo", True)], BLOCK + "taladro = hole 5 mm on pie.top\nmayor = resize taladro.side d 6 mm",
    {"new": "la pared con su medida nueva"})
def resize(e: Engine, step: str, a: Any) -> str:
    shape, said = e.legacy("resize", face=e.index(e.face(a.face)), d=a.d)
    e.body = adopt(e.body, shape, step)
    return said
