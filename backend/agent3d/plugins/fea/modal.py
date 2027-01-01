"""Lo común a vibraciones y pandeo: lanzar CalculiX, leer formas, normalizarlas, describirlas y guardar el resultado.

Las formas se guardan normalizadas en la superficie: máximo 1, sin tamaño, sin mm y sin tensiones.
"""

from __future__ import annotations

import os
import re
import time
from pathlib import Path
from typing import Any

import numpy as np

from ...core import memory
from ...core.errors import A3DError
from ...core.project import new_id
from . import mesh as msh
from . import results, solver
from .study import to_world


def _nodes(path: Path) -> int:
    """Cuántos nodos lleva el caso."""
    count, inside = 0, False
    with path.open(encoding="ascii", errors="replace") as f:
        for line in f:
            if line.startswith("*"):
                if inside and count:
                    break
                inside = line.upper().startswith("*NODE") and "PRINT" not in line.upper() and "FILE" not in line.upper()
            elif inside:
                count += 1
    return count


def run_calculix(ccx: Path, stem: str, work: Path, job: Any, share: tuple[float, float], label: str,
                 *, failure: str, hint: str, threads: int | None = None) -> tuple[int, str, bool]:
    """Lanza CalculiX sobre `<stem>.inp` y limpia sus salidas viejas. Devuelve (código, registro, terminó bien)."""
    many = str(threads or max(1, min(8, (os.cpu_count() or 2) // 2)))
    low, high = share
    job.progress(low, label)
    for old in ("frd", "dat", "sta", "cvg", "12d"):
        (work / f"{stem}.{old}").unlink(missing_ok=True)
    with memory.room(solver.needs(_nodes(work / f"{stem}.inp")), job, kind="calculix modos"):
        code, log = job.run_process([str(ccx), "-i", stem], cwd=work, timeout=7200, on_line=lambda _: job.check(),
                                    env={"OMP_NUM_THREADS": many, "CCX_NPROC_STIFFNESS": many, "CCX_NPROC_RESULTS": many})
    errors = [m.strip() for m in re.findall(r"\*ERROR[^\n]*\n?[^\n]*", log)]
    done = "Job finished" in log and not errors and code == 0
    if not done:
        if code in solver.NO_MEMORY or "allocat" in log or "memory" in log.lower():
            raise A3DError("out_of_memory", "Al equipo le faltó memoria para este cálculo.",
                           hint="Prueba con `quality` = draft, o cierra otros programas y repite.", details={"code": code, "log": log[-1500:]})
        raise A3DError("solver_failed", failure, hint=hint, details={"code": code, "errors": errors[:5], "log": log[-1500:]})
    return code, log, done


_DISP = re.compile(rb"\n -4  DISP\s")


def read_shape_blocks(path: Path, nodes: int) -> list[tuple[float, np.ndarray]]:
    """(tiempo de la cabecera, vector xyz por nodo) de cada bloque DISP del .frd, en su orden."""
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    found: list[tuple[float, np.ndarray]] = []
    for hit in _DISP.finditer(raw):
        start = raw.rfind(b"\n  100C", 0, hit.start())
        try:
            head = raw[start + 1 : hit.start()].split(b"\n", 1)[0]
            when = float(head[12:24])
        except (ValueError, IndexError):
            when = 0.0
        at = hit.end()
        while raw[at - 1 : at + 3] != b"\n -1":
            at = raw.index(b"\n", at) + 1
        found.append((when, solver._columns(raw, at, nodes, 3)))
    return found


def direction_words(part: Any, vector: np.ndarray) -> tuple[np.ndarray, str]:
    """Dirección unitaria en el mundo y su descripción en palabras (ejes del mundo)."""
    world = to_world(part, np.asarray(vector, float))
    size = float(np.linalg.norm(world))
    if size <= 1e-15:
        return np.zeros(3), "casi sin moverse en ese punto"
    world = world / size
    order = np.argsort(-np.abs(world))
    labels = [("+" if world[k] >= 0 else "-") + "XYZ"[k] for k in order if abs(world[k]) > 0.18]
    if not labels:
        return world, "en una dirección inclinada"
    if len(labels) == 1 or abs(world[order[0]]) > 0.9:
        return world, f"hacia {labels[0]} del mundo"
    return world, f"principalmente hacia {labels[0]} y {labels[1]} del mundo"


def shape_figure(part: Any, mesh: msh.TetMesh, shape: np.ndarray, surface: np.ndarray) -> tuple[np.ndarray, int, np.ndarray, np.ndarray, np.ndarray, str] | None:
    """Forma normalizada a máximo 1 en la superficie, nodo que más se mueve, punto local y del mundo, dirección y palabras."""
    u = np.asarray(shape, float).copy()
    if not np.isfinite(u).all():
        raise A3DError("solver_failed", "CalculiX devolvió una forma con valores no válidos.", status=500)
    norms = np.linalg.norm(u[surface], axis=1)
    scale = float(norms.max(initial=0.0))
    if scale <= 1e-30:
        return None
    peak = int(surface[int(np.argmax(norms))])
    dominant = int(np.argmax(np.abs(u[peak])))
    if u[peak, dominant] < 0:
        u = -u
    u = u / float(np.linalg.norm(u[surface], axis=1).max(initial=0.0))
    point = mesh.nodes[peak]
    world = to_world(part, point) + np.asarray(part.pose.position, float)
    direction, words = direction_words(part, u[peak])
    return u, peak, point, world, direction, words


def store_result(ctx: Any, project: Any, *, geo: Any, mesh: msh.TetMesh, head: dict[str, Any],
                 fields: list[tuple[str, str, np.ndarray]], shapes: list[tuple[str, float, str, np.ndarray]],
                 study_id: str | None, displacement: np.ndarray | None = None) -> str:
    """Guarda el resultado A3DR, poda los viejos y deja el proyecto y la sesión apuntando a él."""
    from .run import prune

    rid, created = new_id("res"), time.time()
    full = {"id": rid, "created": created, **head, "geometry": geo.id}
    move = np.zeros_like(mesh.nodes) if displacement is None else displacement
    raw = results.encode(full, mesh.nodes, move, fields, mesh.tris, mesh.tri_face, [f.id for f in geo.faces], shapes=shapes)
    with ctx.app.bus.lock:
        if ctx.app.project is not project:
            raise A3DError("project_changed", "Se abrió otro proyecto mientras se calculaba.", hint="Vuelve a calcular.")
        project.results[results.PREFIX + rid] = raw
        prune(ctx.app)
        project.touch()
        session = project.session.model_copy(deep=True)
        current = session.ext.get("fea", {})
        if study_id is None or current.get("study", study_id) == study_id:
            session.ext["fea"] = {**current, **({"study": study_id} if study_id else {}), "result": rid, "kind": head["summary"]["kind"], "all": False}
            ctx.app.set_session(session, ctx.actor)
    ctx.app.publish_project(ctx.actor)
    ctx.emit("fea.finished", {"result": rid, "study": study_id})
    return rid
