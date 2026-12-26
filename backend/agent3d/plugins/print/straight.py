"""Piezas que se imprimen dobladas al revés para que salgan rectas. La forma va con los resultados del proyecto; el CAD no cambia.

Vale solo mientras la pieza y su postura sean las mismas: si algo cambia, se lamina la original.
"""

from __future__ import annotations

import json
import struct
from hashlib import sha256
from typing import Any

import numpy as np

from ...core.models import Document

PREFIX = "print/recta/"


def key(doc: Document, part: str, quat: list[float] | tuple[float, ...]) -> str:
    return sha256(repr([doc.parts[part].geometry, [round(float(v), 5) for v in quat]]).encode()).hexdigest()[:16]


def pack(head: dict[str, Any], drawn: np.ndarray, printed: np.ndarray) -> bytes:
    """`drawn` y `printed`: los mismos triángulos en la postura de impresión, como en el CAD y como hay que imprimirlos."""
    text = json.dumps({**head, "triangles": len(drawn)}, ensure_ascii=False).encode()
    return b"".join([b"A3DS", struct.pack("<I", len(text)), text, drawn.astype("<f4").tobytes(), printed.astype("<f4").tobytes()])


def load(doc: Document, results: dict[str, bytes], part: str, quat: list[float] | tuple[float, ...]) -> tuple[dict[str, Any], np.ndarray, np.ndarray] | None:
    if part not in doc.ext.get("print", {}).get("straight", {}):
        return None
    raw = results.get(PREFIX + part)
    if raw is None or raw[:4] != b"A3DS":
        return None
    size = struct.unpack_from("<I", raw, 4)[0]
    head = json.loads(raw[8 : 8 + size])
    if head["key"] != key(doc, part, quat):
        return None
    both = np.frombuffer(raw, "<f4", 18 * head["triangles"], 8 + size).reshape(2, -1, 3, 3).astype(float)
    return head, both[0], both[1]
