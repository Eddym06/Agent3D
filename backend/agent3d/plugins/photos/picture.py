"""Limpiar una foto al importarla y componerla con el modelo visto desde su cámara. Aquí no hay proyecto ni comandos: solo imágenes y números."""

from __future__ import annotations

import io
import math
import warnings
from typing import TYPE_CHECKING

import numpy as np
from PIL import Image, ImageFilter, ImageOps

from ...core.errors import A3DError
from ...core.models import Camera

if TYPE_CHECKING:
    from ...core.geometry import GeometryStore
    from ...core.models import Document

MAX_BYTES = 40_000_000
MAX_PIXELS = 120_000_000
MAX_SIDE = 2400  # Lo que se guarda: de sobra para comparar, y el proyecto no engorda
MIN_SIDE = 64
FORMATS = ["JPEG", "PNG", "WEBP"]
SUFFIXES = (".jpg", ".jpeg", ".png", ".webp")
LINE = (0, 122, 255)  # El contorno del modelo sobre la foto
GAP = 8
MASK = "#ff00ff"


def clean(raw: bytes) -> tuple[bytes, int, int]:
    """Una foto → JPEG nuevo, derecho y sin nada más que sus puntos: ni dónde ni cuándo se hizo, ni con qué. Se rehace siempre: de los bytes recibidos no se copia ninguno."""
    if len(raw) > MAX_BYTES:
        raise A3DError("file_too_large", "La foto pesa más de 40 MB.", status=413, hint="Guárdala más pequeña y repite.")
    if raw[4:12] in (b"ftypheic", b"ftypheix", b"ftypmif1", b"ftypmsf1", b"ftyphevc"):
        raise A3DError("photo_format", "Es una foto HEIC, la que hace el iPhone, y aquí no se puede leer.", status=422,
                       hint="Expórtala o compártela como JPG. En el iPhone, Ajustes > Cámara > Formatos > Más compatible hace que salgan así.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw), formats=FORMATS) as im:
                if im.width * im.height > MAX_PIXELS:
                    raise A3DError("file_too_large", "La foto tiene demasiados puntos.", status=413, hint="Guárdala a menos de 100 megapíxeles.")
                im.draft("RGB", (MAX_SIDE, MAX_SIDE))
                up = ImageOps.exif_transpose(im)  # Las del móvil vienen tumbadas y con una nota de cómo girarlas; la nota se va, así que se giran
                if up.mode in ("RGBA", "LA", "P", "PA"):
                    up = up.convert("RGBA")
                    flat = Image.new("RGB", up.size, "#ffffff")
                    flat.paste(up, mask=up.getchannel("A"))
                    up = flat
                up = up.convert("RGB")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise A3DError("photo_format", "Ese archivo no es una foto que se pueda leer.", status=422, hint="Vale JPG, PNG o WebP.") from exc
    if min(up.size) < MIN_SIDE:
        raise A3DError("photo_small", f"La foto es demasiado pequeña: {up.width} × {up.height} puntos.", status=422, hint=f"Que el lado corto tenga al menos {MIN_SIDE}; mejor, más de 800.")
    up.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
    pure = Image.fromarray(np.asarray(up))  # Una imagen hecha solo con los puntos: no arrastra ningún dato de la original
    out = io.BytesIO()
    pure.save(out, "JPEG", quality=90, optimize=True)
    return out.getvalue(), pure.width, pure.height


# --- Escala -----------------------------------------------------------------------------------------


def across(a: tuple[float, float], b: tuple[float, float], width: int, height: int) -> float:
    """Distancia entre dos puntos de la foto, en altos de foto."""
    return math.hypot((b[0] - a[0]) * width / height, b[1] - a[1])


def visible(camera: Camera) -> float:
    """Los milímetros que caben de arriba abajo en la imagen, a la distancia del punto al que mira la cámara."""
    away = math.dist(camera.position, camera.target)
    return 2 * away * math.tan(math.radians(camera.fov) / 2)


# --- Foto y modelo ----------------------------------------------------------------------------------


def model(doc: Document, store: GeometryStore, camera: Camera, width: int, height: int) -> tuple[Image.Image, Image.Image]:
    """El modelo desde esa cámara y su silueta (blanco donde hay pieza)."""
    from ..agent.render import render

    seen = render(doc, store, camera, width, height, set())
    # La silueta sale de dibujarlo otra vez de un color que el fondo no tiene: así una pieza gris clara no se confunde con el fondo.
    painted = doc.model_copy(update={"parts": {k: p.model_copy(update={"color": MASK, "finish": None}) for k, p in doc.parts.items()}})
    flat = render(painted, store, camera, width, height, set()).astype(int)
    solid = (flat[..., 1] + 40 < np.minimum(flat[..., 0], flat[..., 2])).astype(np.uint8) * 255
    return Image.fromarray(seen).convert("RGB"), Image.fromarray(solid, "L")


def outline(shape: Image.Image, thick: int) -> Image.Image:
    """El borde de la silueta."""
    size = max(3, thick | 1)
    edge = np.asarray(shape.filter(ImageFilter.MaxFilter(size)), int) - np.asarray(shape.filter(ImageFilter.MinFilter(3)), int)
    return Image.fromarray(np.clip(edge, 0, 255).astype(np.uint8), "L")


def over(photo: Image.Image, seen: Image.Image, shape: Image.Image, opacity: float) -> Image.Image:
    """El modelo sobre la foto, con su contorno siempre visible."""
    out = photo.copy()
    out.paste(seen, mask=shape.point(lambda v: round(v * opacity)))
    out.paste(LINE, mask=outline(shape, round(photo.height / 260)))
    return out


def beside(photo: Image.Image, seen: Image.Image) -> Image.Image:
    out = Image.new("RGB", (photo.width + GAP + seen.width, photo.height), "#ffffff")
    out.paste(photo, (0, 0))
    out.paste(seen, (photo.width + GAP, 0))
    return out


def png(im: Image.Image) -> bytes:
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


def open_clean(raw: bytes) -> Image.Image:
    with Image.open(io.BytesIO(raw), formats=["JPEG"]) as im:
        return im.convert("RGB")


def framed(im: Image.Image, width: int, height: int) -> Image.Image:
    return im if im.size == (width, height) else im.resize((width, height), Image.Resampling.LANCZOS)


__all__ = ["across", "beside", "clean", "framed", "model", "open_clean", "over", "png", "visible"]
