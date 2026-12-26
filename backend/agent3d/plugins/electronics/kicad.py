"""Leer placas y esquemas de KiCad sin lanzar KiCad: son texto con paréntesis y se leen con cuidado.

La placa se pasa a los ejes de Agent3D: X igual, Y cambiada de signo (KiCad tiene la Y hacia abajo) y Z arriba.
Los pines de un conector quedan con su nombre impreso para poder cablearlos por comandos.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from ...core.models import Document, Part, Pose
from .net import LEVELS
from .net import review as _net_review
from .schema import SILENT_KINDS, Component, Electronics, Wire, catalog, check, load, store

MAX_BYTES = 128 * 1024 * 1024
MAX_DEPTH = 160
PCB_VERSIONS = {
    20211014, 20221018, 20240108, 20241030, 20241229, 20250513, 20250907, 20260206,
}
SCH_VERSIONS = {
    20211123, 20230121, 20230819, 20231120, 20240108, 20241229, 20250114, 20250610, 20250901, 20260101,
}
_TOKEN = re.compile(r'\s*(?:(\()|(\))|"((?:[^"\\]|\\.)*)"|([^\s()"]+)|([^\s]))', re.S)
_OPEN, _CLOSE = object(), object()
_SKIP = {
    "fp_line", "fp_poly", "fp_arc", "fp_circle", "fp_rect", "fp_curve", "fp_text_box", "fp_dimension",
    "gr_text", "gr_text_box", "dimension", "model", "embedded_fonts", "effects",
    "stroke", "fill", "font", "polyline", "rectangle", "bezier", "circle", "text", "text_box",
}
_PART_NUMBERS = {
    "arduino_uno": ["Arduino Uno", "Arduino Uno R3", "A000066", "UNO R3"],
    "arduino_nano": ["Arduino Nano", "A000005", "NANO R3"],
    "arduino_mega": ["Arduino Mega", "Mega 2560", "A000067"],
    "arduino_leonardo": ["Arduino Leonardo", "A000057"],
    "arduino_uno_r4_wifi": ["Arduino Uno R4", "UNO R4 WiFi", "ABX00087"],
    "esp32_c3_supermini": ["ESP32-C3", "ESP32C3", "SuperMini"],
    "esp32_cam": ["ESP32-CAM", "ESP32CAM"],
    "esp32_devkit_v1": ["ESP32 DevKit", "ESP32-DevKitC", "DOIT DevKit"],
    "esp32_p4_function_ev": ["ESP32-P4-Function-EV", "ESP32-P4"],
    "esp32_p4_wifi6": ["ESP32-P4-WIFI6", "Waveshare ESP32-P4"],
    "esp32_s3_devkitc": ["ESP32-S3-DevKitC", "ESP32-S3"],
    "hc_sr04": ["HC-SR04", "HCSR04"],
    "dht22": ["DHT22", "AM2302"],
    "imu_mpu6050": ["MPU-6050", "MPU6050", "GY-521"],
    "ir_obstacle_fc51": ["FC-51", "FC51"],
    "light_ldr": ["LDR", "GL5528"],
    "limit_switch": ["Limit Switch"],
    "line_tcrt5000": ["TCRT5000"],
    "lidar_d500": ["D500", "STL-19P"],
    "motor_dc_130": ["DC 130", "130"],
    "pir_hc_sr501": ["HC-SR501", "HCSR501"],
    "servo_sg90": ["SG90", "SG-90"],
    "servo_mg90s": ["MG90S"],
    "servo_mg996r": ["MG996R"],
    "driver_l298n": ["L298N"],
    "sharp_gp2y0a21": ["GP2Y0A21", "GP2Y0A21YK0F"],
    "lcd1602_i2c": ["LCD1602", "1602", "PCF8574"],
}


def _fail(code: str, message: str, hint: str, **details: Any) -> A3DError:
    return A3DError(code, message, status=422, hint=hint, details=details or None)


def _unescape(text: str) -> str:
    if "\\" not in text:
        return text
    out, i = [], 0
    while i < len(text):
        c = text[i]
        if c == "\\" and i + 1 < len(text):
            i += 1
            out.append({"n": "\n", "r": "\r", "t": "\t"}.get(text[i], text[i]))
        else:
            out.append(c)
        i += 1
    return "".join(out)


def _tokens(text: str) -> Iterator[Any]:
    pos = 0
    for m in _TOKEN.finditer(text):
        pos = m.end()
        a, b, quoted, atom, odd = m.groups()
        if a:
            yield _OPEN
        elif b:
            yield _CLOSE
        elif quoted is not None:
            yield _unescape(quoted)
        elif atom is not None:
            yield atom
        elif odd is not None:
            raise _fail("kicad_invalid", "El archivo de KiCad tiene un carácter que no se puede leer.", "Vuelve a guardarlo desde KiCad.")
        if pos >= len(text):
            break
    if pos < len(text) and text[pos:].strip():
        raise _fail("kicad_invalid", "Sobran datos después del final del archivo de KiCad.", "Vuelve a guardarlo desde KiCad.")


class _Reader:
    def __init__(self, text: str, root: str) -> None:
        self.it = _tokens(text)
        self.root = root
        self.look: Any = None
        self.end = False

    def peek(self) -> Any:
        if self.look is None and not self.end:
            try:
                self.look = next(self.it)
            except StopIteration:
                self.end = True
        return self.look

    def take(self) -> Any:
        value = self.peek()
        self.look = None
        return value

    def open_root(self) -> None:
        if self.take() is not _OPEN:
            raise _fail("kicad_invalid", "El archivo no empieza por una lista de KiCad.", "Debe empezar por (kicad_pcb … o (kicad_sch …).")
        name = self.take()
        if name != self.root:
            raise _fail("kicad_invalid", f"Se esperaba «{self.root}» y se encontró «{name}».", "Comprueba que el archivo sea del tipo correcto.")

    def items(self) -> Iterator[list[Any]]:
        while True:
            token = self.peek()
            if token is _CLOSE:
                self.take()
                break
            if token is None:
                raise _fail("kicad_invalid", "Falta cerrar el paréntesis del archivo de KiCad.", "El archivo está cortado o dañado.")
            value = self.parse(1)
            if isinstance(value, list):
                yield value
        if self.peek() is not None:
            raise _fail("kicad_invalid", "Sobran datos después del final del archivo de KiCad: los paréntesis no cuadran.", "Vuelve a guardarlo desde KiCad; puede estar dañado.")

    def parse(self, depth: int) -> Any:
        if depth > MAX_DEPTH:
            raise _fail("kicad_invalid", "El archivo de KiCad tiene demasiados paréntesis anidados.", "Puede estar dañado.")
        token = self.take()
        if token is _OPEN:
            tag = self.take()
            if not isinstance(tag, str):
                raise _fail("kicad_invalid", "Hay una lista sin nombre en el archivo de KiCad.", "El archivo está dañado.")
            if tag in _SKIP:
                self._skip()
                return [tag] if tag == "filled_polygon" else None
            out = [tag]
            while True:
                token = self.peek()
                if token is _CLOSE:
                    self.take()
                    return out
                if token is None:
                    raise _fail("kicad_invalid", f"Falta cerrar «{tag}» en el archivo de KiCad.", "El archivo está cortado o dañado.")
                out.append(self.parse(depth + 1))
        if token is _CLOSE:
            raise _fail("kicad_invalid", "Hay un paréntesis de cierre que sobra en el archivo de KiCad.", "El archivo está dañado.")
        if token is None:
            raise _fail("kicad_invalid", "El archivo de KiCad está vacío o cortado.", "Vuelve a guardarlo desde KiCad.")
        return token

    def _skip(self) -> None:
        depth = 1
        while depth:
            token = self.take()
            if token is None:
                raise _fail("kicad_invalid", "Falta cerrar una lista en el archivo de KiCad.", "El archivo está cortado o dañado.")
            if token is _OPEN:
                depth += 1
            elif token is _CLOSE:
                depth -= 1


def _items(text: str, root: str) -> Iterator[list[Any]]:
    reader = _Reader(text, root)
    reader.open_root()
    yield from reader.items()


def _child(expr: list[Any], name: str) -> list[Any] | None:
    return next((x for x in expr[1:] if isinstance(x, list) and x and x[0] == name), None)


def _children(expr: list[Any], name: str) -> list[list[Any]]:
    return [x for x in expr[1:] if isinstance(x, list) and x and x[0] == name]


def _text(expr: list[Any], name: str, default: str = "") -> str:
    item = _child(expr, name)
    return str(item[1]) if item is not None and len(item) > 1 else default


def _num(value: Any, what: str = "número") -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise _fail("kicad_invalid", f"Se esperaba un {what} y se encontró «{value}».", "El archivo está dañado.") from exc
    if not math.isfinite(number):
        raise _fail("kicad_invalid", f"El {what} no es un número válido.", "El archivo está dañado.")
    return number


def _read_text(path: Path, root: str, versions: set[int]) -> tuple[str, int]:
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise _fail("kicad_not_found", f"No se puede leer «{path.name}».", "Comprueba que el archivo existe y tiene permiso de lectura.") from exc
    if size > MAX_BYTES:
        raise _fail("kicad_too_large", f"«{path.name}» ocupa {size / 1048576:.1f} MiB y el límite es {MAX_BYTES / 1048576:.0f} MiB.",
                    "Divide o exporta una placa más pequeña.")
    if size == 0:
        raise _fail("kicad_invalid", f"«{path.name}» está vacío.", "Vuelve a guardarlo desde KiCad.")
    try:
        text = path.read_text("utf-8-sig")
        text = text.replace(")filter_ratio", ")(filter_ratio")  # Una versión de KiCad lo escribe así en las gotas de los pads y lo abre sin quejarse
    except (OSError, UnicodeDecodeError) as exc:
        raise _fail("kicad_invalid", f"«{path.name}» no es texto UTF-8 de KiCad.", "Vuelve a guardarlo desde KiCad.") from exc
    if "\x00" in text:
        raise _fail("kicad_invalid", f"«{path.name}» parece binario, no una placa de KiCad.", "Elige un archivo .kicad_pcb o .kicad_sch de texto.")
    version = None
    try:
        for item in _items(text, root):
            if item[0] == "version" and len(item) > 1:
                version = int(item[1])
                break
    except (ValueError, IndexError) as exc:
        raise _fail("kicad_invalid", f"«{path.name}» no tiene una versión legible.", "El archivo está dañado.") from exc
    if version is None:
        raise _fail("kicad_invalid", f"«{path.name}» no dice de qué versión de KiCad es.", "Vuelve a guardarlo desde KiCad.")
    if version not in versions:
        raise _fail("kicad_version", f"«{path.name}» es de la versión {version} de KiCad, que no conozco.",
                    "Ábrelo con una versión de KiCad que sepa leer Agent3D o actualiza Agent3D.")
    return text, version


def parse_value(text: str) -> float | None:
    """Lee un valor de electrónica: 4k7, 4.7k, 0R1, 100n y 10uF dan ohmios, faradios o lo que indique el sufijo."""
    if not isinstance(text, str):
        return None
    raw = text.strip()
    raw = raw.replace("µ", "u").replace("μ", "u").replace("Ω", "").replace(" ", "").replace(",", ".")
    if not raw:
        return None
    low = raw.lower()
    for word in ("megohm", "meg", "ohm", "ohms"):
        if low.endswith(word):
            raw = raw[: -len(word)] + ("M" if word.startswith("meg") else "")
            low = raw.lower()
            break
    # Un sufijo de unidad al final no cambia la escala, solo dice qué se mide.
    match = re.fullmatch(r"(\d+(?:\.\d+)?)([pnumkKMGRr]?)(\d*)([A-Za-z]*)", raw)
    if not match:
        return None
    number, prefix, tail, unit = match.groups()
    allowed = ("", "f", "h", "v", "a", "hz")
    if unit.lower() not in allowed:
        return None
    if tail and not prefix:
        return None
    factors = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "R": 1.0, "r": 1.0, "k": 1e3, "K": 1e3, "M": 1e6, "G": 1e9}
    factor = factors.get(prefix, 1.0) if prefix else 1.0
    if tail:
        value = float(f"{number}.{tail}") * factor
    else:
        value = float(number) * factor
    return value


def _norm(text: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(text or "").lower())


def _aliases(type_id: str, spec: dict[str, Any]) -> list[str]:
    values = [type_id, spec.get("name", ""), *(spec.get("part_numbers") or []), *_PART_NUMBERS.get(type_id, [])]
    return [a for a in (_norm(v) for v in values) if len(a) >= 2]


def _matches(candidates: list[str], aliases: list[str]) -> bool:
    for candidate in candidates:
        if not candidate:
            continue
        whole = _norm(candidate)
        tokens = [_norm(t) for t in re.split(r"[\s:/_,()\[\]{}]+", candidate) if t]
        for alias in aliases:
            if whole == alias or alias in tokens:
                return True
            if len(alias) >= 5 and (whole.startswith(alias) or alias in whole):
                return True
    return False


def _net_ref(expr: Any, netmap: dict[int, str]) -> str:
    if not isinstance(expr, list) or len(expr) < 2:
        return ""
    if len(expr) >= 3 and isinstance(expr[1], str) and isinstance(expr[2], str) and expr[1].lstrip("-").isdigit():
        return expr[2]
    value = expr[1]
    if isinstance(value, str) and value.lstrip("-").isdigit():
        return netmap.get(int(value), "")
    return str(value)


def _pad_drill(pad: list[Any]) -> tuple[float | None, list[float] | None]:
    drill = _child(pad, "drill")
    if drill is None:
        return None, None
    nums: list[float] = []
    for x in drill[1:]:
        if isinstance(x, str):
            try:
                nums.append(float(x))
            except ValueError:
                pass
    if not nums:
        return None, None
    if len(nums) >= 2:
        return None, nums[:2]
    return nums[0], None


def _kicad_abs(fx: float, fy: float, rot: float, px: float, py: float) -> tuple[float, float]:
    """La fórmula de KiCad: la Y va hacia abajo y el giro positivo se ve al revés que en nuestros ejes."""
    rad = math.radians(rot)
    return fx + px * math.cos(rad) + py * math.sin(rad), fy - px * math.sin(rad) + py * math.cos(rad)


def _parse_footprint(expr: list[Any], netmap: dict[int, str]) -> dict[str, Any]:
    footprint = str(expr[1]) if len(expr) > 1 else ""
    layer = _text(expr, "layer", "F.Cu")
    at = _child(expr, "at")
    fx = _num(at[1]) if at and len(at) > 1 else 0.0
    fy = _num(at[2]) if at and len(at) > 2 else 0.0
    rot = _num(at[3]) if at and len(at) > 3 else 0.0
    props: dict[str, str] = {}
    for prop in _children(expr, "property"):
        if len(prop) >= 3:
            props[str(prop[1])] = str(prop[2])
    for text in _children(expr, "fp_text"):
        if len(text) >= 3 and str(text[1]).lower() in ("reference", "value"):
            props.setdefault("Reference" if str(text[1]).lower() == "reference" else "Value", str(text[2]))
    pads = []
    for pad in _children(expr, "pad"):
        number = str(pad[1]) if len(pad) > 1 else ""
        kind = str(pad[2]) if len(pad) > 2 else ""
        shape = str(pad[3]) if len(pad) > 3 else ""
        pat = _child(pad, "at")
        px = _num(pat[1]) if pat and len(pat) > 1 else 0.0
        py = _num(pat[2]) if pat and len(pat) > 2 else 0.0
        pangle = _num(pat[3]) if pat and len(pat) > 3 else rot
        ax, ay = _kicad_abs(fx, fy, rot, px, py)
        size = _child(pad, "size")
        sx = _num(size[1]) if size and len(size) > 1 else 0.0
        sy = _num(size[2]) if size and len(size) > 2 else sx
        drill, drill_oval = _pad_drill(pad)
        net = _net_ref(_child(pad, "net"), netmap)
        layers = _child(pad, "layers")
        pads.append({
            "number": number, "type": kind, "shape": shape, "net": net,
            "kicad_x": ax, "kicad_y": ay, "angle": pangle,
            "size": [sx, sy], "drill": drill, "drill_oval": drill_oval,
            "layers": [str(x) for x in layers[1:]] if layers else [],
            "pinfunction": _text(pad, "pinfunction", ""),
        })
    path = _text(expr, "path", "")
    return {
        "footprint": footprint, "layer": layer, "side": "top" if layer == "F.Cu" else "bottom" if layer == "B.Cu" else layer,
        "kicad_x": fx, "kicad_y": fy, "rotation": rot,
        "reference": props.get("Reference", ""), "value": props.get("Value", ""),
        "properties": props, "uuid": _text(expr, "uuid", ""), "path": path,
        "sheetfile": _text(expr, "sheetfile", ""), "pads": pads,
        "attr": _text(expr, "attr", ""),
    }


def _edge_layer(expr: list[Any]) -> bool:
    return _text(expr, "layer", "") == "Edge.Cuts"


def _pts(expr: list[Any]) -> list[tuple[float, float]]:
    pts = _child(expr, "pts")
    if pts is None:
        return []
    out = []
    for xy in _children(pts, "xy"):
        if len(xy) >= 3:
            out.append((_num(xy[1]), _num(xy[2])))
    return out


def _arc_points(start: tuple[float, float], mid: tuple[float, float], end: tuple[float, float], steps: int = 24) -> list[tuple[float, float]]:
    """Pasa un arco por sus tres puntos a una polilínea corta."""
    ax, ay = start
    bx, by = mid
    cx, cy = end
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-9:
        return [start, end]
    ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay) + (cx * cx + cy * cy) * (ay - by)) / d
    uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx) + (cx * cx + cy * cy) * (bx - ax)) / d
    r = math.hypot(ax - ux, ay - uy)
    a0, a1, am = math.atan2(ay - uy, ax - ux), math.atan2(cy - uy, cx - ux), math.atan2(by - uy, bx - ux)
    def span(a: float, b: float) -> float:
        d = (b - a) % (2 * math.pi)
        return d
    ccw = span(a0, am) <= span(a0, a1)
    total = span(a0, a1) if ccw else -span(a1, a0)
    if not ccw:
        total = -((a0 - a1) % (2 * math.pi))
    return [(ux + r * math.cos(a0 + total * i / steps), uy + r * math.sin(a0 + total * i / steps)) for i in range(steps + 1)]


def _parse_edges(expr: list[Any]) -> list[dict[str, Any]]:
    tag = expr[0]
    if tag == "gr_line":
        a, b = _child(expr, "start"), _child(expr, "end")
        if a and b:
            return [{"kind": "path", "points": [(_num(a[1]), _num(a[2])), (_num(b[1]), _num(b[2]))]}]
    if tag == "gr_rect":
        a, b = _child(expr, "start"), _child(expr, "end")
        if a and b:
            x0, y0, x1, y1 = _num(a[1]), _num(a[2]), _num(b[1]), _num(b[2])
            return [{"kind": "loop", "points": [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]}]
    if tag == "gr_poly":
        pts = _pts(expr)
        if len(pts) >= 3:
            return [{"kind": "loop", "points": pts}]
    if tag == "gr_circle":
        center, end = _child(expr, "center"), _child(expr, "end")
        if center and end:
            cx, cy = _num(center[1]), _num(center[2])
            r = math.hypot(_num(end[1]) - cx, _num(end[2]) - cy)
            if r > 0:
                pts = [(cx + r * math.cos(2 * math.pi * i / 48), cy + r * math.sin(2 * math.pi * i / 48)) for i in range(48)]
                return [{"kind": "loop", "points": pts, "circle": (cx, cy, r)}]
    if tag == "gr_arc":
        a, b, c = _child(expr, "start"), _child(expr, "mid"), _child(expr, "end")
        if a and b and c:
            start, mid, end = (_num(a[1]), _num(a[2])), (_num(b[1]), _num(b[2])), (_num(c[1]), _num(c[2]))
            return [{"kind": "path", "points": _arc_points(start, mid, end)}]
    return []


def _loops(edges: list[dict[str, Any]]) -> tuple[list[list[tuple[float, float]]], int]:
    closed = [e["points"] for e in edges if e["kind"] == "loop"]
    open_polys = [e["points"] for e in edges if e["kind"] != "loop" and len(e["points"]) >= 2]
    tol = 0.01
    used = [False] * len(open_polys)
    unclosed = 0
    for i in range(len(open_polys)):
        if used[i]:
            continue
        used[i] = True
        chain = list(open_polys[i])
        while True:
            if len(chain) > 1 and math.hypot(chain[0][0] - chain[-1][0], chain[0][1] - chain[-1][1]) <= tol:
                closed.append(chain)
                chain = []
                break
            found = False
            for j, pts in enumerate(open_polys):
                if used[j]:
                    continue
                if math.hypot(pts[0][0] - chain[-1][0], pts[0][1] - chain[-1][1]) <= tol:
                    chain.extend(pts[1:])
                    used[j] = True
                    found = True
                    break
                if math.hypot(pts[-1][0] - chain[-1][0], pts[-1][1] - chain[-1][1]) <= tol:
                    chain.extend(reversed(pts[:-1]))
                    used[j] = True
                    found = True
                    break
            if not found:
                break
        if chain:
            if len(chain) >= 3 and math.hypot(chain[0][0] - chain[-1][0], chain[0][1] - chain[-1][1]) <= tol:
                closed.append(chain)
            else:
                unclosed += 1
    clean = []
    for loop in closed:
        points = [loop[0]]
        for p in loop[1:]:
            if math.hypot(p[0] - points[-1][0], p[1] - points[-1][1]) > 1e-6:
                points.append(p)
        if len(points) > 1 and math.hypot(points[0][0] - points[-1][0], points[0][1] - points[-1][1]) < 1e-6:
            points.pop()
        if len(points) >= 3:
            clean.append(points)
    return clean, unclosed


def _area(points: list[tuple[float, float]]) -> float:
    return abs(sum(points[i][0] * points[(i + 1) % len(points)][1] - points[(i + 1) % len(points)][0] * points[i][1] for i in range(len(points))) / 2)


def _inside(point: tuple[float, float], loop: list[tuple[float, float]]) -> bool:
    x, y = point
    inside = False
    for i in range(len(loop)):
        x0, y0 = loop[i]
        x1, y1 = loop[(i + 1) % len(loop)]
        if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / (y1 - y0) + x0:
            inside = not inside
    return inside


def _center(points: list[tuple[float, float]]) -> tuple[float, float]:
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2


def _conv(x: float, y: float, center: tuple[float, float]) -> tuple[float, float]:
    return round(x - center[0], 6), round(-(y - center[1]), 6)


def _side_layer(side: str) -> str:
    return "F.Cu" if side == "top" else "B.Cu" if side == "bottom" else side


def _read_board_raw(path: Path) -> dict[str, Any]:
    text, version = _read_text(path, "kicad_pcb", PCB_VERSIONS)
    netmap: dict[int, str] = {}
    pieces: list[dict[str, Any]] = []
    segments: list[dict[str, Any]] = []
    arcs: list[dict[str, Any]] = []
    vias: list[dict[str, Any]] = []
    zones: list[dict[str, Any]] = []
    edge_exprs: list[dict[str, Any]] = []
    thickness = 1.6
    copper_layers: list[tuple[float, str]] = []
    try:
        for item in _items(text, "kicad_pcb"):
            tag = item[0]
            if tag == "general":
                t = _child(item, "thickness")
                if t is not None and len(t) > 1:
                    thickness = _num(t[1], "grosor")
            elif tag == "layers":
                for child in item[1:]:
                    if isinstance(child, list) and len(child) >= 2 and isinstance(child[1], str) and child[1].endswith(".Cu") and child[1] != "*.Cu":
                        try:
                            number = float(child[0])
                        except (TypeError, ValueError):
                            number = len(copper_layers)
                        if child[1] not in {name for _, name in copper_layers}:
                            copper_layers.append((number, child[1]))
            elif tag == "net":
                if len(item) >= 3:
                    try:
                        netmap[int(item[1])] = str(item[2])
                    except (TypeError, ValueError):
                        pass
            elif tag == "footprint":
                pieces.append(_parse_footprint(item, netmap))
            elif tag == "segment":
                start, end = _child(item, "start"), _child(item, "end")
                if start and end:
                    segments.append({
                        "start": (_num(start[1]), _num(start[2])), "end": (_num(end[1]), _num(end[2])),
                        "width": _num(_child(item, "width")[1]) if _child(item, "width") else 0.0,
                        "layer": _text(item, "layer", ""), "net": _net_ref(_child(item, "net"), netmap),
                    })
            elif tag == "arc":
                a, b, c = _child(item, "start"), _child(item, "mid"), _child(item, "end")
                if a and b and c:
                    arcs.append({
                        "start": (_num(a[1]), _num(a[2])), "mid": (_num(b[1]), _num(b[2])), "end": (_num(c[1]), _num(c[2])),
                        "width": _num(_child(item, "width")[1]) if _child(item, "width") else 0.0,
                        "layer": _text(item, "layer", ""), "net": _net_ref(_child(item, "net"), netmap),
                    })
            elif tag == "via":
                at = _child(item, "at")
                if at:
                    layers = _child(item, "layers")
                    vias.append({
                        "at": (_num(at[1]), _num(at[2])),
                        "size": _num(_child(item, "size")[1]) if _child(item, "size") else 0.0,
                        "drill": _num(_child(item, "drill")[1]) if _child(item, "drill") else 0.0,
                        "layers": [str(x) for x in layers[1:]] if layers else [],
                        "net": _net_ref(_child(item, "net"), netmap),
                    })
            elif tag == "zone":
                layer = _text(item, "layer", "")
                layers = _child(item, "layers")
                net = _net_ref(_child(item, "net"), netmap)
                polys = [_pts(p) for p in _children(item, "polygon")]
                fills = [_pts(fp) for fp in _children(item, "filled_polygon")]
                fills = [p for p in fills if len(p) >= 3]
                zones.append({
                    "net": net, "layer": layer, "layers": [str(x) for x in layers[1:]] if layers else ([layer] if layer else []),
                    "polygons": [p for p in polys if len(p) >= 3], "filled_polygons": fills, "filled": bool(fills),
                    "priority": int(_child(item, "priority")[1]) if _child(item, "priority") else 0,
                    "name": _text(item, "name", ""), "keepout": _child(item, "keepout") is not None,
                })
            elif tag in ("gr_line", "gr_rect", "gr_poly", "gr_circle", "gr_arc") and _edge_layer(item):
                edge_exprs.extend(_parse_edges(item))
    except A3DError:
        raise
    except (IndexError, TypeError, ValueError) as exc:
        raise _fail("kicad_invalid", f"«{path.name}» tiene una pieza que no se puede leer.", "El archivo está dañado.", details=str(exc)) from exc
    circles = [e["circle"] for e in edge_exprs if e.get("circle")]
    loops, open_paths = _loops(edge_exprs)
    outer: list[tuple[float, float]] = []
    inner_loops: list[list[tuple[float, float]]] = []
    if loops:
        loops = sorted(loops, key=_area, reverse=True)
        outer = loops[0]
        inner_loops = [loop for loop in loops[1:] if _inside(loop[0], outer)]
    center = _center(outer) if outer else (0.0, 0.0)
    holes: list[dict[str, Any]] = []
    for loop in inner_loops:
        cyx = _center(loop)
        area = _area(loop)
        radius = math.sqrt(area / math.pi) if area > 0 else 0.0
        exact = next((c for c in circles if math.hypot(c[0] - cyx[0], c[1] - cyx[1]) < 0.05 and abs(c[2] - radius) < 0.05), None)
        if exact:
            cyx, radius = (exact[0], exact[1]), exact[2]
        holes.append({"x": _conv(cyx[0], cyx[1], center)[0], "y": _conv(cyx[0], cyx[1], center)[1],
                      "diameter": round(radius * 2, 4), "kind": "cutout", "points": [_conv(x, y, center) for x, y in loop]})
    for piece in pieces:
        for pad in piece["pads"]:
            if pad["type"] == "np_thru_hole" and (pad["drill"] or pad["drill_oval"]):
                diameter = pad["drill"] or min(pad["drill_oval"] or [0])
                x, y = _conv(pad["kicad_x"], pad["kicad_y"], center)
                holes.append({"x": x, "y": y, "diameter": round(float(diameter), 4), "kind": "mounting",
                              "reference": piece["reference"], "pad": pad["number"]})
                if pad["drill_oval"]:
                    holes[-1]["drill_oval"] = pad["drill_oval"]
    # Convertir las piezas, pads, pistas, vías y zonas a los ejes de Agent3D.
    for piece in pieces:
        x, y = _conv(piece["kicad_x"], piece["kicad_y"], center)
        piece["position"] = [x, y, round(thickness if piece["side"] == "top" else 0.0, 4)]
        piece["at"] = [x, y]
        piece["angle"] = piece["rotation"]
        piece["mirrored"] = piece["side"] == "bottom"
        piece["kicad_at"] = [piece["kicad_x"], piece["kicad_y"], piece["rotation"]]
        for pad in piece["pads"]:
            px, py = _conv(pad["kicad_x"], pad["kicad_y"], center)
            pad["position"] = [px, py]
            pad["at"] = [px, py]
            pad["x"], pad["y"] = px, py
            pad["name"] = pad["number"]
    for seg in segments:
        seg["start"] = _conv(*seg["start"], center)
        seg["end"] = _conv(*seg["end"], center)
        seg["length"] = round(math.hypot(seg["end"][0] - seg["start"][0], seg["end"][1] - seg["start"][1]), 6)
        seg["type"] = "segment"
    for arc in arcs:
        arc["start"] = _conv(*arc["start"], center)
        arc["mid"] = _conv(*arc["mid"], center)
        arc["end"] = _conv(*arc["end"], center)
        pts = _arc_points(arc["start"], arc["mid"], arc["end"])
        arc["points"] = [[round(x, 6), round(y, 6)] for x, y in pts]
        arc["length"] = round(sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:], strict=False)), 6)
        arc["type"] = "arc"
    for via in vias:
        via["at"] = list(_conv(*via["at"], center))
        via["position"] = list(via["at"])
        via["x"], via["y"] = via["at"]
    for zone in zones:
        pts_all: list[list[tuple[float, float]]] = []
        area = 0.0
        for poly in zone["polygons"]:
            conv = [_conv(x, y, center) for x, y in poly]
            pts_all.append(conv)
            area += _area(conv)
        fills = [[_conv(x, y, center) for x, y in poly] for poly in zone.get("filled_polygons", [])]
        zone["filled_polygons"] = fills
        zone["filled_area"] = round(sum(_area(p) for p in fills), 4)
        zone["points"] = pts_all[0] if pts_all else []
        zone["polygons"] = pts_all
        zone["area"] = round(area, 4)
    # Redes y pines.
    nets: dict[str, list[str]] = {}
    pads_total = 0
    for piece in pieces:
        ref = piece["reference"] or "?"
        for pad in piece["pads"]:
            pads_total += 1
            if pad["number"] and pad["net"]:
                nets.setdefault(pad["net"], []).append(f"{ref}.{pad['number']}")
    for net in sorted(nets):
        nets[net] = sorted(dict.fromkeys(nets[net]))
    outline = {
        "outer": [_conv(x, y, center) for x, y in outer],
        "holes": [[_conv(x, y, center) for x, y in loop] for loop in inner_loops],
        "bounds": [min(x for x, _ in outer), min(y for _, y in outer), max(x for x, _ in outer), max(y for _, y in outer)] if outer else None,
        "closed": bool(outer) and open_paths == 0,
    }
    bounds = outline["bounds"]
    size = [round(bounds[2] - bounds[0], 4), round(bounds[3] - bounds[1], 4)] if bounds else None
    copper_layers = [name for _, name in sorted(copper_layers, key=lambda x: x[0])] or ["F.Cu", "B.Cu"]
    return {
        "file": path.name, "version": version, "thickness": round(thickness, 4), "size": size,
        "center_kicad": [round(center[0], 4), round(center[1], 4)],
        "outline": outline, "contour": outline["outer"],
        "holes": holes,
        "pieces": pieces,
        "nets": nets,
        "tracks": segments + arcs,
        "segments": segments, "arcs": arcs, "vias": vias, "zones": zones,
        "copper_layers": copper_layers,
        "counts": {"pieces": len(pieces), "nets": len(nets), "pads": pads_total,
                   "tracks": len(segments) + len(arcs), "segments": len(segments), "arcs": len(arcs),
                   "vias": len(vias), "zones": len(zones)},
    }


def _parse_schematic_raw(path: Path) -> dict[str, Any]:
    text, version = _read_text(path, "kicad_sch", SCH_VERSIONS)
    lib_pins: dict[str, dict[str, str]] = {}
    lib_props: dict[str, dict[str, str]] = {}
    symbols: list[dict[str, Any]] = []
    try:
        for item in _items(text, "kicad_sch"):
            if item[0] == "lib_symbols":
                for sym in _children(item, "symbol"):
                    name = str(sym[1]) if len(sym) > 1 else ""
                    pins: dict[str, str] = {}
                    props: dict[str, str] = {}
                    for prop in _children(sym, "property"):
                        if len(prop) >= 3:
                            props[str(prop[1])] = str(prop[2])
                    stack = list(sym[1:])
                    while stack:
                        node = stack.pop()
                        if not isinstance(node, list) or not node:
                            continue
                        if node[0] == "pin":
                            number = _child(node, "number")
                            pname = _child(node, "name")
                            if number and len(number) > 1:
                                pins[str(number[1])] = str(pname[1]) if pname and len(pname) > 1 else ""
                        elif node[0] == "symbol":
                            stack.extend(node[1:])
                    lib_pins[name] = pins
                    lib_props[name] = props
            elif item[0] == "symbol":
                lib_id = _text(item, "lib_id", "")
                props = {}
                for prop in _children(item, "property"):
                    if len(prop) >= 3:
                        props[str(prop[1])] = str(prop[2])
                ref = props.get("Reference", "")
                if not ref:
                    stack = list(item[1:])
                    while stack:
                        node = stack.pop()
                        if not isinstance(node, list):
                            continue
                        if node and node[0] == "reference" and len(node) > 1:
                            ref = str(node[1])
                            break
                        stack.extend(x for x in node if isinstance(x, list))
                if not ref or ref.startswith("#"):
                    continue
                at = _child(item, "at")
                sim = {k: v for k, v in props.items() if k.startswith("Sim.")}
                symbols.append({
                    "reference": ref, "value": props.get("Value", ""), "lib_id": lib_id,
                    "unit": int(_text(item, "unit", "1") or 1),
                    "uuid": _text(item, "uuid", ""), "properties": props,
                    "sim": sim, "pins": lib_pins.get(lib_id, {}),
                    "at": [_num(at[1]), _num(at[2]), _num(at[3])] if at and len(at) >= 3 else None,
                })
    except A3DError:
        raise
    except (IndexError, TypeError, ValueError) as exc:
        raise _fail("kicad_invalid", f"«{path.name}» tiene un esquema que no se puede leer.", "El archivo está dañado.", details=str(exc)) from exc
    by_ref = {s["reference"]: s for s in symbols}
    by_uuid = {s["uuid"]: s["reference"] for s in symbols if s["uuid"]}
    return {
        "file": path.name, "version": version, "symbols": symbols, "by_reference": by_ref,
        "by_uuid": by_uuid, "values": {s["reference"]: s["value"] for s in symbols},
        "sim": {s["reference"]: s["sim"] for s in symbols if s["sim"]},
    }


def read_schematic(path: str | Path) -> dict[str, Any]:
    """Lee un esquema .kicad_sch: valores, librería, pines y propiedades Sim.* de cada símbolo."""
    path = Path(path)
    if path.suffix.lower() != ".kicad_sch":
        raise _fail("kicad_invalid", f"«{path.name}» no es un esquema .kicad_sch.", "Elige un archivo .kicad_sch.")
    if not path.is_file():
        raise _fail("kicad_not_found", f"No existe el esquema «{path.name}».", "Revisa el nombre del archivo.")
    return _parse_schematic_raw(path)


def read_board(path: str | Path, schematic: str | Path | None = None) -> dict[str, Any]:
    """Lee una placa .kicad_pcb y, si está al lado, su esquema. Devuelve piezas, pads, redes, pistas, vías, zonas y agujeros en ejes de Agent3D."""
    path = Path(path)
    if path.suffix.lower() != ".kicad_pcb":
        raise _fail("kicad_invalid", f"«{path.name}» no es una placa .kicad_pcb.", "Elige un archivo .kicad_pcb.")
    if not path.is_file():
        raise _fail("kicad_not_found", f"No existe la placa «{path.name}».", "Revisa el nombre del archivo.")
    board = _read_board_raw(path)
    scheme_path = Path(schematic) if schematic else path.with_suffix(".kicad_sch")
    if scheme_path.is_file():
        scheme = _parse_schematic_raw(scheme_path)
        board["schematic"] = scheme
        for piece in board["pieces"]:
            sym = scheme["by_reference"].get(piece["reference"])
            if sym is None and piece["path"]:
                last = piece["path"].rstrip("/").split("/")[-1]
                ref = scheme["by_uuid"].get(last)
                sym = scheme["by_reference"].get(ref) if ref else None
            if sym is None:
                continue
            if sym["value"]:
                piece["value"] = sym["value"]
            merged = {**piece["properties"], **sym["properties"]}
            piece["properties"] = merged
            piece["schematic"] = {"reference": sym["reference"], "value": sym["value"], "lib_id": sym["lib_id"],
                                  "properties": sym["properties"], "sim": sym["sim"], "pins": sym["pins"]}
    board["sha256"] = _fingerprint(path)
    return _annotate_board(board)


def _board_counts(board: dict[str, Any]) -> dict[str, int]:
    counts = dict(board["counts"])
    counts["holes"] = len(board["holes"])
    return counts


def read_kicad(path: str | Path, schematic: str | Path | None = None) -> dict[str, Any]:
    """Alias de `read_board`."""
    return read_board(path, schematic)


def _fingerprint(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _props(piece: dict[str, Any]) -> dict[str, str]:
    return piece.get("properties") or {}


def _sim_device(props: dict[str, str]) -> str:
    for key, value in props.items():
        if key.lower() in ("sim.device", "sim_device", "simdevice"):
            return str(value).strip()
    return ""


def _value_from_sim(props: dict[str, str]) -> str:
    for key, value in props.items():
        if key.lower() in ("sim.value", "sim_value"):
            return str(value).strip()
    for key, value in props.items():
        if key.lower() in ("sim.params", "sim_params"):
            text = str(value)
            for part in re.split(r"[\s;,]+", text):
                if "=" in part:
                    _, _, val = part.partition("=")
                    if parse_value(val) is not None:
                        return val
                elif parse_value(part) is not None:
                    return part
    return ""


def _match_catalog(piece: dict[str, Any]) -> dict[str, Any]:
    ref = str(piece.get("reference") or "")
    props = _props(piece)
    value = str(piece.get("value") or "")
    sim_value = _value_from_sim(props)
    if parse_value(value) is None and sim_value:
        value = sim_value
    known = catalog()
    explicit = next((str(v) for k, v in props.items() if k.lower() == "agent3d"), "")
    if explicit:
        if explicit in known:
            return {"type": explicit, "kind": known[explicit].get("kind", ""), "reason": "Agent3D", "value": value}
        return {"type": None, "kind": "unmodeled", "reason": f"Agent3D dice «{explicit}», que no está en el catálogo", "value": value}
    candidates = [value, str(piece.get("footprint") or "")]
    sym = piece.get("schematic") or {}
    candidates += [str(sym.get("lib_id") or ""), str(sym.get("value") or "")]
    for key in ("MPN", "Part Number", "Manufacturer_Part_Number", "LCSC Part", "Part", "Value", "Description"):
        for k, v in props.items():
            if k.lower() == key.lower() and v:
                candidates.append(str(v))
    for k, v in props.items():
        if k.lower().startswith("sim.") and v:
            candidates.append(str(v))
    def with_value(tid: str, reason: str) -> dict[str, Any]:
        out = {"type": tid, "kind": known[tid].get("kind", ""), "reason": reason, "value": value}
        if tid in ("resistor", "capacitor", "inductor"):
            parsed = parse_value(value)
            if parsed is not None:
                out["parsed"] = parsed
        return out

    for tid, spec in known.items():
        if _matches(candidates, _aliases(tid, spec)):
            return with_value(tid, "número de parte")
    device = _sim_device(props).upper().replace("_", "").replace(" ", "")
    simple = {"R": "resistor", "RESISTOR": "resistor", "RES": "resistor", "C": "capacitor", "CAPACITOR": "capacitor", "CAP": "capacitor",
              "L": "inductor", "INDUCTOR": "inductor", "IND": "inductor", "D": "diode", "DIODE": "diode", "LED": "led"}
    if device in simple:
        return with_value(simple[device], "Sim.Device")
    if device in ("Q", "NPN", "PNP", "NMOS", "PMOS", "MOSFET", "BJT", "TRANSISTOR"):
        return {"type": None, "kind": "unmodeled", "reason": "no se adivina un transistor", "value": value}
    prefix = re.match(r"([A-Za-z]+)", ref)
    letters = prefix.group(1).upper() if prefix else ""
    if letters in ("R", "C", "L"):
        tid = {"R": "resistor", "C": "capacitor", "L": "inductor"}[letters]
        parsed = parse_value(value)
        if parsed is not None:
            return {"type": tid, "kind": known[tid]["kind"], "reason": "prefijo y valor", "value": value, "parsed": parsed}
        return {"type": None, "kind": "unmodeled", "reason": f"«{ref}» tiene un valor que no se entiende: «{value}»", "value": value}
    if letters == "LED" or letters == "D":
        tid = "led" if letters == "LED" or "LED" in value.upper() else "diode"
        return {"type": tid, "kind": known[tid]["kind"], "reason": "prefijo", "value": value}
    if letters in ("Q", "T"):
        return {"type": None, "kind": "unmodeled", "reason": "no se adivina un transistor", "value": value}
    if letters in ("J", "P", "CN", "CON", "CONN", "H", "TP") and any(pad.get("number") for pad in piece.get("pads", [])):
        return {"type": None, "kind": "connector", "reason": "conector", "value": value}
    return {"type": None, "kind": "unmodeled", "reason": "no se reconoce por prefijo, valor ni número de parte", "value": value}


def _annotate_board(board: dict[str, Any]) -> dict[str, Any]:
    unmodeled = []
    for piece in board["pieces"]:
        match = _match_catalog(piece)
        piece["matched_type"] = match.get("type")
        piece["type"] = match.get("type")
        piece["kind"] = match.get("kind", "")
        piece["simulated"] = bool(match.get("type") and catalog()[match["type"]].get("kind") not in SILENT_KINDS)
        piece["status"] = "reconocido" if match.get("type") else "conector" if match.get("kind") == "connector" else "sin simular"
        piece["match_reason"] = match.get("reason", "")
        if match.get("parsed") is not None:
            piece["value_parsed"] = match["parsed"]
        elif parse_value(piece.get("value", "")) is not None and piece.get("value"):
            piece["value_parsed"] = parse_value(piece["value"])
        has_pins = any(pad.get("number") for pad in piece.get("pads", []))
        if not match.get("type") and match.get("kind") == "unmodeled" and has_pins:
            unmodeled.append({"reference": piece.get("reference", ""), "value": piece.get("value", ""),
                              "footprint": piece.get("footprint", ""), "reason": match.get("reason", "")})
    board["unmodeled"] = unmodeled
    return board


def _sanitize_pin(name: str, used: set[str]) -> str:
    base = re.sub(r"[^A-Za-z0-9_.~+-]+", "_", name).strip("_")
    if not base or not base[0].isalnum():
        base = "p_" + (base or "pin")
    base = base[:16]
    candidate, n = base, 2
    while candidate in used:
        candidate = f"{base[:14]}_{n}"
        n += 1
    used.add(candidate)
    return candidate


def _norm_pin(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", name.lower())


def _pin_for_pad(pad: dict[str, Any], spec: dict[str, Any], sym: dict[str, Any] | None, tid: str) -> str | None:
    pins = spec.get("pins", {})
    if not pins:
        return None
    number = str(pad.get("number") or "")
    if number in pins:
        return number
    norm = _norm_pin(number)
    for pin in pins:
        if _norm_pin(pin) == norm:
            return pin
    if sym and sym.get("pins"):
        pname = sym["pins"].get(number, "")
        if pname:
            for pin in pins:
                if _norm_pin(pin) == _norm_pin(pname):
                    return pin
    fn = str(pad.get("pinfunction") or "")
    if fn:
        for pin in pins:
            if _norm_pin(pin) == _norm_pin(fn):
                return pin
    up = number.upper()
    if tid in ("diode", "led"):
        if up in ("A", "ANODE", "ÁNODO"):
            return "1" if "1" in pins else None
        if up in ("K", "C", "CATHODE", "CÁTODO"):
            return "2" if "2" in pins else None
    return None


def _pad_names(piece: dict[str, Any]) -> list[str]:
    seen: list[str] = []
    for pad in piece.get("pads", []):
        name = str(pad.get("number") or "")
        if name and name not in seen:
            seen.append(name)
    return seen


def _dynamic_type(kind: str, pins: list[str], footprint: str, reference: str) -> tuple[str, dict[str, Any]]:
    used: set[str] = set()
    pin_names = [_sanitize_pin(p, used) for p in pins]
    signature = kind + "\0" + "\0".join(sorted(pin_names))
    tid = f"{kind}_{hashlib.sha1(signature.encode()).hexdigest()[:8]}"
    about = ("Sin simular: se ha importado de KiCad y sus conexiones se conservan; todavía no hay ficha que lo simule."
             if kind != "connector" else "Conector importado de KiCad: sus pines se pueden cablear por comandos.")
    name = "Sin simular" if kind != "connector" else "Conector"
    spec = {
        "name": name, "kind": kind, "about": about, "size": [10.0, 10.0, 5.0], "mass_g": 1.0, "rest": 0.0,
        "exit": [-1.0, 0.0, 0.0], "props": {}, "joined": [], "part_numbers": [],
        "pins": {p: {"role": "none", "at": [0.0, 0.0, 0.0]} for p in pin_names},
        "figures": [{"what": "Huella", "value": footprint or "Sin huella", "assumed": True}],
    }
    return tid, spec


def _quat(rotation_deg: float, side: str) -> tuple[float, float, float, float]:
    a = math.radians(rotation_deg)
    qz = (0.0, 0.0, math.sin(a / 2), math.cos(a / 2))
    if side != "bottom":
        return qz
    x, y, z, w = qz
    # Girar 180° alrededor de X: la cara mira hacia abajo y conserva el giro en el plano.
    return (w, z, -y, x)


def safe_review(data: Electronics, doc: Document) -> list[dict[str, Any]]:
    """Avisos de montaje sin tropezar con conectores ni piezas sin simular: sus cables se juntan para revisar lo demás."""
    known = data.known
    silent = set()
    for cid, comp in data.components.items():
        kind = known.get(comp.type, {}).get("kind", "")
        if kind in SILENT_KINDS or kind not in ("board", "battery", "motor", "sensor", "driver", "lcd", "servo"):
            silent.add(cid)
    if not silent:
        return _net_review(data, doc)
    parent: dict[str, str] = {}

    def find(item: str) -> str:
        parent.setdefault(item, item)
        while parent[item] != item:
            parent[item] = parent[parent[item]]
            item = parent[item]
        return item

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    endpoints: set[str] = set()
    for wire in data.wires.values():
        union(wire.a, wire.b)
        endpoints.add(wire.a)
        endpoints.add(wire.b)
    groups: dict[str, set[str]] = {}
    for end in endpoints:
        if end.partition(".")[0] in silent:
            continue
        groups.setdefault(find(end), set()).add(end)
    wires: dict[str, Wire] = {}
    for i, group in enumerate(groups.values()):
        ends = sorted(group)
        for j in range(1, len(ends)):
            wires[f"r_{i}_{j}"] = Wire(a=ends[0], b=ends[j])
    components = {cid: c for cid, c in data.components.items() if cid not in silent}
    programs = {cid: p for cid, p in data.programs.items() if cid in components}
    filtered = data.model_copy(update={"components": components, "wires": wires, "programs": programs})
    out = _net_review(filtered, doc)
    for cid in sorted(silent):
        spec = known.get(data.components[cid].type, {})
        if spec.get("kind") == "unmodeled":
            name = data.components[cid].name or cid
            out.append({"code": "unmodeled", "level": "warning", "at": [cid],
                        "text": f"«{name}» está sin simular: no se reconoce como ningún componente con ficha.",
                        "fix": "Añade la propiedad Agent3D a su símbolo en KiCad o crea su ficha."})
    return sorted(out, key=lambda w: LEVELS.index(w["level"]))


def _shape_from_board(board: dict[str, Any]) -> Any:
    from build123d import Cylinder, Polyline, Pos, extrude, make_face

    outer = board["outline"]["outer"]
    thickness = float(board["thickness"])
    if len(outer) < 3 or thickness <= 0:
        raise _fail("kicad_outline", f"La placa «{board['file']}» no tiene un contorno cerrado en Edge.Cuts.",
                    "Dibuja el perímetro de la placa en la capa Edge.Cuts y vuelve a guardar.")
    try:
        body = extrude(make_face(Polyline(*outer, close=True)), thickness)
        for hole in board["outline"].get("holes", []):
            if len(hole) >= 3:
                body -= extrude(make_face(Polyline(*hole, close=True)), thickness)
        for hole in board["holes"]:
            if hole.get("diameter", 0) > 0 and "points" not in hole:
                body -= Pos(hole["x"], hole["y"], thickness / 2) * Cylinder(hole["diameter"] / 2, thickness * 2)
        if body.volume <= 0:
            raise ValueError("volumen nulo")
        return body
    except Exception as exc:
        raise _fail("kicad_outline", f"El contorno de «{board['file']}» no forma una placa válida.", "Revisa que Edge.Cuts sea un contorno cerrado sin cruces.", details=str(exc)) from exc


def _resolve_file(ctx: Context, raw: str, suffix: str) -> Path:
    path = Path(raw)
    if not path.is_absolute():
        try:
            path = ctx.app.resolve(raw, suffixes=(suffix,), base="")
        except A3DError:
            path = (ctx.app.home / raw).resolve()
    if path.suffix.lower() != suffix:
        raise _fail("kicad_invalid", f"«{path.name}» no termina en {suffix}.", f"Elige un archivo {suffix}.")
    if not path.is_file():
        raise _fail("kicad_not_found", f"No existe «{path.name}».", "Revisa la ruta del archivo.")
    return path


class ImportBoardParams(Params):
    path: str = Field(description="Archivo .kicad_pcb de KiCad")
    schematic: str | None = Field(None, description="Esquema .kicad_sch si no tiene el mismo nombre al lado")


def _safe_id(text: str, fallback: str) -> str:
    value = re.sub(r"[^A-Za-z0-9_-]+", "_", text or "").strip("_")
    if not value or not value[0].isalpha():
        value = fallback + "_" + (value or "x")
    return value[:40]


def _component_pin_map(piece: dict[str, Any], tid: str, spec: dict[str, Any]) -> tuple[dict[str, str], list[str]]:
    sym = piece.get("schematic")
    real: dict[str, str] = {}
    missing: list[str] = []
    for pad in piece.get("pads", []):
        number = str(pad.get("number") or "")
        if not number:
            continue
        pin = _pin_for_pad(pad, spec, sym, tid)
        if pin is None:
            missing.append(number)
        else:
            real.setdefault(number, pin)
    missing = sorted(set(missing))
    if missing and all(str(n).isdigit() for n in missing):
        used_pins = set(real.values())
        free = [p for p in spec.get("pins", {}) if p not in used_pins]
        if len(free) == len(missing):
            for number, pin in zip(sorted(missing, key=int), free, strict=True):
                real[number] = pin
            missing = []
    return real, missing


def match_piece(piece: dict[str, Any]) -> dict[str, Any]:
    """Empareja una pieza leída con un tipo del catálogo; nunca adivina un transistor."""
    return _match_catalog(piece)


def parse_board(path: str | Path, schematic: str | Path | None = None) -> dict[str, Any]:
    return read_board(path, schematic)


def parse_schematic(path: str | Path) -> dict[str, Any]:
    return read_schematic(path)


def _board_shape_hash(board: dict[str, Any]) -> str:
    payload = {
        "thickness": round(float(board["thickness"]), 4),
        "outer": [[round(x, 4), round(y, 4)] for x, y in board["outline"]["outer"]],
        "holes": [[[round(x, 4), round(y, 4)] for x, y in loop] for loop in board["outline"].get("holes", [])],
        "mounting": sorted((round(h["x"], 4), round(h["y"], 4), round(h.get("diameter", 0), 4))
                           for h in board["holes"] if "points" not in h),
    }
    return hashlib.sha1(json.dumps(payload, separators=(",", ":")).encode()).hexdigest()


def _wire_id(net: str, a: str, b: str) -> str:
    return "pcb_w_" + hashlib.sha1(f"{net}|{a}|{b}".encode()).hexdigest()[:12]


def _pad_copper_layers(pad: dict[str, Any], piece: dict[str, Any], copper_layers: list[str]) -> list[str]:
    raw = [str(x) for x in pad.get("layers", [])]
    if any(x.startswith("*.Cu") for x in raw):
        return list(copper_layers)
    found = [x for x in raw if x != "*.Cu" and x.endswith(".Cu")]
    if not found and pad.get("type") == "smd":
        found = ["F.Cu" if piece.get("side") == "top" else "B.Cu"]
    if not found and pad.get("type") == "thru_hole":
        found = list(copper_layers)
    ordered = [x for x in copper_layers if x in found]
    return ordered or found


def _copper_snapshot(board: dict[str, Any], piece_for_key: dict[str, dict[str, Any]], cid_for_key: dict[str, str],
                     pinmap_for_key: dict[str, dict[str, str]]) -> dict[str, Any]:
    """Geometría de cobre compacta para `electronics.board_check`, en los ejes de Agent3D y sin rutas del equipo."""
    layers = list(board.get("copper_layers") or ["F.Cu", "B.Cu"])
    pads = []
    for key, piece in piece_for_key.items():
        cid = cid_for_key.get(key, "")
        pinmap = pinmap_for_key.get(key, {})
        reference = str(piece.get("reference") or "")
        for pad in piece.get("pads", []):
            if pad.get("type") == "np_thru_hole" or not str(pad.get("number") or ""):
                continue
            number = str(pad.get("number"))
            pad_layers = _pad_copper_layers(pad, piece, layers)
            if not pad_layers:
                continue
            pin = pinmap.get(number)
            x, y = pad.get("x", pad.get("at", [0, 0])[0]), pad.get("y", pad.get("at", [0, 0])[1])
            pads.append({
                "id": f"{cid}.{pin}" if cid and pin else f"{reference or cid}.{number}", "cid": cid, "pin": pin,
                "reference": reference, "number": number, "net": str(pad.get("net") or ""),
                "x": round(float(x), 6), "y": round(float(y), 6),
                "size": [round(float(v), 6) for v in pad.get("size", [0.0, 0.0])],
                "shape": str(pad.get("shape") or "rect"), "angle": round(float(pad.get("angle") or 0.0), 4),
                "layers": pad_layers, "drill": None if pad.get("drill") is None else round(float(pad["drill"]), 6),
                "type": str(pad.get("type") or "smd"),
            })
    tracks = []
    for seg in board.get("segments", []):
        tracks.append({
            "kind": "segment", "net": str(seg.get("net") or ""), "layer": str(seg.get("layer") or ""),
            "width": round(float(seg.get("width") or 0.0), 6),
            "start": [round(float(seg["start"][0]), 6), round(float(seg["start"][1]), 6)],
            "end": [round(float(seg["end"][0]), 6), round(float(seg["end"][1]), 6)],
            "length": round(float(seg.get("length") or 0.0), 6),
        })
    for arc in board.get("arcs", []):
        tracks.append({
            "kind": "arc", "net": str(arc.get("net") or ""), "layer": str(arc.get("layer") or ""),
            "width": round(float(arc.get("width") or 0.0), 6),
            "start": [round(float(arc["start"][0]), 6), round(float(arc["start"][1]), 6)],
            "mid": [round(float(arc["mid"][0]), 6), round(float(arc["mid"][1]), 6)],
            "end": [round(float(arc["end"][0]), 6), round(float(arc["end"][1]), 6)],
            "points": [[round(float(x), 6), round(float(y), 6)] for x, y in arc.get("points", [arc["start"], arc["end"]])],
            "length": round(float(arc.get("length") or 0.0), 6),
        })
    vias = [{
        "net": str(v.get("net") or ""), "x": round(float(v["at"][0]), 6), "y": round(float(v["at"][1]), 6),
        "size": round(float(v.get("size") or 0.0), 6), "drill": round(float(v.get("drill") or 0.0), 6),
        "layers": [str(x) for x in v.get("layers", [])],
    } for v in board.get("vias", [])]
    zones = []
    for z in board.get("zones", []):
        if z.get("keepout"):
            continue
        zl = [str(x) for x in z.get("layers", [])] or ([str(z.get("layer"))] if z.get("layer") else [])
        zones.append({
            "net": str(z.get("net") or ""), "layers": zl, "name": str(z.get("name") or ""), "priority": int(z.get("priority") or 0),
            "area": round(float(z.get("area") or 0.0), 4), "filled": bool(z.get("filled_polygons")),
            "polygons": [[[round(float(x), 6), round(float(y), 6)] for x, y in p] for p in z.get("polygons", [])],
            "filled_polygons": [[[round(float(x), 6), round(float(y), 6)] for x, y in p] for p in z.get("filled_polygons", [])],
        })
    return {"layers": layers, "thickness_mm": round(float(board.get("thickness") or 1.6), 4), "pads": pads, "tracks": tracks,
            "vias": vias, "zones": zones}


def _import_board(ctx: Context, p: ImportBoardParams) -> dict[str, Any]:
    path = _resolve_file(ctx, p.path, ".kicad_pcb")
    scheme_path = _resolve_file(ctx, p.schematic, ".kicad_sch") if p.schematic else None
    board = read_board(path, scheme_path)
    if not board["outline"]["outer"] or not board["outline"]["closed"]:
        raise _fail("kicad_outline", f"«{path.name}» no tiene un contorno cerrado en Edge.Cuts.",
                    "Dibuja el perímetro de la placa en Edge.Cuts y vuelve a guardarla.")
    data = load(ctx.doc)
    old_board = json.loads(json.dumps(data.board)) if data.board else {}
    old_components = old_board.get("components", {}) if old_board else {}
    old_ids = {v["id"] for v in old_components.values() if isinstance(v, dict) and v.get("id")}
    old_wire_ids = set(old_board.get("wire_ids", [])) if old_board else set()
    old_wires = {wid: data.wires[wid].model_dump(by_alias=True) for wid in old_wire_ids if wid in data.wires}
    source_hash = _fingerprint(path)
    scheme_hash = _fingerprint(scheme_path) if scheme_path else None
    if scheme_hash is None:
        sibling = path.with_suffix(".kicad_sch")
        if sibling.is_file():
            scheme_hash = _fingerprint(sibling)
    new_board: dict[str, Any] = {
        "file": path.name, "sha256": source_hash, "hash": source_hash, "version": board["version"],
        "thickness": board["thickness"], "shape_hash": _board_shape_hash(board),
        "counts": _board_counts(board), "unmodeled": board.get("unmodeled", []),
        "components": {}, "wire_ids": [], "type_ids": [], "nets": sorted(board["nets"]),
        "schematic": None, "holes": len(board["holes"]),
    }
    if scheme_hash is not None:
        scheme_file = scheme_path.name if scheme_path else path.with_suffix(".kicad_sch").name
        sch = board.get("schematic") or {}
        new_board["schematic"] = {"file": scheme_file, "sha256": scheme_hash,
                                  "values": sch.get("values", {}), "sim": sch.get("sim", {})}
    # Identificadores estables: la huella de KiCad manda; si no hay, la referencia.
    old_by_key = old_components if isinstance(old_components, dict) else {}
    old_by_uuid = {v.get("uuid"): v for v in old_by_key.values() if isinstance(v, dict) and v.get("uuid")}
    old_by_ref = {v.get("reference"): v for v in old_by_key.values() if isinstance(v, dict) and v.get("reference")}
    used_ids = set(data.components)
    piece_for_key: dict[str, dict[str, Any]] = {}
    cid_for_key: dict[str, str] = {}
    match_for_key: dict[str, dict[str, Any]] = {}
    pinmap_for_key: dict[str, dict[str, str]] = {}
    type_ids: list[str] = []
    new_types: dict[str, dict[str, Any]] = {}
    for index, piece in enumerate(board["pieces"]):
        ref = piece.get("reference") or ""
        footprint_name = piece.get("footprint") or ""
        key = str(piece.get("uuid") or "") or (f"{ref}|{footprint_name}" if ref else f"pieza|{index}")
        piece_for_key[key] = piece
        old_entry = old_by_key.get(key) if isinstance(old_by_key.get(key), dict) else None
        if old_entry is None and piece.get("uuid") and piece["uuid"] in old_by_uuid:
            old_entry = old_by_uuid[piece["uuid"]]
        if old_entry is None and ref in old_by_ref:
            old_entry = old_by_ref[ref]
        if old_entry and old_entry.get("id"):
            cid = old_entry["id"]
        else:
            base = _safe_id(str(ref or f"pieza{index + 1}"), "pieza")
            cid = base
            n = 2
            while cid in used_ids:
                cid = f"{base[:37]}_{n}"
                n += 1
        used_ids.add(cid)
        cid_for_key[key] = cid
    # Emparejar cada pieza y preparar su tipo y sus pines.
    for key, piece in piece_for_key.items():
        match = _match_catalog(piece)
        has_pins = bool(_pad_names(piece))
        tid = match.get("type")
        spec = catalog().get(tid) if tid else None
        if tid and spec:
            mapping, missing = _component_pin_map(piece, tid, spec)
            if missing and has_pins:
                # Si los pines de la huella no encajan con la ficha, no se adivinan: entra sin simular.
                match = {"type": None, "kind": "unmodeled", "reason": f"los pines {', '.join(missing[:4])} no coinciden con la ficha {tid}", "value": match.get("value", "")}
                tid, spec, mapping = None, None, {}
        else:
            mapping, missing = {}, []
        if tid:
            match_for_key[key] = match
            pinmap_for_key[key] = mapping
            continue
        if not has_pins:
            match_for_key[key] = match
            pinmap_for_key[key] = {}
            continue
        kind = "connector" if match.get("kind") == "connector" else "unmodeled"
        raw_pins = _pad_names(piece)
        dyn_id, dyn_spec = _dynamic_type(kind, raw_pins, str(piece.get("footprint") or ""), str(piece.get("reference") or ""))
        new_types[dyn_id] = dyn_spec
        if dyn_id not in type_ids:
            type_ids.append(dyn_id)
        match_for_key[key] = {**match, "type": dyn_id, "dynamic": True, "kind": kind}
        # El registro de pines traduce el número de pad al nombre saneado del pin.
        used: set[str] = set()
        mapping = {p: _sanitize_pin(p, used) for p in raw_pins}
        pinmap_for_key[key] = mapping
        if match.get("kind") == "unmodeled" or match.get("type") is None:
            if kind == "unmodeled":
                match["reason"] = match.get("reason") or "sin ficha"
    # El tipo de las piezas sin pines no está en el circuito, pero sí en el recuento de piezas.
    # Placa en el proyecto.
    old_piece_id = old_board.get("piece") if old_board else None
    if old_piece_id and old_piece_id in ctx.doc.parts:
        piece_id = old_piece_id
    else:
        base = _safe_id("pcb_" + path.stem, "pcb")
        piece_id = base
        n = 2
        while piece_id in ctx.doc.parts:
            piece_id = f"{base[:37]}_{n}"
            n += 1
    shape = _shape_from_board(board)
    geometry = ctx.geometry.add(shape, path.stem)
    ctx.doc.geometries[geometry.id] = geometry
    old_geometry_id = old_board.get("geometry") if old_board else None
    if piece_id in ctx.doc.parts:
        part = ctx.doc.parts[piece_id]
        part.geometry = geometry.id
        part.name = part.name or path.stem
    else:
        pose = Pose()
        part = Part(id=piece_id, name=path.stem, geometry=geometry.id, pose=pose, home=pose)
        ctx.doc.parts[piece_id] = part
    if old_geometry_id and old_geometry_id != geometry.id and old_geometry_id in ctx.doc.geometries:
        if not any(p.geometry == old_geometry_id for p in ctx.doc.parts.values()):
            ctx.doc.geometries.pop(old_geometry_id, None)
    # Guardar componentes y pines.
    removed_ids = sorted(old_ids - {cid_for_key[k] for k in piece_for_key})
    for cid in removed_ids:
        data.components.pop(cid, None)
        data.programs.pop(cid, None)
    new_components_meta: dict[str, dict[str, Any]] = {}
    for key, piece in piece_for_key.items():
        cid = cid_for_key[key]
        match = match_for_key[key]
        tid = match.get("type")
        if tid is None or tid not in {**data.types, **catalog(), **new_types}:
            continue
        if tid in new_types:
            data.types[tid] = new_types[tid]
        spec = {**data.types, **catalog()}[tid]
        if not _pad_names(piece):
            # Una pieza sin pads eléctricos (un agujero de montaje) no es un componente del circuito.
            data.components.pop(cid, None)
            new_components_meta[key] = {"id": cid, "reference": piece.get("reference", ""), "value": piece.get("value", ""),
                                        "footprint": piece.get("footprint", ""), "type": "", "simulated": False,
                                        "side": piece.get("side", ""), "x": piece.get("at", [0, 0])[0], "y": piece.get("at", [0, 0])[1],
                                        "rotation": piece.get("rotation", 0.0), "uuid": piece.get("uuid", ""), "pins": {}}
            continue
        props = {}
        if match.get("parsed") is not None:
            prop_key = {"resistor": "resistance", "capacitor": "capacitance", "inductor": "inductance"}.get(str(tid))
            if prop_key is None:
                prop_key = next((k for k in spec.get("props", {}) if k in ("resistance", "capacitance", "inductance")), None)
            if prop_key and prop_key in spec.get("props", {}):
                props[prop_key] = float(match["parsed"])
        old_comp = data.components.get(cid)
        old_name = old_comp.name if old_comp else ""
        old_ref = old_components.get(key, {}).get("reference", "") if key in old_components else ""
        drives = old_comp.drives if old_comp and spec.get("kind") in ("servo", "motor") else None
        if old_comp:
            props = {**{k: v for k, v in old_comp.props.items() if k in spec.get("props", {})}, **props}
        pose = Pose(position=(piece["position"][0], piece["position"][1], piece["position"][2]), quat=_quat(piece["rotation"], piece["side"]))
        name = old_name if old_name and old_name != old_ref else (piece.get("reference") or cid)
        try:
            data.components[cid] = Component(type=tid, name=name, part=piece_id, pose=pose, props=props, drives=drives)
        except Exception as exc:
            raise _fail("kicad_invalid", f"La pieza «{piece.get('reference', key)}» no se puede montar: {exc}", "Revisa la huella y su valor.") from exc
        new_components_meta[key] = {
            "id": cid, "reference": piece.get("reference", ""), "value": piece.get("value", ""),
            "footprint": piece.get("footprint", ""), "type": tid, "simulated": bool(match.get("simulated", spec.get("kind") not in SILENT_KINDS)),
            "side": piece.get("side", ""), "x": piece.get("at", [0, 0])[0], "y": piece.get("at", [0, 0])[1],
            "rotation": piece.get("rotation", 0.0), "uuid": piece.get("uuid", ""), "pins": pinmap_for_key.get(key, {}),
        }
    # Cables de KiCad: una estrella por red con más de un pin. Los de fuera de la placa se quedan.
    new_pin_ends: dict[str, list[str]] = {}
    for key, piece in piece_for_key.items():
        cid = cid_for_key[key]
        if cid not in data.components:
            continue
        pinmap = pinmap_for_key.get(key, {})
        for pad in piece.get("pads", []):
            number = str(pad.get("number") or "")
            net = str(pad.get("net") or "")
            if not number or not net:
                continue
            pin = pinmap.get(number)
            if pin:
                new_pin_ends.setdefault(net, []).append(f"{cid}.{pin}")
    endpoint_net = {end: net for net, ends in new_pin_ends.items() for end in ends}
    valid_components = set(data.components)
    user_wires = {}
    for wid, wire in data.wires.items():
        if wid in old_wire_ids:
            continue
        if wire.a.partition(".")[0] in valid_components and wire.b.partition(".")[0] in valid_components:
            user_wires[wid] = wire
    new_wires: dict[str, Wire] = {}
    kept: list[Wire] = []
    for wid in sorted(old_wire_ids):
        wire = data.wires.get(wid)
        if wire is not None and endpoint_net.get(wire.a) is not None and endpoint_net.get(wire.a) == endpoint_net.get(wire.b):
            new_wires[wid] = wire
            kept.append(wire)
    def root_of(tree: dict[str, str], item: str) -> str:
        while tree[item] != item:
            tree[item] = tree[tree[item]]
            item = tree[item]
        return item

    for net, ends in sorted(new_pin_ends.items()):
        unique = sorted(dict.fromkeys(ends))
        if len(unique) < 2 or net.startswith("unconnected-"):
            continue
        parent = {end: end for end in unique}
        for wire in kept:
            if endpoint_net.get(wire.a) == net and wire.a in parent and wire.b in parent:
                ra, rb = root_of(parent, wire.a), root_of(parent, wire.b)
                if ra != rb:
                    parent[max(ra, rb)] = min(ra, rb)
        groups: dict[str, list[str]] = {}
        for end in unique:
            groups.setdefault(root_of(parent, end), []).append(end)
        if len(groups) > 1:
            reps = [sorted(group)[0] for _, group in sorted(groups.items())]
            hub = reps[0]
            for rep in reps[1:]:
                wid = _wire_id(net, hub, rep)
                if wid in new_wires or wid in user_wires:
                    wid += "_2"
                new_wires[wid] = Wire(a=hub, b=rep, kind="kicad")
    data.wires = {**user_wires, **new_wires}
    # Quitar tipos propios que ya no usa nadie.
    new_type_set = set(type_ids)
    for tid in old_board.get("type_ids", []) if old_board else []:
        if tid not in new_type_set and tid in data.types and not any(c.type == tid for c in data.components.values()):
            data.types.pop(tid, None)
    # Programas de piezas que ya no existen o que ya no son placas.
    for cid in list(data.programs):
        if cid not in data.components or {**data.types, **catalog()}[data.components[cid].type].get("kind") != "board":
            data.programs.pop(cid, None)
    data.board = new_board | {"piece": piece_id, "geometry": geometry.id, "components": new_components_meta,
                              "wire_ids": sorted(new_wires), "type_ids": sorted(new_type_set),
                              "copper": _copper_snapshot(board, piece_for_key, cid_for_key, pinmap_for_key)}
    data.source = "pcb"
    check(data, ctx.doc, set())
    store(ctx.doc, data)
    # Cambios para contarlos.
    old_shape = old_board.get("shape_hash") if old_board else None
    new_shape = new_board["shape_hash"]
    old_comps = old_components if isinstance(old_components, dict) else {}
    added = sorted(new_components_meta[k].get("reference") or k for k in new_components_meta if k not in old_comps)
    removed = sorted(old_comps[k].get("reference") or k for k in old_comps if k not in new_components_meta)
    changed = []
    fields = ("reference", "value", "footprint", "type", "side", "x", "y", "rotation")
    for key in sorted(set(old_comps) & set(new_components_meta)):
        before, after = old_comps[key], new_components_meta[key]
        diffs = [f for f in fields if before.get(f) != after.get(f)]
        if diffs:
            changed.append({"reference": after.get("reference") or key, "fields": diffs})
    old_net_set, new_net_set = set(old_board.get("nets", [])), set(board["nets"])
    old_count = old_board.get("counts", {})
    new_count = _board_counts(board)
    board_changed = bool(old_board) and (old_shape != new_shape or old_board.get("thickness") != board["thickness"])
    first = not bool(old_board)
    changed_flag = first or old_board.get("sha256") != source_hash or bool(added or removed or changed) or board_changed or old_wires != {
        wid: wire.model_dump(by_alias=True) for wid, wire in new_wires.items()}
    changes = {
        "pieces": {"added": added, "removed": removed, "changed": changed},
        "wires": {"added": len(set(new_wires) - old_wire_ids), "removed": len(old_wire_ids - set(new_wires)),
                  "changed": sum(1 for wid in set(new_wires) & old_wire_ids if old_wires.get(wid) != new_wires[wid].model_dump(by_alias=True))},
        "nets": {"added": sorted(new_net_set - old_net_set), "removed": sorted(old_net_set - new_net_set)},
        "board": {"shape": first or old_shape != new_shape, "thickness": [old_board.get("thickness"), board["thickness"]] if old_board and old_board.get("thickness") != board["thickness"] else None,
                  "holes": [old_board.get("holes"), len(board["holes"])] if old_board and old_board.get("holes") != len(board["holes"]) else None},
        "counts": {"before": old_count, "after": new_count},
    }
    unmodeled = []
    for key, piece in piece_for_key.items():
        match = match_for_key[key]
        if match.get("dynamic") and match.get("kind") == "unmodeled" and _pad_names(piece):
            unmodeled.append({"reference": piece.get("reference", ""), "value": piece.get("value", ""),
                              "footprint": piece.get("footprint", ""), "reason": match.get("reason", "sin ficha que lo simule")})
    if not unmodeled:
        unmodeled = board.get("unmodeled", [])
    return {
        "file": path.name, "sha256": source_hash, "hash": source_hash, "changed": changed_flag, "first": first,
        "piece": piece_id, "geometry": geometry.id, "counts": new_count, "pieces": [
            {"reference": p.get("reference", ""), "value": p.get("value", ""), "footprint": p.get("footprint", ""),
             "side": p.get("side", ""), "type": None if match_for_key[k].get("dynamic") else match_for_key[k].get("type"),
             "defined_type": match_for_key[k].get("type") if match_for_key[k].get("dynamic") else None,
             "simulated": new_components_meta.get(k, {}).get("simulated", False),
             "status": "sin simular" if match_for_key[k].get("kind") == "unmodeled" else "conector" if match_for_key[k].get("kind") == "connector" else "reconocido"}
            for k, p in piece_for_key.items()],
        "unmodeled": unmodeled, "changes": changes, "warnings": safe_review(data, ctx.doc),
    }


@command("electronics.import_board", "Importar placa de KiCad", kind="edit",
         targets=lambda p: [p.path], examples=[{"path": "placa.kicad_pcb"}])
def import_board(ctx: Context, p: ImportBoardParams) -> dict[str, Any]:
    """Lee una placa .kicad_pcb y, si está al lado, su .kicad_sch. Mete su contorno, grosor y agujeros como pieza, y sus piezas,
    pines, redes y pistas en el circuito; los conectores quedan para cablear. Repetirlo con la placa cambiada actualiza sin perder
    programas ni añadidos. Lo que no se reconoce entra conectado y en `unmodeled`, sin simular."""
    return _import_board(ctx, p)

