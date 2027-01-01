"""Comandos joints.*: crear, editar, borrar, listar y mover juntas."""

from __future__ import annotations

from typing import Any, Literal

import numpy as np
from pydantic import Field, field_validator

from ...core.bus import Context, Params, command
from ...core.errors import A3DError, NotFound
from ...core.models import Coupling, Document, FaceRef, Joint, JointType, Limits, Motor, Spring, Vec3
from ...core.project import new_id
from .clutch import clutches
from .hardware import Link, idle_leaves, is_hardware, settle
from .kinematics import DOFS, UNIT, WORLD, Mechanism, inverse, limits_of, matrix_pose, pose_matrix

TYPE_NAME = {"fixed": "Unión fija", "revolute": "Bisagra", "slider": "Deslizador", "cylindrical": "Cilíndrica",
             "ball": "Rótula", "planar": "Plana", "pin_slot": "Pasador en ranura"}


def get_joint(doc: Document, jid: str) -> Joint:
    if jid not in doc.joints:
        raise NotFound("joint", jid, list(doc.joints))
    return doc.joints[jid]


def validate(doc: Document, j: Joint) -> list[str]:
    """Rechaza juntas imposibles. Devuelve avisos sobre las que son legales pero sospechosas."""

    def bad(code: str, message: str, hint: str) -> A3DError:
        return A3DError(code, message, hint=hint, details={"joint": j.name})

    if j.parent == j.child:
        raise bad("joint_same_part", "Una junta necesita dos piezas distintas.", "Elige otra base, o el suelo.")
    if j.type == "pin_slot":
        if j.axis2 is None:
            raise bad("joint_axis2", "La junta de pasador en ranura necesita `axis2`, la dirección de la ranura.",
                      "Indica un vector perpendicular al eje del pasador.")
        if abs(float(np.dot(j.axis, j.axis2))) > 0.02:
            raise bad("joint_axis2", "La ranura tiene que ser perpendicular al eje del pasador.", "Corrige `axis` o `axis2`.")
    if j.type == "planar" and j.axis2 is not None and abs(float(np.dot(j.axis, j.axis2))) > 0.99:
        raise bad("joint_axis2", "`axis2` no puede ser paralelo a la normal del plano.", "Usa una dirección contenida en el plano.")
    if j.limits2 is not None and j.type not in ("cylindrical", "pin_slot", "planar"):
        raise bad("joint_limits", f"Una junta de tipo {TYPE_NAME[j.type].lower()} solo tiene un límite.", "Quita `limits2`.")
    if j.type == "fixed" and (j.limits or j.motor):
        raise bad("joint_fixed", "Una unión fija no se mueve: no admite límites ni motor.", "Quítalos o cambia el tipo.")
    if j.type == "ball" and j.motor:
        raise bad("joint_motor", "Las rótulas no admiten motor.", "Usa una bisagra si el giro es en un solo eje.")
    if j.spring and j.type in ("fixed", "ball"):
        raise bad("joint_spring", "Un muelle necesita una junta que gire o avance en una dirección.", "Quítalo, o usa una bisagra o un deslizamiento.")
    notes = []
    for other in doc.joints.values():
        if other.id != j.id and {other.parent, other.child} == {j.parent, j.child}:
            notes.append(f"«{other.name}» ya une estas dos piezas.")
    trial = doc.model_copy(update={"joints": {**doc.joints, j.id: j}})
    mech = Mechanism.build(trial)
    if j.type != "fixed" and any(k.id == j.id for k in mech.locked):
        raise bad("joint_locked", "Esas dos piezas ya están unidas rígidamente, así que la junta no podría moverse.",
                  "Borra antes la unión fija que las une.")
    if j.type == "fixed" and any(k.type != "fixed" for k in mech.locked):
        frozen = [k.name for k in mech.locked]
        notes.append("Con esta unión dejan de moverse: " + ", ".join(f"«{n}»" for n in frozen) + ".")
    if mech.cuts:
        c = mech.component[mech.body_of[j.child]]
        if any(mech.component[mech.body_of[k.child]] == c for k in mech.cuts) and mech.mobility(c) == 0:
            notes.append("El mecanismo queda bloqueado: sus juntas forman un lazo que no puede moverse.")
    return notes


def describe(mech: Mechanism, j: Joint) -> dict[str, Any]:
    doc = mech.doc
    out: dict[str, Any] = j.model_dump()
    out["parent_name"] = doc.parts[j.parent].name if j.parent else "Suelo"
    out["child_name"] = doc.parts[j.child].name
    out["values"] = [round(v, 4) for v in mech.values(j)] if j.type != "fixed" else []
    out["units"] = [UNIT[k] for k in DOFS[j.type]]
    if gap := mech.detached(j):
        out["detached"] = {"mm": round(gap[0], 3), "deg": round(gap[1], 3)}
    if mech.cuts and mech.in_loop(j):
        out["in_loop"] = True
    return out


def refresh_values(doc: Document) -> None:
    """`value` es una copia cómoda del grado principal: se recalcula desde las poses."""
    mech = Mechanism.build(doc)
    for j in doc.joints.values():
        if j.type != "fixed" and not any(k.id == j.id for k in mech.locked):
            value = round(mech.values(j)[0], 6)
            if value != j.value:
                j.value = value + 0.0


def _from_face(ctx: Context, ref: FaceRef) -> tuple[np.ndarray, np.ndarray]:
    """Origen y eje de una cara, en el mundo y en la pose actual."""
    part = ctx.part(ref.part)
    faces = ctx.doc.geometries[part.geometry].faces
    face = next((f for f in faces if f.id == ref.face), None)
    if face is None:
        raise NotFound("face", ref.face, [f.id for f in faces])
    center = np.array(face.center)
    if face.axis and face.axis_origin:
        a, o = np.array(face.axis), np.array(face.axis_origin)
        origin, axis = o + a * ((center - o) @ a), a
    elif face.kind == "sphere" and face.axis_origin:
        origin, axis = np.array(face.axis_origin), np.array([0.0, 0.0, 1.0])
    elif face.normal:
        origin, axis = center, np.array(face.normal)
    else:
        raise A3DError("face_no_axis", "De esa cara no se puede sacar un eje.", hint="Elige un agujero, un cilindro o una cara plana.")
    m = pose_matrix(part.pose)
    return m[:3, :3] @ origin + m[:3, 3], m[:3, :3] @ axis


class SuggestParams(Params):
    child: str = Field(description="Pieza que se movería")
    parent: str | None = Field(None, description="Pieza base; null = suelo")


@command("joints.suggest", "Proponer ejes", targets=lambda p: [x for x in (p.parent, p.child) if x],
         examples=[{"child": "p_puerta", "parent": "p_marco"}])
def suggest(ctx: Context, p: SuggestParams) -> dict[str, Any]:
    """Busca en la geometría dónde podría ir una junta entre dos piezas: cilindros con el mismo eje y caras planas apoyadas.
    Hasta 8 opciones, la más probable primero, con `origin` y `axis` listos para joints.create."""
    child = ctx.part(p.child)
    cyl, flat = _features(ctx.doc, child)
    options: list[dict[str, Any]] = []
    if p.parent:
        other_cyl, other_flat = _features(ctx.doc, ctx.part(p.parent))
        for o, a, r, area in cyl:
            for o2, a2, r2, _ in other_cyl:
                if abs(a @ a2) > 0.9999 and np.linalg.norm(np.cross(o2 - o, a)) < 0.1 and abs(r - r2) <= max(0.6, 0.1 * r):
                    options.append({"type": "revolute", "why": "shared_axis", "diameter": 2 * r, "origin": o, "axis": a, "rank": 2 + area})
        for o, a, area in flat:
            for o2, a2, area2 in other_flat:
                if a @ a2 < -0.9999 and abs((o2 - o) @ a) < 0.05:
                    options.append({"type": "planar", "why": "touching_faces", "origin": o, "axis": a, "rank": min(1, 1e-6 * min(area, area2))})
    if not any(x["why"] == "shared_axis" for x in options):
        options += [{"type": "revolute", "why": "own_axis", "diameter": 2 * r, "origin": o, "axis": a, "rank": 1 + 1e-6 * area} for o, a, r, area in cyl]
    out: list[dict[str, Any]] = []
    for x in sorted(options, key=lambda x: -x["rank"]):
        # Un mismo eje suele tener varias caras: agujero, avellanado, media caña.
        if any(y["why"] == x["why"] and abs(np.dot(y["axis"], x["axis"])) > 0.9999
               and np.linalg.norm(np.cross(np.subtract(x["origin"], y["origin"]), x["axis"]) if x["why"] != "touching_faces"
                                  else [np.dot(np.subtract(x["origin"], y["origin"]), x["axis"])]) < 0.1 for y in out):
            continue
        item = {k: v for k, v in x.items() if k != "rank"}
        item["origin"], item["axis"] = ([round(float(v), 5) + 0.0 for v in item[k]] for k in ("origin", "axis"))
        if "diameter" in item:
            item["diameter"] = round(item["diameter"], 3)
        out.append(item)
        if len(out) == 8:
            break
    return {"options": out}


def _features(doc: Document, part: Any) -> tuple[list[Any], list[Any]]:
    """Cilindros (punto, eje, radio, área) y planos (punto, normal, área) de una pieza, en el mundo y en su pose actual."""
    m = pose_matrix(part.pose)
    r, t = m[:3, :3], m[:3, 3]
    cyl, flat = [], []
    for f in doc.geometries[part.geometry].faces:
        c = r @ np.array(f.center) + t
        if f.kind == "cylinder" and f.axis and f.axis_origin and f.radius:
            a, o = r @ np.array(f.axis), r @ np.array(f.axis_origin) + t
            cyl.append((o + a * ((c - o) @ a), a, f.radius, f.area))
        elif f.kind == "plane" and f.normal:
            flat.append((c, r @ np.array(f.normal), f.area))
    return sorted(cyl, key=lambda x: -x[3])[:60], sorted(flat, key=lambda x: -x[2])[:60]


def _ground(parent: Any) -> Any:
    """Un texto vacío es el suelo, igual que null."""
    return parent or None


class CreateParams(Params):
    _floor = field_validator("parent", mode="before")(_ground)

    type: JointType = Field(description="fixed une sin movimiento; revolute gira; slider avanza; cylindrical gira y avanza; "
                                        "ball gira en todas direcciones; planar se desliza sobre un plano; pin_slot gira y corre por una ranura")
    child: str = Field(description="Pieza que se mueve")
    parent: str | None = Field(None, description="Pieza base; null = suelo")
    origin: Vec3 | None = Field(None, description="Punto de la junta en el mundo, mm, con las piezas donde están ahora. Si falta se toma de `face`")
    axis: Vec3 | None = Field(None, description="Eje de giro o avance en el mundo; en planar, la normal. Si falta se toma de `face` o es Z")
    axis2: Vec3 | None = Field(None, description="pin_slot: dirección de la ranura. planar: primera dirección de avance")
    face: FaceRef | None = Field(None, description="Cara de la que tomar origen y eje: agujero, cilindro o plano")
    name: str | None = Field(None, max_length=120)
    limits: Limits | None = Field(None, description="Del primer grado de libertad: grados en giros, mm en avances; 0 es la posición actual")
    limits2: Limits | None = Field(None, description="Del segundo: mm en cylindrical, pin_slot y planar")
    damping: float = Field(0.0, ge=0, description="N·m·s/rad en giros, N·s/m en avances")
    friction: float = Field(0.0, ge=0, description="N·m en giros, N en avances")
    motor: Motor | None = None
    spring: Spring | None = Field(None, description="Muelle: gatillos, pinzas, retornos")


@command("joints.create", "Crear junta", kind="edit", targets=lambda p: [x for x in (p.parent, p.child) if x], examples=[
    {"type": "revolute", "parent": "p_base", "child": "p_puerta", "face": {"part": "p_base", "face": "f_1a2b3c4d"}},
    {"type": "slider", "parent": "p_guia", "child": "p_carro", "origin": [0, 0, 24], "axis": [1, 0, 0], "limits": {"lower": 0, "upper": 80}}])
def create(ctx: Context, p: CreateParams) -> dict[str, Any]:
    """Crea una junta entre dos piezas, o entre una pieza y el suelo, tal como están colocadas ahora: esa posición es el cero.
    Origen y ejes en coordenadas del mundo (mm). Lo más fiable es indicar `face` con el agujero o eje real.
    Para que un ensamble no caiga al simular, une una pieza al suelo con una junta fixed sin `parent`."""
    child = ctx.part(p.child)
    parent = ctx.part(p.parent) if p.parent else None
    if p.parent == p.child:
        raise A3DError("joint_same_part", "Una junta necesita dos piezas distintas.", hint="Elige otra base, o el suelo.")
    origin = np.array(p.origin, float) if p.origin else None
    axis = np.array(p.axis, float) if p.axis else None
    if p.face:
        fo, fa = _from_face(ctx, p.face)
        origin, axis = fo if origin is None else origin, fa if axis is None else axis
    if origin is None:
        if p.type == "fixed":
            g = ctx.doc.geometries[child.geometry]
            m = pose_matrix(child.pose)
            origin = m[:3, :3] @ np.array(g.center_of_mass) + m[:3, 3]
        else:
            raise A3DError("joint_origin", "Falta el punto de la junta.", hint="Indica `origin` o una cara con `face`.")
    axis = np.array([0.0, 0.0, 1.0]) if axis is None else axis
    if np.linalg.norm(axis) < 1e-9:
        raise A3DError("joint_axis", "El eje no puede ser cero.", hint="Da una dirección, como [0, 0, 1].", status=422)

    base = pose_matrix(parent.pose) @ inverse(pose_matrix(parent.home)) if parent else np.eye(4)
    move = pose_matrix(child.pose) @ inverse(pose_matrix(child.home))
    rel = inverse(base) @ move
    notes: list[str] = []
    if np.abs(rel - np.eye(4)).max() > 1e-6:
        base = _adopt(ctx.doc, p.parent, p.child, rel, base, notes)
    back = inverse(base)
    to_home = lambda v: tuple(float(x) for x in back[:3, :3] @ np.array(v, float))  # noqa: E731
    j = Joint(id=new_id("j"), name=p.name or f"{TYPE_NAME[p.type]}: {child.name}", type=p.type, parent=p.parent, child=p.child,
              origin=tuple(float(x) for x in back[:3, :3] @ origin + back[:3, 3]), axis=to_home(axis),
              axis2=to_home(p.axis2) if p.axis2 else None, limits=p.limits, limits2=p.limits2,
              damping=p.damping, friction=p.friction, motor=p.motor, spring=p.spring)
    notes += validate(ctx.doc, j)
    ctx.doc.joints[j.id] = j
    refresh_values(ctx.doc)
    return {"joint": describe(Mechanism.build(ctx.doc), j), "warnings": notes}


def _adopt(doc: Document, parent: str | None, child: str, rel: np.ndarray, base: np.ndarray, notes: list[str]) -> np.ndarray:
    """Las piezas se movieron desde su referencia: su posición actual pasa a ser la de montaje (`home`)."""
    mech = Mechanism.build(doc)
    a, b = mech.component[mech.body_of[parent]], mech.component[mech.body_of[child]]
    if a == b:
        gap = float(np.linalg.norm(rel[:3, 3]))
        raise A3DError("joint_not_home", "Estas piezas ya pertenecen al mismo mecanismo y no están en su posición de montaje.",
                       hint="Usa joints.reset y vuelve a crear la junta.", details={"offset_mm": gap})
    if b == mech.component[WORLD]:  # El hijo ya está sujeto al suelo: se adapta la base.
        side, shift, base = a, inverse(rel), base @ rel
    else:
        side, shift = b, rel
    r = shift[:3, :3]
    for body, comp in enumerate(mech.component):
        if comp == side:
            for pid in mech.bodies[body]:
                doc.parts[pid].home = matrix_pose(shift @ pose_matrix(doc.parts[pid].home))
    for j in doc.joints.values():
        if mech.component[mech.body_of[j.child]] == side:
            j.origin = tuple(float(x) for x in r @ np.array(j.origin) + shift[:3, 3])
            j.axis = tuple(float(x) for x in r @ np.array(j.axis))
            if j.axis2:
                j.axis2 = tuple(float(x) for x in r @ np.array(j.axis2))
    notes.append("La posición actual de las piezas pasa a ser su posición de montaje.")
    return base


class UpdateParams(Params):
    _floor = field_validator("parent", mode="before")(_ground)

    joint: str
    name: str | None = Field(None, min_length=1, max_length=120)
    type: JointType | None = None
    parent: str | None = Field(None, description="Envía null para unirla al suelo")
    child: str | None = None
    origin: Vec3 | None = Field(None, description="mm, en el mundo con las piezas en su posición de montaje")
    axis: Vec3 | None = None
    axis2: Vec3 | None = None
    face: FaceRef | None = Field(None, description="Toma origen y eje de esta cara, tal como está ahora la pieza")
    limits: Limits | None = Field(None, description="Envía null para quitarlos")
    limits2: Limits | None = None
    damping: float | None = Field(None, ge=0)
    friction: float | None = Field(None, ge=0)
    motor: Motor | None = Field(None, description="Envía null para quitarlo")
    spring: Spring | None = Field(None, description="Envía null para quitarlo")


@command("joints.update", "Editar junta", kind="edit", targets=lambda p: [x for x in (p.parent, p.child) if x], examples=[
    {"joint": "j_1a2b3c4d", "limits": {"lower": -90, "upper": 90}},
    {"joint": "j_1a2b3c4d", "motor": {"kind": "velocity", "target": 360, "max_force": 2}},
    {"joint": "j_1a2b3c4d", "spring": {"stiffness": 0.5, "rest": -8}}])
def update(ctx: Context, p: UpdateParams) -> dict[str, Any]:
    """Cambia los campos enviados de una junta. `limits`, `limits2`, `motor`, `spring`, `axis2` y `parent` aceptan null para quitarlos."""
    j = get_joint(ctx.doc, p.joint)
    clearable = {"parent", "axis2", "limits", "limits2", "motor", "spring"}
    data = j.model_dump()
    if p.face:
        origin, axis = _from_face(ctx, p.face)
        base = ctx.part(data["parent"]) if data["parent"] else None
        back = pose_matrix(base.home) @ inverse(pose_matrix(base.pose)) if base else np.eye(4)
        data["origin"], data["axis"] = (back[:3, :3] @ origin + back[:3, 3]).tolist(), (back[:3, :3] @ axis).tolist()
    if any(v is not None and np.linalg.norm(v) < 1e-9 for v in (p.axis, p.axis2)):
        raise A3DError("joint_axis", "El eje no puede ser cero.", hint="Da una dirección, como [0, 0, 1].", status=422)
    for name in p.model_fields_set - {"joint", "face"}:
        value = getattr(p, name)
        if value is not None or name in clearable:
            data[name] = value
    if data["parent"]:
        ctx.part(data["parent"])
    ctx.part(data["child"])
    if p.type and p.type != j.type:
        # Lo que no tiene sentido en el tipo nuevo se quita en vez de dar error.
        if p.type == "fixed":
            data["limits"] = data["motor"] = data["spring"] = None
        if p.type == "ball":
            data["motor"] = data["spring"] = None
        if p.type not in ("cylindrical", "pin_slot", "planar"):
            data["limits2"] = None
        if (DOFS[p.type][:1] != DOFS[j.type][:1]) and "limits" not in p.model_fields_set:
            data["limits"] = None  # grados y mm no son intercambiables
        if (DOFS[p.type][:1] != DOFS[j.type][:1]) and "spring" not in p.model_fields_set:
            data["spring"] = None
    new = Joint.model_validate(data)
    ctx.doc.joints[j.id] = new
    notes = validate(ctx.doc, new)
    if DOFS[new.type][:1] != DOFS[j.type][:1] and any(j.id in (c.first, c.second) for c in ctx.doc.couplings.values()):
        ctx.doc.couplings = {k: c for k, c in ctx.doc.couplings.items() if j.id not in (c.first, c.second)}
        notes.append("Al cambiar el tipo se quitó su acople con otras juntas.")
    refresh_values(ctx.doc)
    mech = Mechanism.build(ctx.doc)
    lim = limits_of(new)[0] if new.type != "fixed" else None
    if lim and not lim.lower - 1e-6 <= new.value <= lim.upper + 1e-6:
        notes.append(f"Ahora está en {new.value:.4g}, fuera de los límites nuevos.")
    return {"joint": describe(mech, new), "warnings": notes}


class DeleteParams(Params):
    joints: list[str] = Field(min_length=1)


@command("joints.delete", "Borrar juntas", kind="edit", examples=[{"joints": ["j_1a2b3c4d"]}])
def delete(ctx: Context, p: DeleteParams) -> dict[str, Any]:
    """Borra juntas. Las piezas se quedan donde están y quedan sueltas entre sí."""
    for jid in p.joints:
        get_joint(ctx.doc, jid)
    for jid in set(p.joints):
        del ctx.doc.joints[jid]
    ctx.doc.drop_loose_couplings()
    return {"deleted": len(set(p.joints))}


class CoupleParams(Params):
    first: str
    second: str
    ratio: float | None = Field(None, description="Avance de second por cada grado o mm de first; negativo = al revés. null las suelta")
    kind: Literal["gear", "rack", "screw", "belt", "ratio"] = "ratio"
    radius: float | None = Field(None, gt=0, description="mm, polea de first; solo belt")
    backlash: float | None = Field(None, ge=0, description="Juego total, en lo que mide second; 0 lo quita")
    loss: float | None = Field(None, ge=0, lt=0.9, description="Parte del esfuerzo que se pierde rozando; 0 la quita")


@command("joints.couple", "Acoplar juntas", kind="edit", examples=[{"first": "j_1a2b3c4d", "second": "j_5e6f7a8b", "ratio": -0.5, "kind": "gear"}])
def couple(ctx: Context, p: CoupleParams) -> dict[str, Any]:
    """Liga dos juntas: mover una mueve la otra, también en la física. Ruedas de 20 y 40 dientes: -0.5; husillo de paso 2 mm: 2/360."""
    doc, a, b = ctx.doc, get_joint(ctx.doc, p.first), get_joint(ctx.doc, p.second)
    if a.id == b.id:
        raise A3DError("couple_same", "Una junta no se acopla consigo misma.", hint="Elige dos juntas.")
    old = next((c for c in doc.couplings.values() if {c.first, c.second} == {a.id, b.id}), None)
    if p.ratio is None:
        if old is None:
            raise A3DError("couple_none", f"«{a.name}» y «{b.name}» no están acopladas.", hint="Los acoples están en joints.list.")
        if p.backlash is not None or p.loss is not None:  # Se pide cambiar el juego, no soltarlas
            old.backlash = (p.backlash if p.backlash is not None else old.backlash) or None
            old.loss = (p.loss if p.loss is not None else old.loss) or None
            return {"coupling": old.model_dump()}
        del doc.couplings[old.id]
        return {"coupling": None}
    for j in (a, b):
        if j.type in ("fixed", "ball"):
            raise A3DError("couple_type", f"«{j.name}» no tiene un giro o un avance que acoplar.", hint="Usa una junta de giro, de avance o cilíndrica.")
    if not np.isfinite(p.ratio) or abs(p.ratio) < 1e-9:
        raise A3DError("couple_ratio", "La relación no puede ser cero.", hint="Para soltarlas, repite sin ratio.")
    link = Coupling(id=old.id if old else new_id("k"), name=old.name if old else f"{a.name} y {b.name}", kind=p.kind, first=a.id, second=b.id, ratio=p.ratio,
                    radius=p.radius, pressure=old.pressure if old else None, teeth=old.teeth if old else None,
                    backlash=(p.backlash if p.backlash is not None else old and old.backlash) or None, loss=(p.loss if p.loss is not None else old and old.loss) or None)
    doc.couplings[link.id] = link
    if clash := contradiction(doc):
        raise A3DError("couple_loop", f"Ese acople contradice a «{clash.name}»: las juntas tendrían que moverse a dos velocidades a la vez.",
                       hint="Revisa el signo y la relación. No se ha cambiado nada.")
    mech = Mechanism.build(doc, prefer=a.id)
    if a.value or b.value:  # Se mide desde el montaje: la segunda va adonde le toca
        t, q = mech.solve(a, mech.values(a))
        mech.apply(t)
        for jid, v in q.items():
            doc.joints[jid].value = round(v[0], 6) + 0.0
    return {"coupling": link.model_dump()}


def contradiction(doc: Document) -> Coupling | None:
    """El acople que no cuadra con los demás, si lo hay: en un lazo, la relación tiene que volver a ser la misma."""
    speed: dict[str, float] = {}
    for start in doc.couplings.values():
        if start.first in speed:
            continue
        speed[start.first] = 1.0
        queue = [start.first]
        while queue:
            here = queue.pop()
            for c in doc.couplings.values():
                if here in (c.first, c.second):
                    other, v = (c.second, speed[here] * c.ratio) if here == c.first else (c.first, speed[here] / c.ratio)
                    if other not in speed:
                        speed[other] = v
                        queue.append(other)
                    elif abs(speed[other] - v) > 1e-6 * abs(v):
                        return c
    return None


class HardwareParams(Params):
    parts: list[str] = Field([], max_length=2000, description="Qué piezas son tornillería. Vacío = las que lo dicen en su nombre")


@command("joints.fix_hardware", "Fijar la tornillería", kind="edit", examples=[{}, {"parts": ["p_1a2b3c4d"]}])
def fix_hardware(ctx: Context, p: HardwareParams) -> dict[str, Any]:
    """Fija las juntas de tornillos, tuercas, arandelas, pasadores y rodamientos cuyo giro no mueve nada más, como las que llegan de muchos CAD. El mecanismo se mueve igual.
    No toca juntas con motor, límites o en uso. `doubtful` = piezas pequeñas que también giran sueltas: míralas y, si son tornillería, repite con `parts`."""
    doc = ctx.doc
    for x in p.parts:
        ctx.part(x)
    rest = doc.model_dump_json(exclude={"joints"})
    links = [Link(j.id, j.type, j.parent, j.child, j.origin, j.axis, bool(j.motor or j.limits or j.limits2) or f'"{j.id}"' in rest) for j in doc.joints.values()]
    hardware = set(p.parts) or {x.id for x in doc.parts.values() if is_hardware(x.name)}
    found = settle(links, hardware)
    shift = lambda x: np.eye(4) if x is None else pose_matrix(doc.parts[x].pose) @ inverse(pose_matrix(doc.parts[x].home))  # noqa: E731
    before = Mechanism.build(doc)
    for jid, holder in found.items():
        j = doc.joints[jid]
        loose = j.child if holder == j.parent else j.parent
        move = shift(holder)
        for x in before.bodies[before.body_of[loose]]:  # Lo que giró de más vuelve a su sitio
            if x in hardware:
                doc.parts[x].pose = matrix_pose(move @ pose_matrix(doc.parts[x].home))
        j.type, j.axis2, j.value, j.damping, j.friction, j.spring = "fixed", None, 0.0, 0.0, 0.0, None
    refresh_values(doc)
    total = sum(g.volume for g in (doc.geometries[x.geometry] for x in doc.parts.values()))
    doubtful = [x for x in dict.fromkeys(idle_leaves(links, found)) if x not in hardware and doc.geometries[doc.parts[x].geometry].volume < 0.01 * total]
    ctx.label = f"Fijar la tornillería ({len(found)})"
    return {"fixed": len(found), "joints": [doc.joints[x].name for x in found][:60], "moving_left": sum(j.type != "fixed" for j in doc.joints.values()),
            "doubtful": [{"part": x, "name": doc.parts[x].name} for x in doubtful[:30]]}


@command("joints.list", "Listar juntas")
def list_(ctx: Context) -> dict[str, Any]:
    """Juntas con sus valores actuales (grados o mm, según `units`), si alguna pieza está separada de su junta
    (`detached`), si forma parte de un lazo cerrado y qué piezas no están unidas a nada. Como IA, las uniones fijas
    sin problemas vienen aparte y resumidas, en `fixed`, y `count` dice cuántas hay en total."""
    mech = Mechanism.build(ctx.doc)
    used = {x for j in ctx.doc.joints.values() for x in (j.parent, j.child)}
    rows = [describe(mech, j) for j in ctx.doc.joints.values()]
    short = [r for r in rows if ctx.actor == "agent" and r["type"] == "fixed" and "detached" not in r]
    return {
        "count": len(rows),
        "joints": [r for r in rows if r not in short],
        **({"fixed": [{k: r[k] for k in ("id", "name", "parent", "child")} for r in short]} if short else {}),
        **({"couplings": [c.model_dump() for c in ctx.doc.couplings.values()]} if ctx.doc.couplings else {}),
        **({"clutches": [*held.values()]} if (held := clutches(ctx.doc)) else {}),
        "rigid_groups": [ids for ids in mech.bodies if len(ids) > 1],
        "loose_parts": [pid for pid in ctx.doc.parts if pid not in used],
        "grounded": any(j.parent is None for j in ctx.doc.joints.values()),
    }


class SetValueParams(Params):
    joint: str
    value: float = Field(description="Grados en giros, mm en avances; 0 es la posición de montaje")
    others: list[float] | None = Field(None, description="Demás grados de libertad: avance en mm (cylindrical, pin_slot); "
                                                         "segundo avance y giro (planar); si faltan, no cambian")


@command("joints.set_value", "Mover junta", kind="edit", merge=True, examples=[{"joint": "j_jaw", "value": -20}])
def set_value(ctx: Context, p: SetValueParams) -> dict[str, Any]:
    """Coloca una junta en un valor y mueve con ella todas las piezas que dependen, también en mecanismos de lazo cerrado.
    Respeta los límites. No simula fuerzas ni choques: para eso usa motion.simulate."""
    j = get_joint(ctx.doc, p.joint)
    kinds = DOFS[j.type]
    if not kinds:
        raise A3DError("joint_fixed", f"«{j.name}» es una unión fija: no se puede mover.")
    mech = Mechanism.build(ctx.doc, prefer=j.id)
    if any(k.id == j.id for k in mech.locked):
        raise A3DError("joint_locked", f"«{j.name}» une piezas que ya están fijas entre sí.", hint="Borra la unión fija que sobra.")
    target = mech.values(j)
    target[0] = p.value
    for i, v in enumerate(p.others or []):
        if i + 1 >= len(target):
            raise A3DError("params_invalid", f"«{j.name}» solo tiene {len(target)} grado(s) de libertad.")
        target[i + 1] = v
    _check_limits(j, target)
    t, q = mech.solve(j, target)
    for k in ctx.doc.joints.values():
        if k.id in q and k.id != j.id:
            _check_limits(k, q[k.id], driven=j)
    moved = mech.apply(t)
    for jid, values in q.items():
        ctx.doc.joints[jid].value = round(values[0], 6) + 0.0
    ctx.label = f"Mover «{j.name}»"
    return {"joint": j.id, "value": round(target[0], 4), "moved_parts": moved,
            "other_joints": {k: round(v[0], 4) for k, v in q.items() if k != j.id}}


def _check_limits(j: Joint, q: list[float], driven: Joint | None = None) -> None:
    for v, lim, kind in zip(q, limits_of(j), DOFS[j.type], strict=True):
        if lim and not lim.lower - 1e-3 <= v <= lim.upper + 1e-3:
            unit = "°" if kind == "r" else " mm"
            message = f"«{j.name}» admite de {lim.lower:g} a {lim.upper:g}{unit}"
            message += f" y ese valor de «{driven.name}» la llevaría a {v:.4g}{unit}." if driven else f"; pediste {v:g}{unit}."
            raise A3DError("joint_limit", message, hint="Elige un valor dentro del rango o cambia los límites con joints.update.",
                           details={"joint": j.id, "lower": lim.lower, "upper": lim.upper, "value": v})


@command("joints.reset", "Volver a la posición de montaje", kind="edit")
def reset(ctx: Context) -> dict[str, Any]:
    """Devuelve a cero todas las juntas: cada pieza unida por juntas vuelve a su posición de montaje."""
    used = {x for j in ctx.doc.joints.values() for x in (j.parent, j.child) if x}
    moved = [pid for pid in used if ctx.doc.parts[pid].pose != ctx.doc.parts[pid].home]
    for pid in moved:
        ctx.doc.parts[pid].pose = ctx.doc.parts[pid].home.model_copy()
    for j in ctx.doc.joints.values():
        j.value = 0.0
    return {"moved_parts": sorted(moved)}
