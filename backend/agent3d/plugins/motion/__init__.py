"""Juntas y simulación dinámica con MuJoCo."""

from . import importers, joints, run  # noqa: F401
from .run import router

__all__ = ["router"]
