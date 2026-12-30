"""Importar STEP con jerarquía, nombres, colores e instancias, y aplicar el JSON que lo acompaña."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Any, Literal

import numpy as np
from build123d import Compound, Shape
from nanocct.BinTools import BinTools
from nanocct.gp import gp_Trsf
from nanocct.TopoDS import TopoDS_Iterator, TopoDS_Shape
from pydantic import Field, ValidationError

from ...core import memory
from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from ...core.models import Document, Group, InputManifest, Joint, Material, Part, Pose, Step
from ...core.project import Project, new_id
from ..assembly import drop
from ..assembly.bounds import world_bounds
from ..motion.kinematics import matrix_pose, pose_matrix
from . import meshes as meshes  # noqa: F401  registra import.mesh
from .matching import Leaf, Resolver, assign_names, build_tree
from .revise import apply as revision_apply
from .revise import keep_choices, remember

WORKER = Path(__file__).with_name("worker.py")
HEAVY_TRIANGLES = 3_000_000
MAX_JSON = 20_000_000
STAGES = {"read": "Leyendo el STEP", "transfer": "Reconstruyendo la geometría", "tree": "Ordenando las piezas",
          "write": "Ordenando las piezas"}
FAILS = {
    "damaged": ("step_invalid", "El STEP está dañado o incompleto.",
                "Vuelve a exportarlo desde tu programa de CAD (AP214 o AP242) y prueba otra vez."),
    "no_geometry": ("step_no_geometry", "El STEP no contiene sólidos ni superficies.",
                    "Al exportar, incluye los cuerpos sólidos y no solo bocetos o curvas."),
    "too_many": ("step_too_large", "El STEP tiene demasiadas piezas (más de 50 000).", "Expórtalo por subconjuntos."),
}


class ImportParams(Params):
    path: str = Field(description="Archivo .step o .stp dentro de las carpetas permitidas")
    manifest: str | None = Field(None, description="JSON de entrada con materiales, juntas y pasos (contracts/input.schema.json)")
    discard: bool = Field(False, description="Con mode=replace, descartar los cambios sin guardar del proyecto abierto")
    mode: Literal["replace", "merge", "revise"] = Field(
        "replace", description="replace abre un proyecto nuevo; merge añade las piezas al proyecto abierto; revise actualiza las piezas "
        "del proyecto abierto con otra versión del mismo diseño, sin perder materiales, juntas, pasos ni estudios")
    up: Literal["x", "y", "z"] | None = Field(None, description="Eje que apunta hacia arriba en el STEP: lo pone de pie, porque aquí es z. Vacío = el del JSON, o z")
    drop_missing: bool = Field(False, description="Con mode=revise, borrar las piezas que ya no vienen en el archivo. Por defecto se quedan y se listan")


@command("import.step", "Importar STEP", kind="control", job=True, examples=[
    {"path": "subidas/u_1a2b3c4d/soporte.step", "manifest": "subidas/u_1a2b3c4d/soporte.json"},
    {"path": "tornillo.step", "mode": "merge"},
    {"path": "subidas/u_9f8e7d6c/soporte_v2.step", "mode": "revise"},
])
def import_step_file(ctx: Context, p: ImportParams) -> dict[str, Any]:
    """Importa un ensamble STEP conservando jerarquía, nombres, colores, posiciones e instancias repetidas.

    Las unidades del archivo se convierten a mm y las coordenadas no se tocan: usa parts.drop_to_plane si quieres
    apoyarlo sobre el plano. Lo que el JSON pida y no exista en el STEP llega en `warnings`; léelos siempre.
    Una pieza con varios cuerpos se separa en una pieza por cuerpo.
    Con `mode: revise` el CAD manda en la forma y la posición, y el proyecto en todo lo demás. `revision` dice qué cambió: lee siempre
    `missing`, `suspect_joints` y `faces_lost`, porque ahí hay algo que decidir. Los resultados de resistencia y las comprobaciones
    de antes quedan desfasados. Se deshace de un solo paso.
    """
    app = ctx.app
    project, revision = app.project, app.project.revision
    if p.mode == "replace" and project.dirty and not p.discard:
        raise _unsaved()
    source = app.resolve(p.path, suffixes=(".step", ".stp"), base="")
    manifest = _read_manifest(app.resolve(p.manifest, suffixes=(".json",), base="")) if p.manifest else None

    warnings: list[dict[str, Any]] = []

    def warn(code: str, message: str, **extra: Any) -> None:
        warnings.append({"code": code, "message": message, **extra})

    if manifest is None and source.with_suffix(".json").is_file():
        warn("manifest_available", f"Junto al STEP hay un «{source.stem}.json» que no se ha usado. "
             "Impórtalo con él si trae materiales y juntas.")
    _check_head(source, warn)
    raw, shapes = _read(ctx, source)
    tree = build_tree(raw, new_id)
    assign_names(tree.leaves, [x.name for x in ctx.doc.parts.values()] if p.mode == "merge" else ())
    _notes(tree.notes, warn)

    # Las formas se registran en el almacén de destino; mientras no se aplique el documento, no se ven.
    target = project if p.mode != "replace" else Project()
    geometries = {}
    names: dict[int, str] = {}
    for leaf in tree.leaves:
        names.setdefault(leaf.shape, leaf.product or leaf.name)
    for i, shape in enumerate(shapes):
        ctx.job.progress(0.35 + 0.6 * i / len(shapes), f"Preparando geometría {i + 1} de {len(shapes)}")
        name = names.get(i, "")
        try:
            geometries[i] = target.geometry.add(shape, name)
        except A3DError as exc:
            warn("part_skipped", f"«{name}» se omitió: {exc.message}")
        except Exception as exc:
            warn("part_skipped", f"«{name}» se omitió: su geometría no es válida.", details=str(exc)[:300])
    leaves = [x for x in tree.leaves if x.shape in geometries]
    up = p.up or (manifest.up if manifest else None) or (ctx.doc.ext.get("importer", {}).get("up", {}).get(source.stem, "z") if p.mode == "revise" else "z")
    if up != "z":
        for leaf in tree.leaves:
            leaf.matrix = _stand(leaf.matrix, up)
        if manifest:
            manifest = _stand_manifest(manifest, up)
    if not leaves:
        code, message, hint = FAILS["no_geometry"]
        raise A3DError(code, message, hint=hint, details=warnings)
    ctx.job.progress(0.96, "Aplicando materiales y juntas")

    def fill(doc: Document) -> None:
        parents = {gid: parent for gid, _, parent in tree.groups}
        used: set[str] = set()
        for leaf in leaves:  # Solo los grupos que acaban teniendo alguna pieza.
            gid = leaf.parent
            while gid and gid not in used:
                used.add(gid)
                gid = parents[gid]
        for gid, name, parent in tree.groups:
            if gid in used:
                doc.groups[gid] = Group(id=gid, name=name, parent=parent)
        for leaf in leaves:
            leaf.id = new_id("p")
            pose = _pose(leaf.matrix)
            geo = geometries[leaf.shape]
            doc.geometries[geo.id] = geo
            doc.parts[leaf.id] = Part(id=leaf.id, name=leaf.name, geometry=geo.id, parent=leaf.parent, pose=pose,
                                      home=pose.model_copy(), color=leaf.color)
        if manifest:
            _apply(doc, leaves, manifest, warn)
        remember(doc, leaves, source.stem)
        if up != "z":
            doc.ext["importer"].setdefault("up", {})[source.stem] = up

    revision_: dict[str, Any] = {}

    def revise(doc: Document) -> None:
        known = set(doc.parts)
        revision_.update(revision_apply(doc, tree, leaves, geometries, source.stem, new_id, _pose, p.drop_missing))
        if manifest:
            restore = keep_choices(doc, known & set(doc.parts))
            _apply(doc, leaves, manifest, warn)
            revision_["joints_added"] = restore()
        if p.drop_missing:
            drop(doc, {x["part"] for x in revision_["missing"]})
            revision_["deleted"] = len(revision_["missing"])

    if p.mode == "replace":
        d = target.document
        d.name = ((manifest and manifest.name) or tree.root_name or source.stem)[:120]
        fill(d)
        # El gusto de quien mira se conserva; la cámara y la selección eran del otro proyecto.
        for key in ("mode", "environment", "finish", "edges", "shadows", "grid"):
            setattr(target.session, key, getattr(project.session, key))
        with app.bus.lock:
            ctx.job.check()
            if app.project is not project or (project.revision != revision and not p.discard):
                raise _unsaved()
            # Abrir cancela los trabajos en marcha, este incluido: desde aquí ya no se consulta la cancelación.
            app.replace_project(target, ctx.actor)
    else:
        with app.bus.lock:
            ctx.job.check()
            if app.project is not project:
                raise A3DError("project_changed", "Se abrió otro proyecto mientras se importaba.", hint="Repite la importación.")
            if p.mode == "revise":
                ctx.commit(revise, f"Actualizar desde {source.stem}")
                chosen = [x["part"] for x in [*revision_["updated"], *revision_["added"]]]
            else:
                ctx.commit(fill, f"Importar {source.stem}")
                chosen = [x.id for x in leaves]
            session = project.session.model_copy(deep=True)
            session.selection.parts, session.selection.faces = chosen, []
            app.set_session(session, ctx.actor)
            d = project.document

    triangles = sum(geometries[x.shape].triangles for x in leaves)
    if triangles > HEAVY_TRIANGLES:
        warn("heavy", f"El modelo tiene {triangles / 1e6:.1f} millones de triángulos; puede ir lento en equipos modestos.")
    low, high = world_bounds(target.geometry, [d.parts[x.id] for x in leaves])
    return {
        "name": d.name, "mode": p.mode, "parts": len(leaves), "groups": len({x.parent for x in leaves if x.parent}),
        "geometries": len({g.id for g in geometries.values()}), "joints": len(d.joints), "steps": len(d.steps),
        "triangles": triangles, "bounds": {"min": low, "max": high}, "part_ids": [x.id for x in leaves][:500],
        "warnings": warnings, **({"revision": revision_} if p.mode == "revise" else {}),
    }


TURNS = {"x": ((0, 1, 0), (0, 0, 1), (1, 0, 0)), "y": ((1, 0, 0), (0, 0, -1), (0, 1, 0))}  # Giros sin espejo que llevan ese eje a z


def _stand(m: list[list[float]], up: str) -> list[list[float]]:
    return [[sum(r[k] * m[k][c] for k in range(3)) + 0.0 for c in range(4)] for r in TURNS[up]] + [list(x) for x in m[3:]]


def _stand_manifest(m: InputManifest, up: str) -> InputManifest:
    """Las juntas y los pasos del JSON van en los ejes del STEP: se giran con las piezas."""
    turn = lambda v: v and tuple(sum(r[k] * v[k] for k in range(3)) + 0.0 for r in TURNS[up])  # noqa: E731
    out = m.model_copy(deep=True)
    for j in out.joints:
        j.origin, j.axis, j.axis2 = turn(j.origin), turn(j.axis), turn(j.axis2)
    r = np.array(TURNS[up], float)
    for s in out.steps:
        s.axis = turn(s.axis)
        for q in s.path:
            t = np.eye(4)
            t[:3, :3] = r
            q_ = matrix_pose(t @ pose_matrix(q) @ t.T)
            q.position, q.quat = q_.position, q_.quat
    return out


def _unsaved() -> A3DError:
    return A3DError("unsaved_changes", "El proyecto abierto tiene cambios sin guardar.", status=409,
                    hint="Guárdalo con project.save o repite con discard=true si el usuario acepta perderlos.")


def _read_manifest(path: Path) -> InputManifest:
    if path.stat().st_size > MAX_JSON:
        raise A3DError("manifest_invalid", "El JSON es demasiado grande para describir un ensamble.")
    try:
        return InputManifest.model_validate(json.loads(path.read_text(encoding="utf-8-sig")))
    except (json.JSONDecodeError, UnicodeDecodeError, RecursionError) as exc:
        raise A3DError("manifest_invalid", f"«{path.name}» no es un JSON legible.", details=str(exc),
                       hint="Corrígelo o importa el STEP sin él.") from exc
    except ValidationError as exc:
        errors = [{"at": ".".join(map(str, e["loc"])) or "(raíz)", "error": e["msg"]} for e in exc.errors()[:20]]
        raise A3DError("manifest_invalid", f"«{path.name}» no cumple el formato en {errors[0]['at']}: {errors[0]['error']}",
                       hint="Compáralo con contracts/input.schema.json, o importa el STEP sin él.", details=errors) from exc


def _check_head(source: Path, warn: Any) -> None:
    size = source.stat().st_size
    if size == 0:
        raise A3DError("step_empty", "El archivo STEP está vacío.", hint="Vuelve a exportarlo desde tu programa de CAD.")
    with source.open("rb") as f:
        head = f.read(4096)
        f.seek(max(0, size - 4096))
        tail = f.read()
    if b"ISO-10303-21" not in head:
        raise A3DError("step_invalid", "El archivo no es un STEP.", hint="Exporta desde tu CAD en formato STEP (AP214 o AP242).")
    if b"END-ISO-10303-21" not in tail:
        warn("step_truncated", "Al STEP le falta el final: puede que no estén todas las piezas.")


def _read(ctx: Context, source: Path) -> tuple[list[dict[str, Any]], list[Shape]]:
    size = source.stat().st_size / 1e6
    detail = f" ({size:.0f} MB)" if size > 5 else ""
    fails: list[str] = []

    def line(text: str) -> None:
        if text.startswith("@@"):
            ctx.job.progress(None, STAGES.get(text[2:], STAGES["read"]) + detail)
        elif text.startswith("@!"):
            fails.append(text[2:])

    ctx.job.progress(None, STAGES["read"] + detail)
    with tempfile.TemporaryDirectory(prefix="a3d_") as tmp:
        with memory.room(0.3 + 0.015 * size, ctx.job, "Cierra otros programas y repite.", kind="leer step"):
            code, output = ctx.job.run_process([sys.executable, str(WORKER), str(source), tmp], cwd=Path(tmp), on_line=line,
                                               env={"PYTHONIOENCODING": "utf-8"})
        if code:
            fail, message, hint = FAILS.get(fails[0] if fails else "", (
                "step_crashed", "OpenCascade no pudo procesar este STEP.",
                "Suele indicar geometría corrupta: vuelve a exportarlo o repáralo en tu programa de CAD."))
            raise A3DError(fail, message, hint=hint, details=output[-1500:].strip() or None)
        tree = json.loads((Path(tmp) / "arbol.json").read_text(encoding="utf-8"))
        box = TopoDS_Shape()
        if not BinTools.Read_s(box, str(Path(tmp) / "formas.bin")):
            raise A3DError("step_crashed", "No se pudo recuperar la geometría leída.", status=500)
    shapes, it = [], TopoDS_Iterator(box)
    while it.More():
        wrapped = it.Value()
        shapes.append(Compound(wrapped) if wrapped.ShapeType().name == "TopAbs_COMPOUND" else Shape.cast(wrapped))
        it.Next()
    if len(shapes) != tree["shapes"]:
        raise A3DError("step_crashed", "La geometría leída está incompleta.", status=500)
    return tree["tree"], shapes


def _notes(notes: Any, warn: Any) -> None:
    def say(code: str, one: str, many: str) -> None:
        if n := notes.get(code, 0):
            warn(code, one if n == 1 else many.format(n=n))

    say("no_faces", "Se omitió un elemento sin superficies (boceto o curva).",
        "Se omitieron {n} elementos sin superficies (bocetos o curvas).")
    say("surface", "Una pieza es una superficie abierta: no tendrá volumen ni masa.",
        "{n} piezas son superficies abiertas: no tendrán volumen ni masa.")
    say("split", "Una pieza traía varios cuerpos; cada cuerpo es ahora una pieza de su grupo.",
        "{n} piezas traían varios cuerpos; cada cuerpo es ahora una pieza de su grupo.")
    say("loose_surfaces", "Una pieza tenía superficies sueltas además de sólidos; solo se importaron los sólidos.",
        "{n} piezas tenían superficies sueltas además de sólidos; solo se importaron los sólidos.")


def _pose(m: list[list[float]]) -> Pose:
    t = gp_Trsf()
    t.SetValues(*m[0], *m[1], *m[2])
    q = t.GetRotation()
    return Pose(position=(m[0][3], m[1][3], m[2][3]), quat=(q.X(), q.Y(), q.Z(), q.W()))


def _apply(doc: Document, leaves: list[Leaf], m: InputManifest, warn: Any) -> None:
    """Lleva el JSON al documento. Nada de lo que no case detiene la importación."""
    resolver = Resolver(leaves)
    materials = {k: k for k in doc.materials}
    for mat in m.materials:
        mid = mat.id
        if doc.materials.get(mid, mat) != mat and any(p.material == mid for p in doc.parts.values()):
            mid = new_id("m")  # Otra pieza del proyecto ya usa ese id con otros valores.
        doc.materials[mid] = Material(**{**mat.model_dump(), "id": mid})
        materials[mat.id] = mid
    by_name = {v.name.casefold(): k for k, v in doc.materials.items()}

    for rule in m.parts:
        hits = resolver.find(rule.match)
        if not hits:
            warn("part_unmatched", f"El JSON menciona «{rule.match}», que no está en el STEP.", match=rule.match)
            continue
        mid = None
        if rule.material:
            mid = materials.get(rule.material) or by_name.get(rule.material.casefold())
            if mid is None:
                warn("material_unknown", f"El material «{rule.material}» de «{rule.match}» no existe en el catálogo ni en el JSON.",
                     match=rule.match, material=rule.material)
        for n, leaf in enumerate(hits):
            part = doc.parts[leaf.id]
            if mid:
                part.material = mid
                if part.color == doc.materials[mid].color.lower():
                    part.color = None  # Ya es el del material: así cambia si cambia el material.
            if rule.density:
                part.density = rule.density
            if rule.color:
                try:
                    part.color = rule.color
                except ValidationError:
                    warn("color_invalid", f"El color «{rule.color}» de «{rule.match}» no es #rrggbb.", match=rule.match)
            if rule.name:
                part.name = rule.name[:120] if len(hits) == 1 else f"{rule.name[:112]} ({n + 1})"

    def one(text: str, where: str) -> str | None:
        hits = resolver.find(text)
        if len(hits) == 1:
            return hits[0].id
        if not hits:
            warn("part_unmatched", f"{where}: «{text}» no está en el STEP.", match=text)
        else:
            names = ", ".join(f"«{h.name}»" for h in hits[:4])
            warn("part_ambiguous", f"{where}: «{text}» coincide con {len(hits)} piezas. Usa un nombre exacto, como {names}.",
                 match=text, parts=[h.id for h in hits[:20]])
        return None

    for j in m.joints:
        where = f"Junta «{j.name}» omitida"
        child = one(j.child, where)
        parent = one(j.parent, where) if j.parent is not None else None
        if child is None or (j.parent is not None and parent is None):
            continue
        if child == parent:
            warn("joint_invalid", f"{where}: une una pieza consigo misma.")
            continue
        jid = new_id("j")
        try:
            doc.joints[jid] = Joint(id=jid, **{**j.model_dump(), "parent": parent, "child": child})
        except ValidationError as exc:
            warn("joint_invalid", f"{where}: {exc.errors()[0]['msg']}")

    for s in m.steps:
        ids: list[str] = []
        for text in s.parts:
            hits = resolver.find(text)
            if not hits:
                warn("part_unmatched", f"Paso «{s.title}»: «{text}» no está en el STEP.", match=text)
            ids += [h.id for h in hits if h.id not in ids]
        if not ids:
            warn("step_invalid", f"Paso «{s.title}» omitido: no tiene piezas.")
            continue
        try:
            doc.steps.append(Step(id=new_id("s"), **{**s.model_dump(), "parts": ids}))
        except ValidationError as exc:
            warn("step_invalid", f"Paso «{s.title}» omitido: {exc.errors()[0]['msg']}")
