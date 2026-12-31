"""Un estudio de varias piezas que se tocan: las malla, las resuelve juntas (contact.py) y guarda un resultado por pieza, todos del mismo lote."""

from __future__ import annotations

import shutil
import tempfile
import time
from pathlib import Path
from typing import Any

import numpy as np

from ...core.bus import Context
from ...core.errors import A3DError
from ...core.materials import ELASTOMERS, family, stiffness_hint
from ...core.project import new_id
from ..print.check import rotation
from . import contact, results, solver, tools
from . import mesh as msh
from .study import Study, clamps, describe, split

LIMIT = 14_000  # elementos entre todas las piezas: cada vuelta del contacto resuelve el sistema entero


def _turned(s: np.ndarray, turn: np.ndarray) -> np.ndarray:
    """Tensiones (xx yy zz xy yz zx) del mundo a los ejes de la pieza."""
    x, y, z, xy, yz, zx = s.T
    t = np.einsum("ji,njk,kl->nil", turn, np.stack([x, xy, zx, xy, y, yz, zx, yz, z], -1).reshape(-1, 3, 3), turn)
    return np.stack([t[:, 0, 0], t[:, 1, 1], t[:, 2, 2], t[:, 0, 1], t[:, 1, 2], t[:, 0, 2]], -1)


def solve(ctx: Context, study: Study, quality: str, title: str | None) -> dict[str, Any]:
    from . import run

    doc, job, project, started = ctx.doc, ctx.job, ctx.app.project, time.monotonic()
    if missing := describe(doc, study)["missing"]:
        raise A3DError("study_incomplete", " ".join(missing), hint="Complétalo con fea.set_fixture, fea.set_load o parts.set_material.", details={"study": study.id})
    ids = [study.part, *study.joined]
    parts = [ctx.part(x) for x in ids]
    made = [doc.materials.get((study.material if k == 0 else None) or part.material or "") for k, part in enumerate(parts)]
    if poor := [part.name for part, m in zip(parts, made, strict=True) if not m or not m.young or m.poisson is None]:
        raise A3DError("material_incomplete", f"Falta el material, su módulo de Young o su Poisson en {', '.join(f'«{x}»' for x in poor)}.", status=422,
                       hint=stiffness_hint(next((m.id for m in made if m and not (m.young and m.poisson is not None)), None)))
    soft = [part.name for part, m in zip(parts, made, strict=True) if m and family(m.id) in ELASTOMERS]
    gmsh, ccx = tools.require(ctx.app.home)
    main = rotation(parts[0].pose.quat)
    work = Path(tempfile.mkdtemp(prefix="a3d-juntas-", dir=ctx.app.home / "cache"))
    bodies: list[contact.Body] = []
    alone: list[Study] = []
    setups: list[run.Setup] = []
    geos, clipped = [doc.geometries[x.geometry] for x in parts], False
    try:
        plans = [msh.element_size(g, quality, LIMIT // len(ids)) for g in geos]
        for k, (pid, part, geo, m) in enumerate(zip(ids, parts, geos, made, strict=True)):
            assert m is not None
            if geo.source == "mesh":
                raise A3DError("brep_missing", f"«{part.name}» es una malla: varias piezas juntas solo se calculan con superficies exactas.", status=422, hint="Impórtala en STEP, o calcúlala sola.")
            job.progress(0.02 + 0.2 * k / len(ids), f"Mallando «{part.name}»")
            place = work / f"p{k}"
            place.mkdir()
            size, cut = plans[k]
            clipped |= cut
            mesh = run._mesh(gmsh, ctx, geo, quality, place, size, None, LIMIT // len(ids))
            turn = rotation(part.pose.quat)
            into = turn.T @ main  # De los ejes de la pieza principal, donde se guardan las direcciones, a los de esta
            here = lambda faces, pid=pid: [f for ref in faces for owner, f in [split(study, ref)] if owner == pid]  # noqa: E731
            own = study.model_copy(deep=True, update={"part": pid, "joined": [], "material": m.id})
            own.fixtures = [f.model_copy(update={"faces": here(f.faces)}) for f in study.fixtures if here(f.faces)]
            own.loads = []
            for x in study.loads:
                if x.kind == "clamp" or not (faces := here(x.faces)):
                    continue
                if len(faces) != len(x.faces):
                    raise A3DError("load_split", f"«{x.name}» se reparte entre dos piezas.", status=422, hint="Pon una carga en cada una.")
                own.loads.append(x.model_copy(update={"faces": faces, "direction": tuple((into @ np.array(x.direction)).tolist()) if x.direction else None}))
            own.gravity = tuple((into @ np.array(study.gravity)).tolist()) if study.gravity else None  # type: ignore[assignment]
            setup = run.prepare(mesh, geo, own, part.density or m.density)
            nodes = mesh.nodes @ turn.T + np.array(part.pose.position)
            zero = np.zeros_like(nodes)
            bodies.append(contact.Body(pid, part.name, mesh, nodes, m.young, m.poisson, {n: v @ turn.T for n, v in setup.constraints.items()}, zero, setup.forces @ turn.T))
            alone.append(own)
            setups.append(setup)
        held = [k for k, b in enumerate(bodies) if b.constraints]
        for k in held[:1]:
            run.check_held(bodies[k].mesh, setups[k].constraints, doc, alone[k])
        bolts = []
        for x in study.loads:
            if x.kind == "clamp":
                faces = [(ids.index(owner), next(i for i, g in enumerate(geos[ids.index(owner)].faces) if g.id == f)) for owner, f in (split(study, ref) for ref in x.faces)]
                bolts.append(contact.bolt(bodies, clamps(doc, study, x), faces, x.value))
        contact.tighten(bodies, bolts)
        total = sum(len(b.mesh.tets) for b in bodies)
        job.progress(0.25, f"Calculando {total} elementos en {len(ids)} piezas")
        found = contact.run(ccx.path, bodies, study.friction, work, job, (0.25, 0.6 if bolts else 0.95))
        # Con poco giro el empuje de lado es una centésima de lo que aguanta el roce. Con mucho, la pieza se fue y no hay nada que enderezar.
        if bolts and 0.02 * max(study.friction, 0.1) < contact.tilt(bodies, bolts, found) < 0.25:
            contact.tighten(bodies, bolts)
            found = contact.run(ccx.path, bodies, study.friction, work, job, (0.6, 0.95))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    report, warnings, lost = _report(study, bodies, found)
    if soft:
        warnings.append(f"{', '.join(f'«{x}»' for x in soft)}: material muy elástico calculado como si fuera lineal, porque varias piezas juntas solo se calculan así. Vale para apretones pequeños; si se estira mucho, calcúlala sola.")
    applied = sum((b.forces.sum(0) for b in bodies), np.zeros(3))
    reactions, back = [], np.zeros(3)
    for k, (b, setup) in enumerate(zip(bodies, setups, strict=True)):
        rf = found.frames[k].force
        assert rf is not None
        residual = rf - b.clamp - b.forces
        for f in alone[k].fixtures:
            mine = [n for n, who in setup.owners.items() if f.id in who]
            force = (residual[mine] * np.array([1 / len(setup.owners[n]) for n in mine])[:, None]).sum(0)
            back += force
            reactions.append({"fixture": f.id, "name": f.name, "force": run._round(force, 3), "magnitude": run._sig(float(np.linalg.norm(force)))})
    scale = max(float(np.linalg.norm(applied)), max((float(np.abs(b.clamp).sum()) for b in bodies), default=0) / 2, 1e-9)
    balance = round(100 * float(np.linalg.norm(back + found.reached * applied)) / scale, 3)
    batch, rows = new_id("lote"), []
    for k, (b, geo, part) in enumerate(zip(bodies, geos, parts, strict=True)):
        frame, turn = found.frames[k], rotation(part.pose.quat)
        assert frame.stress is not None
        local = solver.Frame(frame.step, frame.time, frame.displacement @ turn, _turned(frame.stress, turn), None, None, None, frame.error)
        setup = setups[k]
        setup.applied = (b.forces + b.clamp).sum(0) @ turn
        passed = run.analyse(solver.Problem(b.mesh.nodes, b.mesh.tets, b.young, b.poisson), b.mesh, setup, solver.Solution([local], [], True, 1.0, found.log))
        m = doc.materials[alone[k].material or ""]
        s = run.summarize(doc, alone[k], geo, m, passed, quality=quality, clipped=clipped or b.mesh.coarsened)
        if lost:
            s["factor"] = s["factor_away"] = None  # Una pieza que se escapa no tiene un factor que signifique algo
        touched = np.unique(np.concatenate([b.mesh.tris[t.tris_a if t.a == k else t.tris_b].ravel() for t in found.touches if k in (t.a, t.b)] or [np.zeros(0, int)]))
        if len(touched) and np.argmax(passed.vm) in touched and not s["max_von_mises"]["mesh_dependent"]:
            s["warnings"].append("El máximo está en la zona de contacto: en su borde el pico depende de la malla.")
        s["warnings"] = [*warnings, *s["warnings"]]
        s["assumptions"] = [*s["assumptions"], f"Contacto con roce {study.friction:g}, supuesto igual al empezar a deslizar y ya deslizando.",
                            "El apriete es una fuerza fija entre cabeza y tuerca: no cuenta la rigidez del tornillo, ni que se afloje, ni que un plástico ceda con el tiempo.",
                            "Se calcula en la posición dibujada: no sigue a una pieza que se mueve mucho."]
        s |= {"study": study.id, "draft": True, "reactions": reactions, "equilibrium_error_percent": balance, "joined": report, "seconds": round(time.monotonic() - started, 1),
              "tools": {"gmsh": gmsh.version, "calculix": ccx.version}}
        rid = new_id("res")
        head = {"id": rid, "title": title or study.name, "created": time.time(), "design": run.design_key(doc, study), "definition": {**alone[k].model_dump(), "id": study.id, "joined": ids[1:]},
                "geometry": geo.id, "summary": s, "worst": run._worst(passed), "batch": batch}
        raw = results.encode(head, b.mesh.nodes, local.displacement, run._fields(doc, alone[k], passed), b.mesh.tris, b.mesh.tri_face, [f.id for f in geo.faces])
        rows.append((rid, s, raw))
    with ctx.app.bus.lock:
        if ctx.app.project is not project:
            raise A3DError("project_changed", "Se abrió otro proyecto mientras se calculaba.", hint="Vuelve a calcular.")
        for rid, _, raw in rows:
            project.results[results.PREFIX + rid] = raw
        run.prune(ctx.app)
        project.touch()
        first = min(rows, key=lambda r: r[1].get("factor_away") or r[1]["factor"] or float("inf"))[0]
        session = project.session.model_copy(deep=True)
        session.ext["fea"] = {**session.ext.get("fea", {}), "study": study.id, "result": first, "kind": "stress", "all": True, "field": "von_mises"}
        ctx.app.set_session(session, ctx.actor)
    ctx.app.publish_project(ctx.actor)
    ctx.emit("fea.finished", {"result": first, "study": study.id})
    keep = ("part", "part_name", "material_name", "max_von_mises", "max_away", "max_displacement", "factor", "factor_away", "layers")
    return {"result": first, "study": study.id, "draft": True, "joined": report, "warnings": warnings, "reactions": reactions, "equilibrium_error_percent": balance,
            "parts": [{"result": rid, **{x: s[x] for x in keep}} for rid, s, _ in rows], "seconds": round(time.monotonic() - started, 1),
            "certifies": False}


def _report(study: Study, bodies: list[contact.Body], found: contact.Found) -> tuple[dict[str, Any], list[str], bool]:
    """Cómo queda cada pareja, y si alguna pieza se escapa."""
    pairs, warnings = [], []
    for t in found.touches:
        a, b = bodies[t.a], bodies[t.b]
        used = 100 * t.shear / (study.friction * t.normal) if study.friction and t.normal > 1e-6 else None
        state = "apart" if t.normal < 1e-3 else "slips" if used is not None and used > 97 else "near" if used is not None and used > 70 else "holds"
        pairs.append({"a": a.id, "b": b.id, "names": [a.name, b.name], "gap_mm": round(t.gap, 3), "normal_n": round(t.normal, 1), "shear_n": round(t.shear, 1),
                      "friction_used_percent": round(used, 1) if used is not None else None, "pressure_mpa": float(f"{t.pressure:.3g}"), "area_mm2": round(t.area, 1), "state": state})
        if state == "slips":
            warnings.append(f"«{a.name}» y «{b.name}» deslizan: el roce ha llegado a su límite ({t.shear:.0f} N con {t.normal:.0f} N de apriete). Aprieta más o pon un pasador.")
        elif state == "near":
            warnings.append(f"«{a.name}» y «{b.name}» están al {used:.0f} % de deslizar.")
        elif state == "apart":
            warnings.append(f"«{a.name}» y «{b.name}» se separan: con esta carga no se tocan.")
    push = max(float(np.linalg.norm(sum((b.forces.sum(0) for b in bodies), np.zeros(3)))), max(float(np.abs(b.clamp).sum()) / 2 for b in bodies), 1e-9)
    away = [b.name for b, force in zip(bodies, found.loose, strict=True) if force > 0.02 * push]
    if away:
        warnings.insert(0, f"Se escapa: {', '.join(f'«{x}»' for x in away)}. Ni el contacto ni el roce la frenan; el cálculo solo dice que así no se sostiene.")
    if found.reached < 0.999:
        warnings.insert(0, f"El cálculo solo encontró equilibrio hasta el {100 * found.reached:.0f} % de la carga.")
    seen = {x for t in found.touches for x in (t.a, t.b)}
    if apart := [b.name for k, b in enumerate(bodies) if k not in seen]:
        warnings.insert(0, f"{', '.join(f'«{x}»' for x in apart)} {'no toca' if len(apart) == 1 else 'no tocan'} a ninguna de las otras (a menos de {contact.CLOSE:g} mm).")
    return {"friction": study.friction, "pairs": pairs, "reached_percent": round(100 * found.reached, 1), "escapes": away}, warnings, bool(away) or found.reached < 0.999
