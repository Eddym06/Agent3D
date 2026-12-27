"""El aire junto a la pieza: qué temperatura de cabina suponer, y qué hace el ventilador de capa con cada plástico."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Literal

from ...core.materials import recognise
from . import orca

Box = Literal["heated", "closed", "open"]
OPEN = 25.0  # °C, una habitación
# (con calefacción de cabina, caja cerrada que se templa sola con la cama), °C.
_STYRENE = (60.0, 55.0)  # 55-60: lo que dio la persona y lo que pide el perfil de Bambu ASA
_HALF = (55.0, 45.0)  # Las hojas de Bambu de PET-CF, PA6-GF y PAHT-CF piden 45-60; la caja sin calefacción, por lo bajo
CABIN: dict[str, tuple[float, float]] = {**dict.fromkeys(("abs", "asa", "abs_cf", "pc", "pc_abs", "pei"), _STYRENE),
                                         **dict.fromkeys(("nylon", "nylon_cf", "pa6_cf", "pa6_gf", "pa12_cf", "paht_cf", "pet_cf", "ppa_cf", "pps_cf"), _HALF)}
WANTS_MORE = {"pc": "70-100", "pc_abs": "90-100", "pps_cf": "60-90"}  # °C que pide su fabricante
# Sin ventilador de capa según su fabricante. Lo que admiten algunos en puentes se cuenta en el aviso.
NO_FAN = {"abs": "ABS", "asa": "ASA", "abs_cf": "ABS con fibra", "pc": "PC", "pc_abs": "PC-ABS"}
_KNOWN: tuple[tuple[Box, str], ...] = (
    ("heated", r"x1e|\bh2[dsc]\b|\bx2d\b|qidi.*(q1|q2(?!c)|x-?(max|plus|smart) ?[34])|\bk2 (plus|pro)"),
    ("open", r"\ba1\b|p1p|ender|kobra(?! s1)|neptune|\bmk[34]|\bmini\b|centauri(?! carbon)|sidewinder|k1 se"),
    ("closed", r"p[12]s|\bx1\b|x1 ?c|core one|\bk1(c| max)?\b|voron (2|trident)|5m pro|centauri carbon|kobra s1"))


def box_of(home: Path, printer: str) -> Box | None:
    """Si la impresora calienta la cabina, solo la cierra o está abierta. None = no consta."""
    if not printer.strip():
        return None
    if found := next((box for box, words in _KNOWN if re.search(words, printer, re.IGNORECASE)), None):
        return found
    exe = orca.find(home)
    name = next((x["name"] for x in orca.printers(str(exe), printer)), None) if exe else None
    if not name:
        return None
    m = orca.flat(str(exe), "machine", name)
    if m.get("printer_structure") == "i3":
        return "open"  # Algunos de estos perfiles marcan una calefacción de cabina que la máquina no trae
    return "heated" if m.get("support_chamber_temp_control") == "1" else "closed" if m.get("support_air_filtration") == "1" else None


def air_for(home: Path, material: str, given: float | None, printer: str) -> tuple[float, dict[str, Any]]:
    """(°C del aire junto a la pieza, de dónde sale). Lo que dé la persona manda."""
    if given is not None:
        return given, {"from": "given", "why": "Es el que se indicó."}
    box = box_of(home, printer)
    warm = CABIN.get(material)
    if warm is None:
        return OPEN, {"from": "open", "why": "Este plástico se imprime con la puerta abierta: aire de la habitación."}
    more = f" Su fabricante pide {WANTS_MORE[material]} °C." if material in WANTS_MORE else ""
    if box == "heated":
        return warm[0], {"from": "heated", "why": f"{printer}: cabina con calefacción, a {warm[0]:g} °C. La da el sensor de la impresora: si marca otra, úsala.{more}"}
    if box == "closed":
        return warm[1], {"from": "closed", "why": f"{printer}: caja cerrada sin calefacción, que se templa con la cama. Se suponen {warm[1]:g} °C; al empezar está más fría. Mira el sensor.{more}"}
    if box == "open":
        return OPEN, {"from": "open", "why": f"{printer}: impresora abierta, aire de la habitación. Cerrada estaría a unos {warm[1]:g}-{warm[0]:g} °C y se curvaría menos.{more}"}
    return OPEN, {"from": "unknown", "why": f"{'No consta si «' + printer + '» es cerrada' if printer else 'No se dijo la impresora'}: aire de la habitación, el caso peor. "
                                            f"En una cerrada, unos {warm[1]:g}-{warm[0]:g} °C.{more}"}


def plastic_of(filament: dict[str, Any], name: str) -> str | None:
    """Material del catálogo de un perfil de filamento."""
    kind = next(iter(filament.get("filament_type") or []), "")
    return recognise(str(kind)) or recognise(name)


def _number(filament: dict[str, Any], key: str) -> float | None:
    raw = filament.get(key)
    try:
        return float(str(raw[0] if isinstance(raw, list) else raw).rstrip("%"))
    except (TypeError, ValueError, IndexError):
        return None


_FAN = re.compile(r"^M10[67]\b([^;]*)")
_TYPE = re.compile(r"^; ?(?:TYPE|FEATURE): ?(.+)")


def fan_in(text: str, usual: float = 100) -> dict[str, float]:
    """Lo más rápido que gira el ventilador de capa en el G-code, %, ya empezada la pieza: en puentes y voladizos (lo que pase de `usual`, el tope del filamento), y en lo demás."""
    start = re.search(r"^; ?(?:LAYER_CHANGE|CHANGE_LAYER)", text, re.MULTILINE)
    now, bridge, top = 0.0, False, {"normal": 0.0, "bridges": 0.0}
    for line in text[start.start() if start else 0:].splitlines():
        if line.startswith(";"):
            if m := _TYPE.match(line):
                bridge = bool(re.search(r"bridge|overhang", m.group(1), re.IGNORECASE))
        elif line.startswith("M10") and (m := _FAN.match(line)):
            words = dict(re.findall(r"([PS])([\d.]+)", m.group(1)))
            if words.get("P", "1") not in ("0", "1"):
                continue  # El auxiliar y el extractor van aparte
            now = 0.0 if line.startswith("M107") else 100 * float(words.get("S", 255)) / 255
        elif now and line.startswith("G1 ") and "E" in line:
            key = "bridges" if bridge or now > usual + 1 else "normal"
            top[key] = max(top[key], now)
    return {k: round(v) for k, v in top.items()}


def cooling(home: Path, printer: str, name: str, filament: dict[str, Any], texts: list[str]) -> dict[str, Any]:
    """Lo que hará el ventilador en este laminado y lo que conviene avisar."""
    material, seen = plastic_of(filament, name), [fan_in(t, _number(filament, "fan_max_speed") or (0 if filament.get("fan_max_speed") else 100)) for t in texts]
    out: dict[str, Any] = {"material": material, "fan_percent": max((s["normal"] for s in seen), default=0), "fan_bridges_percent": max((s["bridges"] for s in seen), default=0),
                           "chamber": _number(filament, "chamber_temperature") or None, "box": box_of(home, printer)}
    warnings = []
    if material in NO_FAN and out["fan_percent"] > 0:
        warnings.append(f"{NO_FAN[material]} con el ventilador de capa hasta un {out['fan_percent']:.0f} %: enfría de golpe, se curva más y las capas se pegan peor. Pon `fan` = 0. "
                        "Algunos fabricantes admiten poco en puentes y piezas diminutas; cuánto cambia la curva no se puede calcular: no hay medidas publicadas.")
    if material in CABIN and out["box"] == "open":
        warnings.append("Este plástico pide una impresora cerrada: al aire, las esquinas se levantan.")
    return {**out, "warnings": warnings}
