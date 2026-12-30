"""Estudios de resistencia: qué pieza, de qué material, cómo se sujeta y qué la carga. Se guardan en doc.ext["fea"]."""

from __future__ import annotations

import math
from typing import Annotated, Any, Literal

import numpy as np
from pydantic import BeforeValidator, Field, ValidationError

from ...core.bus import Context, Params, command
from ...core.errors import A3DError, NotFound
from ...core.geometry import GeometryStore
from ...core.materials import ELASTOMERS, PRINTED, family
from ...core.models import Document, Face, Model, Part, Vec3
from ...core.project import new_id
from ..print.check import rotation

ModelKind = Literal["linear", "plastic", "hyperelastic", "large"]
LoadKind = Literal["force", "pressure", "moment", "clamp", "move"]
MOST_JOINED = 4  # Piezas que se suman a la principal
GRAVITY = 9.81
WAYS: dict[str, Vec3] = {"x": (1, 0, 0), "-x": (-1, 0, 0), "y": (0, 1, 0), "-y": (0, -1, 0), "z": (0, 0, 1), "-z": (0, 0, -1)}
Way = Literal["x", "-x", "y", "-y", "z", "-z", "push", "pull"]


class Fixture(Model):
    id: str
    name: str
    kind: Literal["fixed", "slide"] = Field("fixed", description="fixed = no se mueve nada; slide = solo se bloquea la dirección perpendicular a la cara")
    faces: list[str]
    near: tuple[float, float, float, float] | None = Field(None, description="Solo la parte de la cara a menos de r de un punto: [x, y, z, r], coordenadas de la pieza")


class Load(Model):
    """Todo en coordenadas de la pieza: la carga la acompaña si se mueve en el ensamble."""

    id: str
    name: str
    kind: LoadKind
    faces: list[str]
    value: float = Field(description="N, MPa, N·m o mm")
    direction: Vec3 | None = Field(None, description="Unitario, coordenadas de la pieza. Sin dirección en la presión")
    way: str | None = Field(None, description="Cómo se pidió: x, -z, push…")
    near: tuple[float, float, float, float] | None = Field(None, description="Como en Fixture")


class Study(Model):
    id: str
    name: str
    part: str
    material: str | None = Field(None, description="Para probar otro material sin cambiar la pieza; null = el de la pieza")
    model: ModelKind = "linear"
    joined: list[str] = Field([], description="Otras piezas que la tocan y se calculan con ella; sus caras se nombran «pieza:cara»")
    friction: float = 0.2
    gravity: Vec3 | None = Field(None, description="Dirección del peso en coordenadas de la pieza; null = sin peso propio")
    fixtures: list[Fixture] = []
    loads: list[Load] = []


# --- Leer y guardar ---------------------------------------------------------------------------


def studies(doc: Document) -> dict[str, Study]:
    out = {}
    for raw in doc.ext.get("fea", {}).get("studies", []):
        try:
            study = Study.model_validate(raw)
        except ValidationError:
            continue  # Un archivo ajeno o de otra versión no impide abrir el proyecto.
        out[study.id] = study
    return out


def save(doc: Document, every: dict[str, Study]) -> None:
    doc.ext["fea"] = {**doc.ext.get("fea", {}), "studies": [s.model_dump() for s in every.values()]}


def active_id(ctx: Context) -> str | None:
    every = studies(ctx.doc)
    now = ctx.session.ext.get("fea", {}).get("study")
    return now if now in every else next(reversed(every), None)


def get_study(ctx: Context, sid: str | None) -> Study:
    every = studies(ctx.doc)
    sid = sid or active_id(ctx)
    if sid is None:
        raise A3DError("no_study", "Todavía no hay ningún estudio de resistencia.", status=404, hint="Crea uno con fea.create_study.")
    if sid not in every:
        raise NotFound("study", sid, list(every))
    return every[sid]


def activate(ctx: Context, sid: str | None, **more: Any) -> None:
    """Persona e IA miran el mismo estudio."""
    ctx.session.ext = {**ctx.session.ext, "fea": {**ctx.session.ext.get("fea", {}), "study": sid, **more}}


def face_of(doc: Document, part: Part, fid: str) -> Face:
    faces = doc.geometries[part.geometry].faces
    face = next((f for f in faces if f.id == fid), None)
    if face is None:
        raise NotFound("face", fid, [f.id for f in faces])
    return face


def split(study: Study, ref: str) -> tuple[str, str]:
    """(pieza, cara) de una referencia del estudio: «f_1» es de la principal y «p_2:f_1», de otra."""
    part, _, face = ref.rpartition(":")
    return part or study.part, face


def find_face(doc: Document, study: Study, ref: str) -> tuple[Part, Face]:
    pid, fid = split(study, ref)
    if pid not in (study.part, *study.joined) or pid not in doc.parts:
        raise NotFound("part", pid, [study.part, *study.joined])
    return doc.parts[pid], face_of(doc, doc.parts[pid], fid)


def lost_faces(doc: Document, study: Study) -> list[str]:
    """Caras elegidas que ya no existen porque la pieza cambió."""
    part = doc.parts.get(study.part)
    known = {f.id for f in doc.geometries[part.geometry].faces} if part else set()
    known |= {f"{pid}:{f.id}" for pid in study.joined if pid in doc.parts for f in doc.geometries[doc.parts[pid].geometry].faces}
    return sorted({f for c in [*study.fixtures, *study.loads] for f in c.faces} - known)


def to_part(part: Part, v: Vec3 | np.ndarray) -> np.ndarray:
    return rotation(part.pose.quat).T @ np.asarray(v, float)


def spot_key(item: Fixture | Load) -> tuple[Any, ...]:
    """Lo que añade a la clave de un resultado una condición puesta solo en una zona. Sin zona, nada: los resultados de antes siguen valiendo."""
    return (tuple(round(v, 4) for v in item.near),) if item.near else ()


def _near(study: Study, part: Part, kind: str, near: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    if study.joined or kind == "clamp":
        raise A3DError("params_invalid", "`near` vale con una pieza sola y sin aprietes.", status=422, hint="Elige caras enteras.")
    if near[3] <= 0:
        raise A3DError("params_invalid", "El radio de `near` tiene que ser mayor que cero.", status=422, hint="Escribe [x, y, z, radio], en mm.")
    return (*to_part(part, np.array(near[:3]) - np.array(part.pose.position)).tolist(), near[3])


def to_world(part: Part, v: Vec3 | np.ndarray) -> np.ndarray:
    return rotation(part.pose.quat) @ np.asarray(v, float)


def usable(doc: Document, part: Part, store: GeometryStore | None = None) -> None:
    """Explica por qué una pieza no se puede calcular, antes de que nadie pierda tiempo definiendo cargas.

    Las piezas de malla (STL, 3MF o esculpidas) se calculan rellenando su superficie cerrada de tetraedros; sus caras son zonas."""
    geo = doc.geometries[part.geometry]
    if geo.source == "mesh":
        if not geo.faces:
            raise A3DError("brep_missing", f"«{part.name}» viene de una malla sin zonas de caras y no se puede calcular su resistencia.",
                           hint="El cálculo necesita las superficies exactas: importa la pieza en STEP. Con la malla sí puedes medirla, "
                                "buscar choques y paredes delgadas, y laminarla.", details={"part": part.id})
        if not geo.closed:
            raise A3DError("mesh_open", f"«{part.name}» no es una malla cerrada y no tiene un volumen fiable.",
                           status=422, hint="Ciérrala o repárala en tu programa de origen, o importa la pieza en STEP.", details={"part": part.id})
        if store is not None:
            from .mesh import mesh_surface

            mesh_surface(geo, store.mesh(geo.id, "fine"), validate=True)
        return
    if geo.solids != 1 or geo.volume <= 0:
        raise A3DError("not_one_solid", f"«{part.name}» no es un único sólido cerrado (contiene {geo.solids}).",
                       hint="Une sus cuerpos en el CAD o sepáralos en piezas distintas.", details={"solids": geo.solids})


def describe(doc: Document, study: Study) -> dict[str, Any]:
    """El estudio con los vectores en el mundo, como los ve quien mira la escena."""
    part = doc.parts.get(study.part)
    out = study.model_dump()
    out["part_name"] = part.name if part else None
    out["lost_faces"] = lost_faces(doc, study)
    for load, raw in zip(study.loads, out["loads"], strict=True):
        raw["unit"] = {"force": "N", "pressure": "MPa", "moment": "N*m", "clamp": "N", "move": "mm"}[load.kind]
        raw["world_direction"] = [round(float(v), 6) + 0.0 for v in to_world(part, load.direction)] if part and load.direction else None
    missing = []
    if not part:
        missing.append("La pieza ya no existe.")
    elif not material_of(doc, study):
        missing.append("Falta el material.")
    if not study.fixtures:
        missing.append("Falta sujetar la pieza.")
    if not study.loads and not study.gravity:
        missing.append("Falta una carga.")
    if out["lost_faces"]:
        missing.append("Hay caras elegidas que ya no existen: la pieza cambió.")
    if lost := [x for x in study.joined if x not in doc.parts]:
        missing.append(f"Ya no existe una de las piezas que la tocan ({', '.join(lost)}).")
    if bare := [doc.parts[x].name for x in study.joined if x in doc.parts and not doc.parts[x].material]:
        missing.append(f"Falta el material de {', '.join(bare)}.")
    if study.joined:
        out["joined_names"] = {x: doc.parts[x].name for x in study.joined if x in doc.parts}
    out["missing"] = missing
    return out


def material_of(doc: Document, study: Study) -> Any:
    part = doc.parts.get(study.part)
    return doc.materials.get(study.material or (part.material if part else None) or "")


def layer_normal(doc: Document, study: Study) -> tuple[np.ndarray, bool] | None:
    """(normal de las capas en coordenadas de la pieza, la orientación la eligió alguien). None si no se imprime."""
    part, material = doc.parts[study.part], material_of(doc, study)
    if part.supply in ("buy", "cut", "make") or not (part.supply == "print" or (material and family(material.id) in PRINTED)):
        return None
    chosen = doc.ext.get("print", {}).get("quat", {}).get(part.id)
    return rotation(chosen or part.pose.quat).T @ np.array([0.0, 0.0, 1.0]), chosen is not None


# --- Comandos ---------------------------------------------------------------------------------


class CreateParams(Params):
    part: str = Field(description="La que se calcula; lo que la rodea se convierte en fijaciones y cargas, o va en `joined`")
    name: str | None = Field(None, max_length=120)
    material: str | None = Field(None, description="Probar otro material; vacío = el suyo")
    model: ModelKind | None = Field(None, description="linear = elástico, rápido; plastic = con deformación permanente; hyperelastic = caucho y TPU; "
                                    "large = muelles, clips y láminas que se doblan mucho. Vacío = linear, o hyperelastic en caucho y TPU")
    joined: list[str] = Field([], max_length=MOST_JOINED, description="Piezas que la tocan y se calculan juntas, con contacto y roce")
    friction: float = Field(0.2, ge=0, le=1.5, description="Roce entre ellas")
    gravity: bool = Field(False, description="Contar el peso propio, hacia abajo en el mundo")


@command("fea.create_study", "Crear estudio de resistencia", kind="edit", targets=lambda p: [p.part], examples=[{"part": "p_1a2b3c4d"}])
def create(ctx: Context, p: CreateParams) -> dict[str, Any]:
    """Empieza un estudio de resistencia de una pieza. Después sujétala con fea.set_fixture, cárgala con fea.set_load y calcula con fea.solve.
    Necesita una pieza de un solo sólido, con superficies exactas (STEP) o con una malla cerrada que tenga zonas de caras (STL, 3MF o ForgeDown),
    y un material con módulo de Young. En una pieza de malla el resultado sale marcado como borrador, porque la forma es aproximada."""
    part = ctx.part(p.part)
    usable(ctx.doc, part, ctx.geometry)
    if p.material and p.material not in ctx.doc.materials:
        raise NotFound("material", p.material, list(ctx.doc.materials))
    every = studies(ctx.doc)
    material = p.material or part.material
    _joined(ctx, part.id, p.joined, p.model)
    study = Study(id=new_id("st"), name=p.name or _name(part.name, [s.name for s in every.values()]), part=part.id, material=p.material,
                  model=p.model or ("hyperelastic" if family(material) in ELASTOMERS else "linear"),
                  gravity=_down(part) if p.gravity else None, joined=p.joined, friction=p.friction)
    every[study.id] = study
    save(ctx.doc, every)
    activate(ctx, study.id, result=None)
    return describe(ctx.doc, study)


def _joined(ctx: Context, main: str, joined: list[str], model: ModelKind | None) -> None:
    if len({main, *joined}) != len(joined) + 1:
        raise A3DError("params_invalid", "`joined` son otras piezas, sin repetir.")
    for pid in joined:
        usable(ctx.doc, ctx.part(pid), ctx.geometry)
    if joined and model not in (None, "linear"):
        raise A3DError("params_invalid", "Varias piezas juntas solo se calculan con el modelo lineal.", hint="Quita `joined` o pon model = linear.")


def _down(part: Part) -> Vec3:
    return tuple(to_part(part, (0, 0, -1)).tolist())  # type: ignore[return-value]


def _name(base: str, taken: list[str]) -> str:
    n, name = 1, base
    while name in taken:
        n += 1
        name = f"{base} {n}"
    return name


class UpdateParams(Params):
    study: str | None = Field(None, description="Vacío = el estudio activo")
    name: str | None = Field(None, min_length=1, max_length=120)
    material: str | None = Field(None, description="Id de material; «part» vuelve al de la pieza")
    model: ModelKind | None = None
    joined: list[str] | None = Field(None, max_length=MOST_JOINED, description="[] = calcularla sola")
    friction: float | None = Field(None, ge=0, le=1.5)
    gravity: bool | None = Field(None, description="Contar el peso propio, hacia abajo en el mundo")


@command("fea.update_study", "Editar estudio de resistencia", kind="edit", examples=[{"model": "plastic"}, {"material": "petg"}])
def update(ctx: Context, p: UpdateParams) -> dict[str, Any]:
    """Cambia nombre, material de prueba, modelo o peso propio. Los resultados anteriores quedan marcados como desfasados, no se borran."""
    study = get_study(ctx, p.study)
    if p.material is not None:
        if p.material != "part" and p.material not in ctx.doc.materials:
            raise NotFound("material", p.material, list(ctx.doc.materials))
        study.material = None if p.material == "part" else p.material
    if p.name:
        study.name = p.name
    if p.model:
        study.model = p.model
    if p.joined is not None:
        study.joined = p.joined
        gone = lambda f: ":" in f and split(study, f)[0] not in p.joined  # noqa: E731
        for c in [*study.fixtures, *study.loads]:
            c.faces = [f for f in c.faces if not gone(f)]
        study.fixtures, study.loads = [c for c in study.fixtures if c.faces], [c for c in study.loads if c.faces]
    if p.friction is not None:
        study.friction = p.friction
    _joined(ctx, study.part, study.joined, study.model)
    if p.gravity is not None:
        study.gravity = _down(ctx.part(study.part)) if p.gravity else None
    _store(ctx, study)
    return describe(ctx.doc, study)


def _store(ctx: Context, study: Study) -> None:
    every = studies(ctx.doc)
    every[study.id] = study
    save(ctx.doc, every)
    activate(ctx, study.id)


class StudyParams(Params):
    study: str | None = Field(None, description="Vacío = el estudio activo")


class DuplicateParams(StudyParams):
    name: str = Field("", max_length=120, description="Vacío = el del original con un número")


@command("fea.duplicate_study", "Duplicar estudio de resistencia", kind="edit")
def duplicate(ctx: Context, p: DuplicateParams) -> dict[str, Any]:
    """Copia un estudio con sus fijaciones y cargas, para comparar otro material u otra carga."""
    old = get_study(ctx, p.study)
    every = studies(ctx.doc)
    new = old.model_copy(deep=True)
    new.id, new.name = new_id("st"), p.name.strip() or _name(old.name, [s.name for s in every.values()])
    every[new.id] = new
    save(ctx.doc, every)
    activate(ctx, new.id, result=None)
    return describe(ctx.doc, new)


class DeleteParams(Params):
    study: str


@command("fea.delete_study", "Borrar estudio de resistencia", kind="edit")
def delete(ctx: Context, p: DeleteParams) -> dict[str, Any]:
    """Borra un estudio con sus fijaciones y cargas. Se puede deshacer; sus resultados guardados no se tocan."""
    every = studies(ctx.doc)
    if p.study not in every:
        raise NotFound("study", p.study, list(every))
    del every[p.study]
    save(ctx.doc, every)
    activate(ctx, next(reversed(every), None), result=None)
    return {"deleted": p.study}


class FixtureParams(Params):
    study: str | None = Field(None, description="Vacío = el estudio activo")
    fixture: str | None = Field(None, description="Id de una fijación que se quiere cambiar; vacío = añadir otra")
    faces: list[str] | None = Field(None, description="Ids de cara; de otra pieza junta, «pieza:cara». Obligatorio al añadir")
    kind: Literal["fixed", "slide"] | None = Field(None, description="fixed = no se mueve nada; slide = apoyada: resbala, pero no entra ni sale (en un agujero, gira y desliza)")
    near: tuple[float, float, float, float] | None = Field(None, description="[x, y, z, radio] en el mundo: solo esa zona de las caras, como donde apoya una correa")
    name: str | None = Field(None, max_length=120)


def _faces(ctx: Context, study: Study, faces: list[str] | None) -> list[str]:
    ids = list(dict.fromkeys(faces or []))
    if not ids:
        raise A3DError("no_faces", "Falta elegir al menos una cara.", hint="Los ids salen de project.get_state con faces=true, o de lo seleccionado en la vista.")
    own = {f.id for f in ctx.doc.geometries[ctx.part(study.part).geometry].faces}
    out = []
    for ref in ids:
        if ":" not in ref and ref not in own:  # Sin decir la pieza vale si solo la tiene una de las otras
            holders = [x for x in study.joined if any(f.id == ref for f in ctx.doc.geometries[ctx.part(x).geometry].faces)]
            ref = f"{holders[0]}:{ref}" if len(holders) == 1 else ref
        elif ref.startswith(f"{study.part}:"):
            ref = split(study, ref)[1]
        find_face(ctx.doc, study, ref)
        out.append(ref)
    return out


@command("fea.set_fixture", "Sujetar la pieza", kind="edit",
         examples=[{"faces": ["f_9c8b7a6d"]}, {"faces": ["f_9c8b7a6d"], "kind": "slide"}])
def set_fixture(ctx: Context, p: FixtureParams) -> dict[str, Any]:
    """Añade o cambia una fijación: qué caras no se pueden mover. Toda pieza necesita las suficientes para no salir volando.
    En una pieza de malla, las caras son sus zonas (los ids de Geometry.faces).
    Fijar del todo una cara es más rígido que la realidad y crea picos de tensión falsos en su borde."""
    study = get_study(ctx, p.study)
    if p.fixture:
        item = next((f for f in study.fixtures if f.id == p.fixture), None)
        if item is None:
            raise A3DError("condition_not_found", "Esa fijación no existe.", status=404, details={"known": [f.id for f in study.fixtures]})
        if p.faces is not None:
            item.faces = _faces(ctx, study, p.faces)
        item.kind = p.kind or item.kind
        item.name = p.name or item.name
    else:
        kind = p.kind or "fixed"
        label = p.name or _name("Fijación" if kind == "fixed" else "Apoyo", [f.name for f in study.fixtures])
        item = Fixture(id=new_id("fx"), name=label, kind=kind, faces=_faces(ctx, study, p.faces))
        study.fixtures = [*study.fixtures, item]
    if p.near:
        item.near = _near(study, ctx.part(study.part), item.kind, p.near)
    elif p.faces is not None:
        item.near = None
    _store(ctx, study)
    return {"fixture": item.model_dump(), "missing": describe(ctx.doc, study)["missing"]}


class LoadParams(Params):
    study: str | None = Field(None, description="Vacío = el estudio activo")
    load: str | None = Field(None, description="Id de una carga que se quiere cambiar; vacío = añadir otra")
    faces: list[str] | None = Field(None, description="Dónde se aplica, repartida entre todas")
    kind: LoadKind | None = Field(None, description="force = N en total; pressure = MPa contra la cara (0,1 MPa = 1 bar); moment = N·m en total; "
                                  "clamp = N de apriete de un tornillo: da las caras de sus agujeros, o las dos caras que junta; move = mm que se la mueve, y se calcula con qué fuerza")
    value: float | None = Field(None, description="Magnitud en N, MPa, N·m o mm. 1 kg colgado son 9,81 N")
    direction: Annotated[Way | Vec3 | None, BeforeValidator(lambda v: v.removeprefix("+") if isinstance(v, str) else v)] = Field(
        None, description="Hacia dónde, en el mundo de ahora: x, -x, y, -y, z, -z, un vector, o push/pull = contra la cara / tirando. "
        "En un par, el eje de giro (mano derecha)")
    near: tuple[float, float, float, float] | None = Field(None, description="[x, y, z, radio] en el mundo: solo esa zona de las caras")
    name: str | None = Field(None, max_length=120)


@command("fea.set_load", "Cargar la pieza", kind="edit", examples=[
    {"kind": "force", "faces": ["f_9c8b7a6d"], "value": 50, "direction": "-z"}, {"kind": "pressure", "faces": ["f_1a2b3c4d"], "value": 0.4},
    {"load": "ld_1a2b3c4d", "value": 80}])
def set_load(ctx: Context, p: LoadParams) -> dict[str, Any]:
    """Añade o cambia una carga sobre caras: fuerza total (N), presión (MPa) o par (N·m). La fuerza se reparte por igual en el área:
    en un agujero con un tornillo o un eje la real aprieta solo un lado, así que cerca de él el resultado es orientativo.
    En una pieza de malla, las caras son sus zonas (los ids de Geometry.faces)."""
    study = get_study(ctx, p.study)
    part = ctx.part(study.part)
    if p.load:
        item = next((x for x in study.loads if x.id == p.load), None)
        if item is None:
            raise A3DError("condition_not_found", "Esa carga no existe.", status=404, details={"known": [x.id for x in study.loads]})
        if p.faces is not None:
            item.faces = _faces(ctx, study, p.faces)
        if p.kind and p.kind != item.kind and p.value is None:
            raise A3DError("params_invalid", "Al cambiar el tipo de carga hay que dar su valor: cambia la unidad.")
        kind = p.kind or item.kind
    else:
        if p.value is None:
            raise A3DError("params_invalid", "Falta la magnitud de la carga.", hint="Pasa `value` en N, MPa, N·m o mm.")
        kind = p.kind or "force"
        label = p.name or _name({"force": "Fuerza", "pressure": "Presión", "moment": "Par", "clamp": "Apriete", "move": "Movimiento"}[kind], [x.name for x in study.loads])
        item = Load(id=new_id("ld"), name=label, kind=kind, faces=_faces(ctx, study, p.faces), value=0, way="push" if kind in ("force", "move") else "z")
        study.loads = [*study.loads, item]
    item.kind = kind
    if p.value is not None:
        if p.value == 0:
            raise A3DError("params_invalid", "Una carga de cero no hace nada.", hint="Bórrala con fea.remove_condition.")
        item.value = p.value
    item.name = p.name or item.name
    if p.near:
        item.near = _near(study, part, kind, p.near)
    elif p.faces is not None or kind == "clamp":
        item.near = None
    if kind == "move" and study.joined:
        raise A3DError("params_invalid", "Mover una cara solo se calcula con una pieza sola.", hint="Con varias, usa una fuerza.")
    if kind == "clamp":
        item.value = abs(item.value)
        clamps(ctx.doc, study, item)
    if kind in ("pressure", "clamp"):
        item.direction = item.way = None
    else:
        way = p.direction or item.way or (tuple(item.direction) if item.direction else "push" if kind in ("force", "move") else "z")
        if p.direction is not None or p.faces is not None or item.direction is None or item.way in ("push", "pull"):
            item.direction, item.way = _direction(ctx, study, part, item.faces, way)
        if kind in ("force", "move") and item.value < 0:  # La magnitud siempre es positiva; el signo da la vuelta a la dirección.
            item.value = -item.value
            item.direction = tuple(-c for c in item.direction or (0, 0, 1))
            item.way = {"push": "pull", "pull": "push"}.get(item.way or "") or (item.way[1:] if (item.way or "").startswith("-") else f"-{item.way}" if item.way else None)
    study.loads = list(study.loads)
    _store(ctx, study)
    return {"load": next(x for x in describe(ctx.doc, study)["loads"] if x["id"] == item.id), "missing": describe(ctx.doc, study)["missing"]}


def clamps(doc: Document, study: Study, load: Load) -> tuple[np.ndarray, np.ndarray, float] | None:
    """Por dónde pasa el tornillo de un apriete: (punto, eje, radio bajo la cabeza) en el mundo. None = son dos caras planas enfrentadas."""
    found = [find_face(doc, study, ref) for ref in load.faces]
    if all(f.kind == "cylinder" and f.axis and f.axis_origin for _, f in found):
        part, first = found[0]
        axis, origin = to_world(part, first.axis), to_world(part, first.axis_origin) + np.array(part.pose.position)
        for owner, f in found:
            off = to_world(owner, f.axis_origin) + np.array(owner.pose.position) - origin
            if abs(float(to_world(owner, f.axis) @ axis)) < 0.999 or float(np.linalg.norm(off - (off @ axis) * axis)) > 0.5 * (f.radius or 1):
                raise A3DError("clamp_faces", "Esos agujeros no están en línea: un tornillo no los atraviesa todos.", status=422)
        return origin, axis, 1.7 * max(f.radius or 1 for _, f in found)
    if len(found) == 2 and all(f.kind == "plane" and f.normal for _, f in found):
        a, b = (to_world(owner, f.normal) for owner, f in found)
        if float(a @ b) < -0.99:
            return None
    raise A3DError("clamp_faces", "Un apriete necesita los agujeros por los que pasa el tornillo, o dos caras planas que miren hacia fuera, una por cada lado.", status=422)


def _direction(ctx: Context, study: Study, part: Part, faces: list[str], way: Any) -> tuple[Vec3, str | None]:
    if way in ("push", "pull"):
        total = np.zeros(3)
        for f in faces:
            owner, face = find_face(ctx.doc, study, f)
            if face.kind == "plane" and face.normal:
                total += to_part(part, to_world(owner, face.normal)) * face.area
        size = float(np.linalg.norm(total))
        if size < 1e-6:
            raise A3DError("no_normal", "Esas caras no son planas o apuntan a lados opuestos: no hay un «contra la cara» único.",
                           hint="Indica una dirección (x, -z, un vector) o usa una presión.")
        n = total / size * (-1 if way == "push" else 1)
        return tuple(n.tolist()), way  # type: ignore[return-value]
    v = np.array(WAYS[way] if isinstance(way, str) else way, float)
    size = float(np.linalg.norm(v))
    if size < 1e-9:
        raise A3DError("params_invalid", "La dirección no puede ser cero.")
    return tuple(to_part(part, v / size).tolist()), way if isinstance(way, str) else None  # type: ignore[return-value]


class RemoveParams(Params):
    study: str | None = Field(None, description="Vacío = el estudio activo")
    ids: list[str] = Field(min_length=1, description="Fijaciones y cargas que se quitan")


@command("fea.remove_condition", "Quitar fijación o carga", kind="edit")
def remove(ctx: Context, p: RemoveParams) -> dict[str, Any]:
    """Quita fijaciones o cargas de un estudio."""
    study = get_study(ctx, p.study)
    known = {c.id for c in [*study.fixtures, *study.loads]}
    if lost := [i for i in p.ids if i not in known]:
        raise A3DError("condition_not_found", "Esa fijación o carga no existe.", status=404, details={"unknown": lost, "known": sorted(known)})
    study.fixtures = [f for f in study.fixtures if f.id not in p.ids]
    study.loads = [x for x in study.loads if x.id not in p.ids]
    _store(ctx, study)
    return {"removed": len(p.ids), "missing": describe(ctx.doc, study)["missing"]}


def tilt(v: np.ndarray) -> str:
    """Eje del mundo más parecido, para explicar hacia dónde se escapa una pieza."""
    k = int(np.argmax(np.abs(v)))
    return "XYZ"[k] if abs(v[k]) > 0.94 * math.sqrt(float(v @ v)) else "inclinado"
