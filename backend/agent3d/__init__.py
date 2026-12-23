"""Agent3D: visualizar, ensamblar y simular piezas 3D."""

import os
import sys

__version__ = "0.1.0"

if sys.platform == "linux" and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    # Sin pantalla, MuJoCo no puede abrir una ventana oculta: dibuja con EGL, por GPU o por software. Se lee al importarlo.
    os.environ.setdefault("MUJOCO_GL", "egl")
