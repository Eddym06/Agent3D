"""Archivos para el taller: STL y 3MF de las piezas, y contornos DXF o SVG de caras y desplegados.

`export.model` escribe piezas en milímetros con su sitio o en sus ejes; `export.outline` escribe una cara plana o el
desplegado de una chapa de ForgeDown en capas. Los archivos van a la carpeta de exportes y nunca pisan otro.
"""

from __future__ import annotations

from . import model as model  # noqa: F401  registra export.model
from . import outline as outline  # noqa: F401  registra export.outline

__all__ = ["model", "outline"]
