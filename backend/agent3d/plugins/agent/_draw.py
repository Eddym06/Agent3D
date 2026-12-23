"""Dibuja un modelo ya montado en un proceso aparte, para cuando el contexto gráfico del servidor se ha roto.

Uso interno: python _draw.py modelo.mjb imagen.npy ancho alto
"""

import sys

import mujoco
import numpy as np


def draw(model: mujoco.MjModel, w: int, h: int) -> np.ndarray:
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)
    with mujoco.Renderer(model, h, w) as renderer:
        renderer.update_scene(data, camera="c")
        return renderer.render()


if __name__ == "__main__":
    source, target, width, height = sys.argv[1:5]
    np.save(target, draw(mujoco.MjModel.from_binary_path(source), int(width), int(height)))
