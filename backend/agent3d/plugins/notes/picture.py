"""Dibujos sobre una vista: componer los trazos encima de la captura."""

from __future__ import annotations

import io
import math

from PIL import Image, ImageDraw

from ...core.errors import A3DError
from ...core.models import Stroke

MAX_SIDE = 1600


def open_png(raw: bytes) -> Image.Image:
    """Se vuelve a codificar siempre: nunca se confía en los bytes recibidos."""
    try:
        with Image.open(io.BytesIO(raw), formats=["PNG"]) as im:
            if im.width * im.height > 4096 * 4096 or min(im.size) < 16:
                raise ValueError("tamaño")
            out = im.convert("RGB")
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise A3DError("capture_invalid", "La imagen recibida no es válida.") from exc
    out.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
    return out


def draw(base: Image.Image, strokes: list[Stroke]) -> bytes:
    """PNG con los trazos encima, con borde claro para que se vean sobre cualquier fondo."""
    zoom = 2  # Se dibuja al doble y se reduce: bordes suaves.
    w, h = base.size
    im = base.resize((w * zoom, h * zoom), Image.Resampling.BICUBIC) if strokes else base
    pen = ImageDraw.Draw(im)
    for s in strokes:
        points = [(x * w * zoom, y * h * zoom) for x, y in s.points]
        width = max(s.width * w / 1000 * zoom, 2.0)
        for color, thick in (("#ffffff", width + 2.4 * w / 1000 * zoom), (s.color, width)):
            r = thick / 2
            if len(points) > 1:
                pen.line(points, fill=color, width=round(thick), joint="curve")
            for x, y in (points[0], points[-1]):
                pen.ellipse((x - r, y - r, x + r, y + r), fill=color)
    if strokes:
        im = im.resize((w, h), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    im.save(out, "PNG", optimize=True)
    return out.getvalue()


def shape(kind: str, points: list[tuple[float, float]], aspect: float) -> list[list[tuple[float, float]]]:
    """Figuras sencillas como trazos: así una IA señala sin calcular cada punto. Fracciones de la vista."""
    (x0, y0), (x1, y1) = points[0], points[-1]
    if kind == "circle":  # Elipse inscrita en el rectángulo que dan los dos puntos.
        cx, cy, rx, ry = (x0 + x1) / 2, (y0 + y1) / 2, abs(x1 - x0) / 2, abs(y1 - y0) / 2
        return [[(cx + rx * math.cos(a), cy + ry * math.sin(a)) for a in (2 * math.pi * i / 48 for i in range(49))]]
    if kind == "box":
        return [[(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]]
    dx, dy = (x1 - x0) * aspect, y1 - y0
    size = max(math.hypot(dx, dy), 1e-9)
    head = min(0.035, size * 0.4)
    out = [list(points)]
    prev = points[-2]
    ang = math.atan2(y1 - prev[1], (x1 - prev[0]) * aspect)
    wing = [(x1 - head * math.cos(ang + t) / aspect, y1 - head * math.sin(ang + t)) for t in (0.5, -0.5)]
    out.append([wing[0], (x1, y1), wing[1]])
    return out
