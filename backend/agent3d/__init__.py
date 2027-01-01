"""Agent3D: visualizar, ensamblar y simular piezas 3D."""

import os
import sys

__version__ = "0.1.0"

# OpenBLAS aparta memoria por cada núcleo al importarse: con 22, el servidor pedía 1,7 GB nada más abrir; con 4 pide 0,5 y resuelve lo mismo, algo antes.
os.environ.setdefault("OPENBLAS_NUM_THREADS", str(min(4, os.cpu_count() or 1)))
# Y al acabar cada cuenta, sus hilos se quedan girando en vacío por si llega otra, quitando núcleos a los demás. Que se duerman: la resistencia tarda la mitad.
os.environ.setdefault("OPENBLAS_THREAD_TIMEOUT", "4")

if sys.platform == "linux" and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    # Sin pantalla, MuJoCo no puede abrir una ventana oculta: dibuja con EGL, por GPU o por software. Se lee al importarlo.
    os.environ.setdefault("MUJOCO_GL", "egl")
