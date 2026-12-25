"""Juntas y simulación dinámica con MuJoCo."""

from . import hold, importers, joints, live, reach, run  # noqa: F401
from .live import setup, stream
from .run import router

router.add_api_websocket_route("/live", stream)

__all__ = ["router", "setup"]
