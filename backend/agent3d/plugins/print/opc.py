"""Lector de los perfiles empaquetados de OrcaSlicer 2.5 (`<fabricante>.opc`).

Desde la 2.5 la distribución trae los perfiles en este formato en vez de miles de JSON. Implementación propia a partir de la
documentación del formato (docs/HLSD/preset-cache.md de OrcaSlicer): cabecera de 20 bytes con CRC, diccionario de claves
y tipos, perfiles del fabricante y tres listas de perfiles. Cada perfil trae solo lo que cambia respecto a su padre.
"""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path
from typing import Any

import numpy as np

_VECTOR = 0x4000
_INT_NIL = 2**31 - 1
KINDS = ("process", "filament", "machine")  # En el orden del archivo


class _Reader:
    def __init__(self, data: bytes) -> None:
        self.data, self.at = data, 0

    def take(self, fmt: str) -> Any:
        value = struct.unpack_from("<" + fmt, self.data, self.at)[0]
        self.at += struct.calcsize("<" + fmt)
        return value

    def size(self) -> int:
        n = self.take("Q")
        if n > len(self.data) - self.at:
            raise ValueError("longitud imposible")
        return n

    def text(self) -> str:
        n = self.size()
        self.at += n
        return self.data[self.at - n : self.at].decode("utf-8", "replace")

    def texts(self) -> list[str]:
        return [self.text() for _ in range(self.size())]

    def array(self, dtype: str) -> list[Any]:
        n, width = self.size(), np.dtype(dtype).itemsize
        if n * width > len(self.data) - self.at:
            raise ValueError("longitud imposible")
        out = np.frombuffer(self.data, dtype, n, self.at)
        self.at += n * width
        return out.tolist()


def _num(v: float) -> str:
    return "nil" if math.isnan(v) else format(v, ".10g")


def _int(v: int) -> str:
    return "nil" if v == _INT_NIL else str(v)


def _pct(v: float) -> str:
    return "nil" if math.isnan(v) else f"{_num(v)}%"


def _point(r: _Reader) -> str:
    return f"{_num(r.take('d'))}x{_num(r.take('d'))}"


def _value(r: _Reader, kind: int, enums: list[str]) -> Any:
    """El valor con el mismo texto que tendría en un perfil JSON."""
    base = kind & ~_VECTOR
    if base == 9:
        out = []
        for _ in range(r.take("I")):
            i = r.take("H")
            out.append(_int(r.take("i")) if i == 0 else enums[i])
        return out if kind & _VECTOR else out[0]
    if kind == _VECTOR + 10:
        return ["#".join(_point(r) for _ in range(r.size())) for _ in range(r.size())]
    if kind == _VECTOR + 11:
        return [",".join(map(_int, r.array("<i4"))) for _ in range(r.size())]
    if kind & _VECTOR:
        match base:
            case 1:
                return [_num(v) for v in r.array("<f8")]
            case 2:
                return [_int(v) for v in r.array("<i4")]
            case 3:
                return r.texts()
            case 4:
                return [_pct(v) for v in r.array("<f8")]
            case 5:
                return [_float_or_percent(r) for _ in range(r.size())]
            case 6:
                return [_point(r) for _ in range(r.size())]
            case 8:
                return ["nil" if v == 255 else str(int(bool(v))) for v in r.array("u1")]
    match kind:
        case 1:
            return _num(r.take("d"))
        case 2:
            return _int(r.take("i"))
        case 3:
            return r.text()
        case 4:
            return _pct(r.take("d"))
        case 5:
            return _float_or_percent(r)
        case 6:
            return _point(r)
        case 7:
            return ",".join(_num(r.take("d")) for _ in range(3))
        case 8:
            return str(int(bool(r.take("B"))))
    raise ValueError(f"tipo de opción desconocido: {kind}")


def _float_or_percent(r: _Reader) -> str:
    v, percent = r.take("d"), r.take("B")
    return _pct(v) if percent else _num(v)


def read(path: Path) -> dict[str, dict[str, dict[str, Any]]]:
    """{tipo: {nombre: {own, inherits, includes, instantiation}}}. ValueError si el archivo no es lo que esperamos."""
    raw = path.read_bytes()
    if len(raw) < 20 or raw[:4] != b"ZCRO":
        raise ValueError("no es un archivo .opc")
    version, size, crc = struct.unpack_from("<IQI", raw, 4)
    body = raw[20:]
    if version != 2:
        raise ValueError(f"versión {version} no admitida")
    if size != len(body) or zlib.crc32(body) != crc:
        raise ValueError("archivo dañado")
    try:
        return _read_body(_Reader(body))
    except (struct.error, IndexError) as exc:
        raise ValueError("archivo truncado") from exc


def _read_body(r: _Reader) -> dict[str, dict[str, dict[str, Any]]]:
    if r.take("I") != 2:
        raise ValueError("versión no admitida")
    r.text(), r.text()  # fabricante y versión
    keys, types, enums = r.texts(), r.array("<u2"), r.texts()
    for _ in range(r.size()):  # Fichas de fabricante: solo hay que atravesarlas
        for _ in range(6):
            r.text()
        for _ in range(r.size()):
            r.text(), r.text(), r.text(), r.take("B"), r.text(), r.texts(), r.texts(), r.texts()
            for _ in range(9):
                r.text()
        r.texts(), r.texts()
    out: dict[str, dict[str, dict[str, Any]]] = {}
    for kind in KINDS:
        entries = out[kind] = {}
        for _ in range(r.take("I")):
            name = r.text()
            r.text()
            own = {}
            for _ in range(r.take("I")):
                i = r.take("H")
                own[keys[i]] = _value(r, types[i], enums)
            inherits, includes = r.text(), r.texts()
            r.text()
            instantiation, setting_id, filament_id = r.text(), r.text(), r.text()
            r.texts()
            own.update({k: v for k, v in (("setting_id", setting_id), ("filament_id", filament_id)) if v})
            entries[name] = {"own": own, "inherits": inherits, "includes": includes, "instantiation": instantiation == "true"}
    r.take("Q")
    if r.at != len(r.data):
        raise ValueError("sobran datos")
    return out
