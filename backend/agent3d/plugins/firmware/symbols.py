"""Bluetooth de un ESP32: el emulador hace de radio en lugar del código cerrado del chip, y para eso necesita saber dónde está
cada función. Esa lista va en el ELF, que pesa más de 10 MB: aquí se queda solo con ella y se pega detrás de la imagen.

La imagen lleva la huella del ELF del que salió y el emulador la comprueba, así que se le pone la del ELF recortado.
"""

from __future__ import annotations

import hashlib
import struct
from functools import reduce
from operator import xor

APP = 0x10000  # Dónde pone Arduino el programa en la memoria flash
MARK = b"A3DSYMS1"
RADIO = b"esp_bt_controller_init"
_SHA_AT = 144  # `app_elf_sha256` dentro de `esp_app_desc_t`, que abre el primer segmento


def trimmed(elf: bytes) -> bytes | None:
    """Un ELF con los nombres y direcciones de funciones y variables, y nada más. None si el programa no usa Bluetooth."""
    offset, = struct.unpack_from("<I", elf, 32)
    size, count = struct.unpack_from("<2H", elf, 46)
    heads = [struct.unpack_from("<10I", elf, offset + i * size) for i in range(count)]
    table = next((h for h in heads if h[1] == 2), None)
    if table is None:
        return None
    text, rows, names, found = heads[table[6]][4], bytearray(16), bytearray(b"\0"), False
    for at in range(table[4], table[4] + table[5], 16):
        name, value, length, info, other, _ = struct.unpack_from("<3I2BH", elf, at)
        if info & 15 not in (1, 2) or not value:
            continue
        word = elf[text + name : elf.index(b"\0", text + name)]
        found |= word == RADIO
        rows += struct.pack("<3I2BH", len(names), value, length, info, other, 0xFFF1)
        names += word + b"\0"
    if not found:
        return None
    tail = b"\0.symtab\0.strtab\0"
    a = 52
    b, c = a + len(rows), a + len(rows) + len(names)
    end = (c + len(tail) + 3) & ~3
    head = bytearray(elf[:52])
    struct.pack_into("<I", head, 28, 0)
    struct.pack_into("<I", head, 32, end)
    struct.pack_into("<5H", head, 42, 0, 0, 40, 4, 3)
    sections = [(0,) * 10, (1, 2, 0, 0, a, len(rows), 2, 1, 4, 16), (9, 3, 0, 0, b, len(names), 0, 0, 1, 0), (9, 3, 0, 0, c, len(tail), 0, 0, 1, 0)]
    return bytes((head + rows + names + tail).ljust(end, b"\0")) + b"".join(struct.pack("<10I", *s) for s in sections)


def attach(image: bytes, elf: bytes) -> bytes:
    """La imagen con su lista de funciones detrás, si usa Bluetooth; si no, tal cual."""
    small = trimmed(elf)
    if small is None:
        return image
    out, at, spans = bytearray(image), APP + 24, []
    for _ in range(out[APP + 1]):
        size, = struct.unpack_from("<I", out, at + 4)
        spans.append((at + 8, at + 8 + size))
        at += 8 + size
    end = at + 16 - (at - APP) % 16
    if hashlib.sha256(out[APP:end]).digest() != out[end : end + 32]:
        return image  # No es la forma que conocemos: mejor sin Bluetooth que con la imagen rota
    sha = spans[0][0] + _SHA_AT
    out[sha : sha + 32] = hashlib.sha256(small).digest()
    out[end - 1] = reduce(xor, (x for a, b in spans for x in out[a:b]), 0xEF)
    out[end : end + 32] = hashlib.sha256(out[APP:end]).digest()
    return bytes(out) + small + struct.pack("<I", len(small)) + MARK
