"""Juntas y simulación dinámica con MuJoCo."""

from . import joints, run  # noqa: F401
from .run import router

__all__ = ["router"]
