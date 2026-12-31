"""Reflejos para una pieza de espejo en las imágenes sin navegador, que las dibuja un renderizador sin reflejos.

Se pinta a mano: una imagen de un estudio inventado y, en cada punto de la pieza, qué trozo de ella se reflejaría visto desde la cámara."""

from __future__ import annotations

import mujoco
import numpy as np

SIZE = 256


def _studio(d: np.ndarray) -> np.ndarray:
    """Brillo que llega desde cada dirección del mundo: suelo oscuro, cielo claro y dos paneles de luz."""
    z = d[..., 2]
    light = np.interp(z, [-1, -0.05, 0.05, 0.6, 1], [0.3, 0.38, 0.66, 0.88, 0.97])
    for at, wide in (((0.45, -0.6, 0.66), 0.965), ((-0.85, -0.2, 0.48), 0.98)):
        light = np.maximum(light, 1.0 * (d @ (np.array(at) / np.linalg.norm(at)) > wide))
    return light


def paint(spec: mujoco.MjSpec, material: str, view: np.ndarray) -> None:
    """La imagen del estudio, como la vería una bola de espejo desde la cámara. `view`: ejes derecho, arriba y atrás de la cámara, en filas."""
    v, u = np.mgrid[0:SIZE, 0:SIZE] / (SIZE - 1) * 2 - 1
    flat = np.minimum(u * u + v * v, 0.999)
    n = np.stack([u, -v, np.sqrt(1 - flat)], -1)  # Normal de la bola; la primera fila de la imagen es la de arriba
    seen = 2 * n[..., 2:] * n - np.array([0, 0, 1])
    grey = (np.clip(_studio(seen @ view), 0, 1) * 255).astype(np.uint8)
    spec.add_texture(name=material, type=mujoco.mjtTexture.mjTEXTURE_2D, width=SIZE, height=SIZE, nchannel=3, data=np.repeat(grey, 3).tolist())
    spec.material(material).textures[mujoco.mjtTextureRole.mjTEXROLE_RGB] = material


def coordinates(points: np.ndarray, normals: np.ndarray, eye: np.ndarray, view: np.ndarray) -> np.ndarray:
    """Dónde cae en esa imagen el reflejo de cada punto, todo en el mundo."""
    toward = eye - points
    toward /= np.maximum(np.linalg.norm(toward, axis=1, keepdims=True), 1e-9)
    n = normals / np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-9)
    half = (2 * (n * toward).sum(1, keepdims=True) * n - toward) @ view.T + np.array([0, 0, 1])
    half /= np.maximum(np.linalg.norm(half, axis=1, keepdims=True), 1e-9)
    return np.stack([half[:, 0], -half[:, 1]], 1) / 2 + 0.5
