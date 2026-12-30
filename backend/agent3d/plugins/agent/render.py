"""Imagen sin navegador, con el renderizador de MuJoCo. Más sobria que la del visor, pero fiel en forma y color."""

from __future__ import annotations

import logging
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import mujoco
import numpy as np

from ...core.errors import A3DError
from ...core.geometry import GeometryStore, MeshData
from ...core.models import Camera, Document, SectionPlane
from ..assembly.collisions import _solid as closed
from ..motion.kinematics import pose_matrix
from ._draw import draw

log = logging.getLogger("agent3d.render")

# El contexto de OpenGL pertenece a un hilo, así que todo se dibuja en el mismo.
_pool = ThreadPoolExecutor(1, thread_name_prefix="a3d-render")
_broken = False


def _rgb(color: str) -> list[float]:
    return [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]


def _cut(mesh: MeshData, m: np.ndarray, section: SectionPlane) -> tuple[np.ndarray, np.ndarray] | bool:
    """Lo que queda de una pieza a este lado del corte, en el mundo: vértices de cada triángulo y su normal. True = entera; False = nada."""
    n = np.array(section.normal, float)
    far = mesh.positions @ (m[:3, :3].T @ n) + float(m[:3, 3] @ n) - section.offset
    if far.max() <= 0:
        return True
    if far.min() >= 0:
        return False
    if (body := closed(mesh)) is None:
        return True  # Una malla abierta no se puede cortar bien: se enseña entera
    left = body.transform(m[:3]).trim_by_plane(tuple(-n), -section.offset).to_mesh()
    tri = np.asarray(left.vert_properties, float)[:, :3][np.asarray(left.tri_verts)]
    normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    size = np.linalg.norm(normal, axis=1)
    keep = size > 1e-12
    return (tri[keep].reshape(-1, 3), np.repeat(normal[keep] / size[keep, None], 3, axis=0)) if keep.any() else False


def _render(doc: Document, store: GeometryStore, cam: Camera, w: int, h: int, highlight: set[str], section: SectionPlane | None) -> np.ndarray:
    spec = mujoco.MjSpec()
    spec.visual.global_.offwidth, spec.visual.global_.offheight = w, h
    spec.visual.quality.offsamples = 8
    spec.visual.headlight.ambient = [0.35] * 3
    spec.visual.headlight.diffuse = [0.45] * 3
    spec.visual.headlight.specular = [0.1] * 3
    spec.visual.map.znear, spec.visual.map.zfar = 0.01, 60
    spec.add_texture(name="sky", type=mujoco.mjtTexture.mjTEXTURE_SKYBOX, builtin=mujoco.mjtBuiltin.mjBUILTIN_FLAT,
                     rgb1=[0.93, 0.94, 0.95], rgb2=[0.93, 0.94, 0.95], width=64, height=64)
    eye, target = np.array(cam.position), np.array(cam.target)
    # Unidades relativas a la distancia de la cámara: así el recorte sirve igual para un tornillo que para un coche.
    unit = 1 / max(float(np.linalg.norm(eye - target)), 1e-6)
    used = set()
    tones, same = (1, 0.7, 1.35, 0.85, 1.18), {}
    for part in doc.parts.values():
        if not part.visible:
            continue
        left = _cut(store.mesh(part.geometry), pose_matrix(part.pose), section) if section and section.enabled else True
        if left is False:
            continue
        if left is not True:
            m = spec.add_mesh(name=f"corte-{part.id}")
            m.uservert, m.usernormal = ((left[0] - target) * unit).ravel().tolist(), left[1].ravel().tolist()
            m.userface = m.userfacenormal = np.arange(len(left[0]), dtype=np.int32).tolist()
            m.inertia = mujoco.mjtMeshInertia.mjMESH_INERTIA_SHELL
        elif part.geometry not in used:
            mesh = store.mesh(part.geometry)
            m = spec.add_mesh(name=part.geometry)
            m.uservert = (mesh.positions * unit).ravel().tolist()
            m.userface = mesh.triangles[:, [0, 1, 2]].astype(np.int32).ravel().tolist()
            m.usernormal = mesh.normals.ravel().tolist()
            m.userfacenormal = m.userface
            m.inertia = mujoco.mjtMeshInertia.mjMESH_INERTIA_SHELL
            used.add(part.geometry)
        material = doc.materials.get(part.material or "")
        rgb = [0.09, 0.34, 0.61] if part.id in highlight else _rgb(part.color or (material.color if material else "#9aa3ab"))
        x, y, z, q = *part.pose.quat[:3], part.pose.quat[3]
        if left is not True:  # Un tono por pieza: cortadas y del mismo color no se sabría dónde acaba cada una
            tone = tones[same.setdefault(tuple(rgb), 0) % len(tones)]
            same[tuple(rgb)] += 1
            rgb = [min(v * tone, 1) for v in rgb]
            spec.worldbody.add_geom(type=mujoco.mjtGeom.mjGEOM_MESH, meshname=f"corte-{part.id}", rgba=[*rgb, 1], contype=0, conaffinity=0)
            continue
        body = spec.worldbody.add_body(pos=((np.array(part.pose.position) - target) * unit).tolist(), quat=[q, x, y, z])
        body.add_geom(type=mujoco.mjtGeom.mjGEOM_MESH, meshname=part.geometry, rgba=[*rgb, 1], contype=0, conaffinity=0)
    back = (eye - target) * unit
    up = np.array(cam.up, float)
    right = np.cross(up, back)
    if np.linalg.norm(right) < 1e-6:
        right = np.cross([0, 1, 0], back)
    right /= np.linalg.norm(right)
    true_up = np.cross(back, right)
    true_up /= np.linalg.norm(true_up)
    spec.worldbody.add_light(pos=(back + true_up * 1.2 + right * 0.8).tolist(), dir=(-back - true_up * 1.2 - right * 0.8).tolist(),
                             type=mujoco.mjtLightType.mjLIGHT_DIRECTIONAL, diffuse=[0.55] * 3, castshadow=False)
    spec.worldbody.add_camera(name="c", pos=back.tolist(), fovy=cam.fov, quat=_quat(right, true_up))
    return _pixels(spec.compile(), w, h)


def _pixels(model: mujoco.MjModel, w: int, h: int) -> np.ndarray:
    """Dibuja aquí, que es lo rápido. Un contexto de OpenGL roto no se recupera dentro del proceso: desde entonces se dibuja en otro."""
    global _broken
    if not _broken:
        try:
            return draw(model, w, h)
        except Exception as exc:
            log.warning("El dibujo sin navegador falló y pasa a un proceso aparte: %s", exc)
            _broken = True
    with tempfile.TemporaryDirectory(prefix="a3d-render-") as folder:
        source, target = Path(folder) / "modelo.mjb", Path(folder) / "imagen.npy"
        mujoco.mj_saveModel(model, str(source))
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        done = subprocess.run([sys.executable, str(Path(__file__).with_name("_draw.py")), str(source), str(target), str(w), str(h)],  # noqa: S603
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=40, stdin=subprocess.DEVNULL, creationflags=flags)
        if not target.is_file():
            raise RuntimeError(done.stderr[-500:] or f"código {done.returncode}")
        return np.load(target)


def _quat(x: np.ndarray, y: np.ndarray) -> list[float]:
    """Cuaternión wxyz de una cámara cuyos ejes derecho y superior son x e y (mira hacia -z)."""
    q = np.zeros(4)
    mujoco.mju_mat2Quat(q, np.column_stack([x, y, np.cross(x, y)]).ravel())
    return q.tolist()


def render(doc: Document, store: GeometryStore, cam: Camera, w: int, h: int, highlight: set[str], section: SectionPlane | None = None) -> np.ndarray:
    try:
        return _pool.submit(_render, doc, store, cam, w, h, highlight, section).result(60)
    except Exception as exc:
        raise A3DError("render_failed", "No se pudo dibujar la imagen sin navegador.", status=500,
                       hint="Abre Agent3D en el navegador y repite: el visor hará la captura.",
                       details=f"{type(exc).__name__}: {exc}") from exc
