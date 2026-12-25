"""Resultado de un cálculo, en binario. Formato A3DR (little endian):

    4 bytes  «A3DR», u32 versión (1), u32 longitud de la cabecera, JSON (relleno a múltiplo de 4)
    f32[]    posición xyz de cada nodo de la superficie (vertices*3), mm, coordenadas de la pieza
    f32[]    desplazamiento xyz (vertices*3), mm
    f32[]    un bloque de `vertices` valores por cada campo de `fields`, en su orden
    u32[]    triángulos (triangles*3): cada cara de seis nodos partida en cuatro
    u32[]    cara de la pieza a la que pertenece cada triángulo (triangles), índice en `faces`
    f32[]    si la cabecera lleva `shapes`, un bloque de desplazamientos por forma
             (vertices × 3), normalizado a máximo 1, en el orden de `shapes`
"""

from __future__ import annotations

import json
import struct
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from ...core.errors import A3DError

PREFIX = "fea/"
_SPLIT = np.array([[0, 3, 5], [3, 1, 4], [5, 4, 2], [3, 4, 5]])


@dataclass
class Result:
    head: dict[str, Any]
    positions: np.ndarray
    displacement: np.ndarray
    fields: dict[str, np.ndarray]
    triangles: np.ndarray
    owner: np.ndarray
    shapes: list[np.ndarray] = field(default_factory=list)


def _bad(why: str) -> A3DError:
    return A3DError("result_invalid", "El resultado guardado está dañado.", hint="Vuelve a calcular.", details=why)


def encode(head: dict[str, Any], nodes: np.ndarray, displacement: np.ndarray, fields: list[tuple[str, str, np.ndarray]],
           tris: np.ndarray, tri_face: np.ndarray, faces: list[str],
           shapes: list[tuple[str, float, str, np.ndarray]] | None = None) -> bytes:
    """Solo la superficie: es lo que se ve y lo que se puede señalar.

    Con `shapes`, cada forma es (título, valor, unidad, vector xyz por nodo); se guardan normalizadas tal como se dan y
    la cabecera añade `shapes`. Sin `shapes`, el archivo es exactamente igual que antes.
    """
    used = np.unique(tris)
    index = np.zeros(len(nodes), np.int64)
    index[used] = np.arange(len(used))
    small = index[tris][:, _SPLIT].reshape(-1, 3)
    extra: dict[str, Any] = {}
    if shapes:
        extra["shapes"] = [{"title": title, "value": float(value), "unit": unit} for title, value, unit, _ in shapes]
    head = {**head, "vertices": len(used), "triangles": len(small), "faces": faces,
            "fields": [{"key": k, "unit": u, "min": float(v[used].min()), "max": float(v[used].max())} for k, u, v in fields], **extra}
    text = json.dumps(head, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()
    text += b" " * (-len(text) % 4)
    out = [b"A3DR", struct.pack("<II", 1, len(text)), text, nodes[used].astype("<f4").tobytes(), displacement[used].astype("<f4").tobytes(),
           *(v[used].astype("<f4").tobytes() for _, _, v in fields), small.astype("<u4").tobytes(), np.repeat(tri_face, 4).astype("<u4").tobytes()]
    if shapes:
        out += [v[used].astype("<f4").tobytes() for _, _, _, v in shapes]
    return b"".join(out)


def header(raw: bytes) -> tuple[dict[str, Any], int]:
    try:
        version, size = struct.unpack_from("<II", raw, 4)
        if raw[:4] != b"A3DR" or version != 1:
            raise ValueError("firma")
        head = json.loads(raw[12 : 12 + size])
        n, t, k, s = head["vertices"], head["triangles"], len(head["fields"]), len(head.get("shapes", []))
        if min(n, t, k, s) < 0 or len(raw) != 12 + size + n * 4 * (6 + k + 3 * s) + t * 16:
            raise ValueError("tamaño")
        return head, 12 + size
    except (ValueError, KeyError, TypeError, struct.error) as exc:
        raise _bad(str(exc)) from exc


def decode(raw: bytes) -> Result:
    head, at = header(raw)
    n, t = head["vertices"], head["triangles"]
    k = len(head["fields"])
    floats = np.frombuffer(raw, "<f4", n * (6 + k), at)
    ints = np.frombuffer(raw, "<u4", t * 4, at + floats.nbytes)
    if t and (ints[: t * 3].max() >= n or ints[t * 3 :].max() >= len(head["faces"])):
        raise _bad("índices")
    at_shapes = at + floats.nbytes + ints.nbytes
    shapes = [np.frombuffer(raw, "<f4", n * 3, at_shapes + i * n * 12).reshape(-1, 3) for i in range(len(head.get("shapes", [])))]
    return Result(head, floats[: n * 3].reshape(-1, 3), floats[n * 3 : n * 6].reshape(-1, 3),
                  {f["key"]: floats[n * (6 + i) : n * (7 + i)] for i, f in enumerate(head["fields"])},
                  ints[: t * 3].reshape(-1, 3), ints[t * 3 :], shapes)
