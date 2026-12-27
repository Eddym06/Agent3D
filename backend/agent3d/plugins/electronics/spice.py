"""ngspice como juez: curvas de nudos y corrientes de un circuito en texto, con unidades y tiempos.

La biblioteca compartida se carga con ctypes. Puede guardar estado y cerrar el proceso si falla, así que la aplicación
la ejecuta en un proceso aparte (`python -m agent3d.plugins.electronics.spice`) y este módulo solo llama por dentro en
las pruebas. No se importa nada de ngspice ni se incluye: se usa el que traiga KiCad o el que diga `AGENT3D_NGSPICE`.
"""

from __future__ import annotations

import ctypes
import json
import math
import os
import platform
import re
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

from ...core.errors import A3DError

MAX_POINTS = 1000  # Puntos que se devuelven por curva
MAX_RAW_POINTS = 2_000_000  # Puntos que se dejan calcular antes de reducir: más no caben en memoria con holgura
MAX_PROBES = 24
MAX_NETLIST = 200_000
MAX_OUTPUT = 12_000_000  # bytes que se aceptan de vuelta del proceso aparte
PROCESS_MARGIN = 10.0  # s para arrancar Python y cargar la biblioteca
NOTE = ("Es una simulación de ngspice sobre el circuito escrito, no una certificación del montaje real: depende de los modelos y "
        "del paso pedidos. Las curvas con más de 1000 puntos se reducen conservando sus picos; `max_error` dice cuánto se apartan "
        "del cálculo completo.")

# Solo pasa lo que está en estas listas, y a ngspice le llega el circuito escrito de nuevo, sin comentarios ni continuaciones.
_CARDS = {".op", ".tran", ".dc", ".ac", ".model", ".subckt", ".ends", ".param", ".func", ".global", ".ic", ".nodeset", ".temp",
          ".options", ".option", ".opt", ".save", ".if", ".elseif", ".else", ".endif", ".end"}
_IGNORED = {".print", ".plot", ".probe", ".title"}  # Lo que se dibuja se pide con `probes`
_ELEMENTS = set("bcdefghijklmqrstuvwxz")
_MODELS = {"r", "res", "c", "cap", "l", "ind", "sw", "csw", "d", "npn", "pnp", "nmos", "pmos", "njf", "pjf", "nmf", "pmf", "vdmos",
           "vdmosn", "vdmosp", "ltra", "urc"}
_OPTIONS = {"reltol", "abstol", "vntol", "chgtol", "trtol", "pivtol", "pivrel", "gmin", "gminsteps", "srcsteps", "method", "maxord",
            "temp", "tnom", "itl1", "itl2", "itl3", "itl4", "itl5", "itl6", "rshunt", "cshunt", "rseries", "savecurrents", "noopiter",
            "minbreak", "defl", "defw", "defad", "defas", "scale", "klu", "sparse", "keepopinfo", "opts", "seed", "ramptime",
            "bypass", "trytocompact", "autostop", "interp", "noacct", "acct", "numdgt", "nopage", "node", "list", "nomod", "warn"}
_COMMANDS = {"shell", "sh", "system", "sy", "exec", "source", "cd", "quit", "exit"}
_ODD = re.compile(r"[^\w\s.,+\-*/()={}\[\]<>&|!?:^%~@#']")
_FATAL = ("error", "not a valid", "ignored!", "cannot recover", "not parsed", "failed", "no convergence", "did not converge",
          "timestep too small", "unable to find", "could not find", "unknown subckt", "no job")
_BENIGN = ("can't find the initialization file spinit",)
_SPICE_SUFFIX = {"t": 1e12, "g": 1e9, "meg": 1e6, "k": 1e3, "m": 1e-3, "u": 1e-6, "n": 1e-9, "p": 1e-12, "f": 1e-15, "mil": 25.4e-6}
_ANALYSIS = re.compile(r"^\.(op|tran|dc|ac)\b", re.I)


# --- Dónde está la biblioteca -------------------------------------------------------------------

def _version_key(path: Path) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", path.name)) or (0,)


def _known_places() -> list[Path]:
    """Dónde deja KiCad su ngspice y dónde suele estar la biblioteca del sistema, por orden de preferencia."""
    out: list[Path] = []
    system = platform.system()
    if system == "Windows":
        bases: list[Path] = []
        if local := os.environ.get("LOCALAPPDATA"):
            bases.append(Path(local) / "Programs" / "KiCad")
        for var in ("ProgramFiles", "ProgramFiles(x86)"):
            if base := os.environ.get(var):
                bases.append(Path(base) / "KiCad")
        for base in bases:
            if base.is_dir():
                out.append(base / "bin" / "ngspice.dll")
                for child in sorted((p for p in base.iterdir() if p.is_dir()), key=_version_key, reverse=True):
                    out.append(child / "bin" / "ngspice.dll")
    elif system == "Darwin":
        app = Path("/Applications/KiCad/KiCad.app/Contents")
        for sub in ("Frameworks/libngspice.dylib", "Frameworks/libngspice.0.dylib", "lib/libngspice.dylib", "lib/libngspice.0.dylib",
                    "libs/libngspice.dylib", "libs/libngspice.0.dylib"):
            out.append(app / sub)
        for base in (Path("/usr/local/lib"), Path("/opt/homebrew/lib")):
            out += [base / "libngspice.dylib", base / "libngspice.0.dylib"]
    else:
        dirs = (Path("/usr/lib/x86_64-linux-gnu"), Path("/usr/lib"), Path("/usr/lib64"), Path("/usr/local/lib"), Path("/usr/lib/aarch64-linux-gnu"))
        for base in dirs:
            out += [base / "libngspice.so", base / "libngspice.so.0", base / "libngspice.so.1"]
        for base in (Path("/usr/lib/kicad"), Path("/usr/lib/x86_64-linux-gnu/kicad")):
            if base.is_dir():
                for child in sorted((p for p in base.iterdir() if p.is_dir()), key=_version_key, reverse=True):
                    out.append(child / "libngspice.so")
    return out


def find() -> Path:
    """La biblioteca de ngspice: primero `AGENT3D_NGSPICE`, después la que deja KiCad. Sin ella, un error claro."""
    raw = os.environ.get("AGENT3D_NGSPICE", "").strip().strip('"')
    if raw:
        given = Path(raw).expanduser()
        if given.is_file():
            return given
        if given.is_dir():
            for name in ("ngspice.dll", "libngspice.so", "libngspice.so.0", "libngspice.dylib"):
                if (candidate := given / name).is_file():
                    return candidate
    for candidate in _known_places():
        if candidate.is_file():
            return candidate
    if raw:
        raise A3DError("ngspice_missing", f"`AGENT3D_NGSPICE` apunta a «{raw}», que no es la biblioteca de ngspice, y KiCad tampoco la tiene.", status=409,
                       hint="Pon en AGENT3D_NGSPICE la ruta de ngspice.dll o libngspice.so, o instala KiCad.")
    raise A3DError("ngspice_missing", "No se encontró la biblioteca compartida de ngspice.", status=409,
                   hint="Instala KiCad (trae ngspice) o define AGENT3D_NGSPICE con la ruta de ngspice.dll o libngspice.so.")


# --- La biblioteca compartida -------------------------------------------------------------------

class _Library:
    """Una carga de ngspice con sus llamadas y lo que escribe. Se tira y se vuelve a cargar si un error la estropea."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.messages: list[tuple[str, str]] = []
        self._lock = threading.Lock()
        self._lib: Any = None
        self._callbacks: list[Any] | None = None
        self._open()
        self.version = self._read_version()

    def _open(self) -> None:
        try:
            lib = ctypes.CDLL(str(self.path))
        except OSError as exc:
            raise A3DError("ngspice_missing", f"No se pudo cargar la biblioteca de ngspice «{self.path}»: {exc}", status=409,
                           hint="Comprueba que es la biblioteca compartida de ngspice de tu sistema (Windows, Linux o macOS).") from exc
        char = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p)
        status = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p)
        controlled = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int, ctypes.c_bool, ctypes.c_bool, ctypes.c_int, ctypes.c_void_p)
        data = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p)
        background = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_bool, ctypes.c_int, ctypes.c_void_p)

        def send_char(raw: bytes | None, _id: int, _user: int) -> int:
            if raw:
                for line in raw.decode("utf-8", "replace").splitlines() or [""]:
                    kind = "stdout"
                    if line.startswith("stderr "):
                        kind, line = "stderr", line[7:]
                    elif line.startswith("stdout "):
                        line = line[7:]
                    with self._lock:
                        self.messages.append((kind, line))
            return 0

        def ignore(_raw: bytes | None, _id: int, _user: int) -> int:
            return 0

        def exited(status_: int, immediate: bool, quit_: bool, _id: int, _user: int) -> int:
            with self._lock:
                self.messages.append(("stderr", f"ngspice pidió salir (estado {status_}, inmediato={immediate}, al cerrar={quit_})."))
            return 0

        def no_data(_vec: int, _id: int, _user: int) -> int:
            return 0

        def want_data(_vec: int, _id: int, _user: int) -> int:
            return 1

        callbacks = [char(send_char), status(ignore), controlled(exited), data(no_data), data(want_data), background(ignore)]
        lib.ngSpice_Init.argtypes = [char, status, controlled, data, data, background, ctypes.c_void_p]
        lib.ngSpice_Init.restype = ctypes.c_int
        lib.ngSpice_Command.argtypes = [ctypes.c_char_p]
        lib.ngSpice_Command.restype = ctypes.c_int
        lib.ngSpice_Circ.argtypes = [ctypes.POINTER(ctypes.c_char_p)]
        lib.ngSpice_Circ.restype = ctypes.c_int
        lib.ngGet_Vec_Info.argtypes = [ctypes.c_char_p]
        lib.ngGet_Vec_Info.restype = ctypes.c_void_p
        lib.ngSpice_AllVecs.argtypes = [ctypes.c_char_p]
        lib.ngSpice_AllVecs.restype = ctypes.POINTER(ctypes.c_char_p)
        lib.ngSpice_AllPlots.argtypes = []
        lib.ngSpice_AllPlots.restype = ctypes.POINTER(ctypes.c_char_p)
        lib.ngSpice_running.argtypes = []
        lib.ngSpice_running.restype = ctypes.c_bool
        self._lib, self._callbacks = lib, callbacks
        self._clear()
        if lib.ngSpice_Init(*callbacks, None):
            raise A3DError("ngspice_missing", f"La biblioteca «{self.path}» no arrancó como ngspice.", status=409,
                           hint="Comprueba que es la biblioteca compartida de ngspice y no otro archivo con ese nombre.")
        self._clear()

    def _clear(self) -> None:
        with self._lock:
            self.messages.clear()

    def _captured(self) -> list[tuple[str, str]]:
        with self._lock:
            return list(self.messages)

    def _read_version(self) -> str:
        self._clear()
        self._lib.ngSpice_Command(b"version")
        text = " ".join(text for _, text in self._captured())
        found = re.search(r"ngspice-[0-9A-Za-z.]+", text, re.I)
        self._clear()
        return found.group(0) if found else "ngspice"

    def close(self) -> None:
        lib, self._lib, self._callbacks = self._lib, None, None
        if lib is None:
            return
        try:
            handle = ctypes.c_void_p(lib._handle)
            if os.name == "nt":
                ctypes.WinDLL("kernel32", use_last_error=True).FreeLibrary(handle)
            else:
                loader = ctypes.CDLL(None)
                closer = getattr(loader, "dlclose", None)
                if closer is not None:
                    closer.argtypes = [ctypes.c_void_p]
                    closer(handle)
        except Exception:
            pass

    def clean(self) -> None:
        self._lib.ngSpice_Command(b"destroy all")
        self._lib.ngSpice_Command(b"remcirc")
        self._clear()

    def load(self, lines: list[str]) -> None:
        self._clear()
        encoded = [line.encode("utf-8", "replace") for line in lines]
        array = (ctypes.c_char_p * (len(encoded) + 1))(*encoded, None)
        self._lib.ngSpice_Circ(array)

    def command(self, command: str) -> int:
        return int(self._lib.ngSpice_Command(command.encode("utf-8")))

    def select(self, plot: str) -> None:
        """`ngGet_Vec_Info` mira el diagrama activo: hay que elegir el suyo antes de leer sus vectores."""
        if self.command(f"setplot {plot}"):
            raise A3DError("spice_error", f"ngspice no deja leer el diagrama «{plot}».", status=422,
                           hint="Prueba con un solo análisis en el circuito.")

    def fatal(self) -> str | None:
        """El mensaje de ngspice si lo que lleva escrito es un fallo; None si solo hay avisos o nada."""
        messages = self._captured()
        stderr = [text for kind, text in messages if kind == "stderr" and text not in _BENIGN]
        bad = [line for line in stderr if any(word in line.lower() for word in _FATAL)]
        if not bad:
            return None
        keep = [line for line in stderr if line]
        return "\n".join(keep[:40] or bad[:20])

    def warnings(self) -> list[str]:
        out = []
        for kind, text in self._captured():
            if kind == "stderr" and text.startswith("Warning:") and text not in _BENIGN and text not in out:
                out.append(text)
        return out

    def plots(self) -> list[str]:
        raw = self._lib.ngSpice_AllPlots()
        out: list[str] = []
        index = 0
        if raw:
            while raw[index]:
                out.append(raw[index].decode("utf-8", "replace"))
                index += 1
        return out

    def vectors(self, plot: str) -> list[str]:
        raw = self._lib.ngSpice_AllVecs(plot.encode("utf-8"))
        out: list[str] = []
        index = 0
        if raw:
            while raw[index]:
                out.append(raw[index].decode("utf-8", "replace"))
                index += 1
        return out

    def vector(self, name: str) -> tuple[int, list[float], list[complex]]:
        """Tipo, valores reales o valores complejos de un vector. Soporta las dos formas de `vector_info`."""
        pointer = self._lib.ngGet_Vec_Info(name.encode("utf-8"))
        if not pointer:
            raise KeyError(name)
        raw = ctypes.string_at(pointer, 48)
        kind, _flags = struct.unpack_from("<ii", raw, 8)
        real_new, comp_new = struct.unpack_from("<QQ", raw, 16)
        length_new = struct.unpack_from("<i", raw, 32)[0]
        if _plausible(real_new, comp_new, length_new):
            return kind, _real(real_new, comp_new, length_new), _complex(comp_new, length_new)
        length_old = struct.unpack_from("<i", raw, 16)[0]
        real_old, comp_old = struct.unpack_from("<QQ", raw, 24)
        if _plausible(real_old, comp_old, length_old):
            return kind, _real(real_old, comp_old, length_old), _complex(comp_old, length_old)
        raise A3DError("spice_error", "La biblioteca de ngspice devuelve los vectores con un formato que Agent3D no entiende.",
                       status=422, hint="Prueba con otra versión de ngspice (la que trae KiCad 10 sirve).")

    def run_background(self, timeout: float, baseline: set[str]) -> None:
        self._lib.ngSpice_Command(b"bg_run")
        start = time.monotonic()
        started = False
        while True:
            running = bool(self._lib.ngSpice_running())
            if running:
                started = True
            if started and not running:
                return
            elapsed = time.monotonic() - start
            if not running and not started:
                if self.fatal() is not None or self._new_plots(baseline) or elapsed > 1.0:
                    return
            if elapsed > timeout:
                settle = time.monotonic() + 0.2
                while not started and not self._lib.ngSpice_running() and time.monotonic() < settle:
                    if self.fatal() is not None or self._new_plots(baseline):
                        break
                    time.sleep(0.002)
                if self._lib.ngSpice_running():
                    self._lib.ngSpice_Command(b"bg_halt")
                    deadline = time.monotonic() + 2.0
                    while self._lib.ngSpice_running() and time.monotonic() < deadline:
                        time.sleep(0.005)
                    time.sleep(0.01)
                raise A3DError("spice_timeout", f"ngspice superó el tiempo máximo de {timeout:g} s y se detuvo.", status=408,
                               hint="Acorta el análisis (.tran con menos tiempo o paso mayor) o pide más tiempo.")
            time.sleep(0.002)

    def _new_plots(self, baseline: set[str]) -> bool:
        return any(_plot_kind(name) and name not in baseline for name in self.plots())


def _plausible(real: int, comp: int, length: int) -> bool:
    if length < 0 or length > 4 * MAX_RAW_POINTS:
        return False
    if length == 0:
        return True
    return (real == 0 or real >= 0x10000) and (comp == 0 or comp >= 0x10000) and (real >= 0x10000 or comp >= 0x10000)


def _real(real: int, comp: int, length: int) -> list[float]:
    if real:
        data = (ctypes.c_double * length).from_address(real)
        return list(data)
    if comp:
        data = (ctypes.c_double * (2 * length)).from_address(comp)
        return [data[2 * i] for i in range(length)]
    return []


def _complex(comp: int, length: int) -> list[complex]:
    if not comp:
        return []
    data = (ctypes.c_double * (2 * length)).from_address(comp)
    return [complex(data[2 * i], data[2 * i + 1]) for i in range(length)]


def _plot_kind(name: str) -> str | None:
    match = re.match(r"^(op|tran|dc|ac)\d*$", name)
    return match.group(1) if match else None


def _plot_number(name: str) -> int:
    digits = re.sub(r"^\D+", "", name)
    return int(digits) if digits.isdigit() else 0


_ENGINE: _Library | None = None
_ENGINE_LOCK = threading.RLock()


def _engine() -> _Library:
    global _ENGINE
    path = find()
    if _ENGINE is None or _ENGINE.path != path:
        if _ENGINE is not None:
            _ENGINE.close()
        _ENGINE = _Library(path)
    return _ENGINE


def _drop_engine() -> None:
    global _ENGINE
    if _ENGINE is not None:
        _ENGINE.close()
        _ENGINE = None


# --- Leer el circuito y sus curvas --------------------------------------------------------------

def _strip_comment(line: str) -> str:
    if line.lstrip().startswith("*"):
        return ""
    line = line.split(";", 1)[0]
    piece = re.split(r"(?<=\s)\$", line, maxsplit=1)
    return piece[0].rstrip()


def _spice_value(token: str) -> float | None:
    match = re.fullmatch(r"([+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?)([a-zA-Z]*)", token.strip(), re.I)
    if not match:
        return None
    number = float(match.group(1))
    suffix = match.group(2).lower()
    if suffix:
        if suffix.startswith("meg"):
            number *= 1e6
        elif suffix[0] in _SPICE_SUFFIX:
            number *= _SPICE_SUFFIX[suffix[0]]
    return number


def _point_count(card: str) -> int | None:
    """Cuántos puntos pide una orden de análisis, si se puede saber sin ejecutarla."""
    words = card.split()
    kind = words[0].lower()
    try:
        if kind == ".tran" and len(words) >= 3:
            step, stop = _spice_value(words[1]), _spice_value(words[2])
            if step and stop and step > 0 and stop > 0:
                return int(stop / step) + 1
        elif kind == ".ac" and len(words) >= 5:
            mode, count = words[1].lower(), int(float(words[2]))
            first, last = _spice_value(words[3]), _spice_value(words[4])
            if first and last and count > 0 and last > first:
                times = math.log10(last / first) if mode == "dec" else math.log2(last / first) if mode == "oct" else 1.0
                return int(count * times) + 1
        elif kind == ".dc" and len(words) >= 5:
            start, stop, step = _spice_value(words[2]), _spice_value(words[3]), _spice_value(words[4])
            if start is not None and stop is not None and step:
                return int(abs((stop - start) / step)) + 1
    except ValueError:
        return None
    return None


def _refuse(what: str) -> A3DError:
    return A3DError("spice_forbidden", f"No se permite «{what[:60]}» en el circuito.", status=422,
                    hint="Escribe solo componentes, modelos (.model, .subckt) y análisis (.op, .tran, .dc o .ac). Los modelos van escritos aquí, "
                         "no en otro archivo, y las curvas se piden con probes.")


def _check_card(clean: str) -> None:
    """Rechaza la línea que no sea un componente o una orden conocida."""
    words = clean.lower().split()
    first = words[0]
    if (odd := _ODD.search(clean)) or re.search(r"\bfile\b", clean, re.I):
        raise _refuse(odd[0] if odd else "file")
    if first.startswith("."):
        if first not in _CARDS:
            raise _refuse(first)
        if first == ".model":
            kind = re.match(r"\.model\s+\S+\s+(?:ako:\s*\S+\s+)?([a-z_]\w*)", clean, re.I)
            if not kind or kind[1].lower() not in _MODELS:
                raise _refuse(f".model {kind[1] if kind else ''}".strip())
        if first.startswith(".opt"):
            for name in re.findall(r"([a-z_]\w*)(?:\s*=\s*[^\s=]+)?", clean.split(None, 1)[1] if len(words) > 1 else "", flags=re.I):
                if name.lower() not in _OPTIONS:
                    raise _refuse(f"{first} {name}")
    elif first[0] not in _ELEMENTS or first in _COMMANDS:
        raise _refuse(first)


def _prepare(netlist: str) -> tuple[list[str], list[str], list[str]]:
    """Comprueba el circuito línea a línea y lo devuelve escrito de nuevo, con las clases de análisis y los avisos."""
    if not isinstance(netlist, str) or not netlist.strip():
        raise A3DError("params_invalid", "El circuito está vacío.", status=422,
                       hint="Escribe el circuito SPICE, con título y una orden .op, .tran, .dc o .ac.")
    if len(netlist) > MAX_NETLIST:
        raise A3DError("spice_too_large", f"El circuito pasa de {MAX_NETLIST} caracteres.", status=422,
                       hint="Divídelo o usa subcircuitos más cortos.")
    text = netlist.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")
    if odd := re.search(r"[^\S \t\n]|[\x00-\x08\x0e-\x1f\x7f]", text):
        raise A3DError("spice_forbidden", f"El circuito contiene un carácter de control ({odd[0]!r}).", status=422,
                       hint="Quítalo: es texto, no un archivo binario.")
    raws = text.split("\n")
    if len(raws) > 5000:
        raise A3DError("spice_too_large", "El circuito tiene más de 5000 líneas.", status=422, hint="Divídelo o usa subcircuitos.")
    logical: list[str] = []
    for raw in raws[1:]:  # La primera línea es el título, y ngspice no necesita leerlo
        if raw.lstrip().startswith(("*#", "*ng_")):
            raise _refuse(raw.strip())
        clean = _strip_comment(raw).strip()
        if clean.startswith("+") and logical:
            logical[-1] += " " + clean[1:].strip()
        elif clean:
            logical.append(clean)
    lines, cards, dropped = ["circuito"], [], []
    elements, ended = 0, False
    for clean in logical:
        first = clean.split()[0].lower()
        if first in _IGNORED:
            dropped.append(first)
            continue
        _check_card(clean)
        if first == ".end":
            ended = True
            break
        lines.append(clean)
        if not first.startswith("."):
            elements += 1
        if _ANALYSIS.match(clean):
            cards.append(clean)
            count = _point_count(clean)
            if count is not None and count > MAX_RAW_POINTS:
                raise A3DError("spice_too_many", f"«{first}» pide unos {count} puntos y el máximo es {MAX_RAW_POINTS}.", status=422,
                               hint="Pide menos tiempo o un paso mayor: las curvas se reducen después a 1000 puntos conservando los picos.")
    if not elements:
        raise A3DError("spice_empty", "El circuito no tiene ningún componente.", status=422,
                       hint="Escribe los componentes después del título; la primera línea es el título.")
    if not cards:
        raise A3DError("spice_no_analysis", "El circuito no pide ningún análisis.", status=422,
                       hint="Añade una línea .op, .tran, .dc o .ac antes de .end.")
    lines.append(".end")
    notes: list[str] = []
    if not ended:
        notes.append("El circuito no terminaba en .end; se añadió al final.")
    if dropped:
        notes.append(f"No se usan {', '.join(dict.fromkeys(dropped))}: las curvas se piden con probes.")
    return lines, [card.split()[0][1:].lower() for card in cards], notes


def _clean_probes(probes: Any) -> list[str] | None:
    if probes is None:
        return None
    if isinstance(probes, str):
        probes = [probes]
    try:
        items = list(probes)
    except TypeError as exc:
        raise A3DError("params_invalid", "`probes` tiene que ser una lista de nombres.", status=422,
                       hint="Ejemplo: [\"v(out)\", \"i(v1)\"].") from exc
    if not items:
        return None
    if len(items) > MAX_PROBES:
        raise A3DError("params_invalid", f"Se pueden pedir como mucho {MAX_PROBES} sondas.", status=422, hint="Divide el cálculo en varios.")
    out: list[str] = []
    for item in items:
        if not isinstance(item, str) or not item.strip() or len(item.strip()) > 80 or any(ord(c) < 32 for c in item):
            raise A3DError("params_invalid", f"La sonda «{item}» no vale.", status=422, hint="Usa v(out), i(v1) o el nombre de un nudo.")
        probe = item.strip()
        if probe not in out:
            out.append(probe)
    return out


def _resolve(probe: str, available: list[str]) -> tuple[str, str]:
    """Nombre del vector en ngspice y unidad, a partir de una sonda escrita por la persona o la IA."""
    flat = {name.lower(): name for name in available}
    low = probe.lower()
    if low.startswith("v(") and probe.endswith(")"):
        wanted, unit = probe[2:-1].strip(), "V"
    elif low.startswith("i(") and probe.endswith(")"):
        inner = probe[2:-1].strip()
        wanted = inner if inner.lower().endswith("#branch") else f"{inner}#branch"
        unit = "A"
    elif probe.startswith("@"):
        wanted = probe
        suffix = probe.rsplit("[", 1)[-1].rstrip("]").lower() if "[" in probe else ""
        unit = {"i": "A", "v": "V", "p": "W"}.get(suffix, "")
    elif low.endswith("#branch"):
        wanted, unit = probe, "A"
    else:
        wanted, unit = probe, "V"
    actual = wanted if wanted in available else flat.get(wanted.lower())
    if actual is None:
        actual = flat.get(f"v({wanted})".lower())
    if actual is None and wanted.lower().startswith("v(") and wanted.lower().endswith(")"):
        actual = flat.get(wanted[2:-1].lower())
    if actual is None:
        raise A3DError("spice_probe", f"ngspice no tiene «{probe}» en este análisis.", status=422,
                       hint=f"Sondas que sí hay: {', '.join(available[:20])}.")
    return actual, unit


def _unit_of(kind: int, default: str) -> str:
    return {3: "V", 4: "A"}.get(kind, default)


def _reduce_indices(values: list[float], limit: int = MAX_POINTS) -> list[int]:
    """Índices que conservan el primero, el último y el mínimo y el máximo de cada tramo: los picos no se pierden."""
    count = len(values)
    if count <= limit:
        return list(range(count))
    if limit < 4:
        return [0, count - 1][:limit]
    inner = limit - 2
    buckets = max(1, inner // 2)
    chosen = {0, count - 1}
    span = count - 2
    for bucket in range(buckets):
        start = 1 + bucket * span // buckets
        stop = 1 + (bucket + 1) * span // buckets
        if start >= stop:
            continue
        segment = range(start, stop)
        chosen.add(min(segment, key=lambda i: values[i]))
        chosen.add(max(segment, key=lambda i: values[i]))
    return sorted(chosen)


def _spread(x: list[float], y: list[float], indices: list[int]) -> float:
    """Cuánto se aparta la curva reducida de la original, en unidades de y."""
    if len(indices) == len(y):
        return 0.0
    try:
        import numpy as np

        full_x, full_y = np.asarray(x, float), np.asarray(y, float)
        if len(full_x) > 1 and full_x[0] > full_x[-1]:
            back = [len(full_x) - 1 - i for i in indices[::-1]]
            reverse_x, reverse_y = full_x[::-1], full_y[::-1]
            approx = np.interp(reverse_x, reverse_x[back], reverse_y[back])[::-1]
        else:
            approx = np.interp(full_x, full_x[indices], full_y[indices])
        return float(np.max(np.abs(full_y - approx)))
    except Exception:
        return 0.0


def _curve(x: list[float], y: list[float], unit: str, x_unit: str, phase: list[float] | None = None) -> dict[str, Any]:
    indices = _reduce_indices(y)
    reduced = len(indices) < len(y)
    out: dict[str, Any] = {
        "unit": unit, "x_unit": x_unit,
        "x": [x[i] for i in indices], "y": [y[i] for i in indices],
        "points": len(y), "kept": len(indices), "reduced": reduced,
    }
    if phase is not None:
        out["phase_deg"] = [phase[i] for i in indices]
    if reduced:
        out["max_error"] = round(_spread(x, y, indices), 9)
    return out


def _read_plot(engine: _Library, plot: str, probes: list[str] | None) -> dict[str, Any]:
    kind = _plot_kind(plot) or "op"
    engine.select(plot)
    available = engine.vectors(plot)
    flat = {name.lower(): name for name in available}
    scale = {"tran": "time", "ac": "frequency"}.get(kind)
    if kind == "dc":
        scale = next((name for name in available if name.lower().endswith("-sweep")), None)
        if scale is None:
            scale = next((flat[n] for n in ("v-sweep", "i-sweep") if n in flat), None)
    if kind != "op" and scale is None:
        raise A3DError("spice_error", f"ngspice no da la variable de barrido de «{plot}».", status=422,
                       hint=f"Vectores que hay: {', '.join(available[:20])}.")
    actual_scale = flat.get(scale.lower()) if scale else None
    if kind != "op" and actual_scale is None:
        raise A3DError("spice_error", f"ngspice no da la variable «{scale}» de «{plot}».", status=422,
                       hint=f"Vectores que hay: {', '.join(available[:20])}.")
    x_unit = {"tran": "s", "ac": "Hz"}.get(kind, "")
    x_values: list[float] = []
    if kind != "op":
        _scale_kind, scale_real, _ = engine.vector(actual_scale)
        x_values = scale_real
        if kind == "dc":
            name = actual_scale.lower()
            x_unit = "°C" if "temp" in name else "A" if name.startswith("i") else "V"
    if probes is None:
        wanted = []
        for name in available:
            low = name.lower()
            if low in ("time", "frequency") or low.endswith("-sweep"):
                continue
            if name.endswith("#branch"):
                wanted.append(f"i({name[:-7]})")
            elif name.startswith("@"):
                wanted.append(name)
            else:
                wanted.append(f"v({name})")
    else:
        wanted = probes
    curves: dict[str, Any] = {}
    for probe in wanted:
        vector, unit_hint = _resolve(probe, available)
        vector_kind, real, comp = engine.vector(vector)
        unit = _unit_of(vector_kind, unit_hint)
        if kind == "op":
            if not real and not comp:
                raise A3DError("spice_error", f"El vector «{probe}» está vacío.", status=422, hint="Revisa el análisis y las sondas.")
            value = real[0] if real else comp[0].real
            curves[probe] = {"unit": unit, "value": value}
            continue
        if not x_values:
            raise A3DError("spice_error", f"El barrido de «{plot}» está vacío.", status=422, hint="Revisa la orden de análisis.")
        if kind == "ac" or comp:
            if not comp:
                comp = [complex(v, 0.0) for v in real]
            if len(comp) != len(x_values):
                raise A3DError("spice_error", f"«{probe}» no tiene los mismos puntos que el barrido.", status=422, hint="Revisa el circuito.")
            magnitude = [abs(value) for value in comp]
            phase = [math.degrees(math.atan2(value.imag, value.real)) for value in comp]
            curves[probe] = _curve(x_values, magnitude, unit, x_unit, phase)
        else:
            if len(real) != len(x_values):
                raise A3DError("spice_error", f"«{probe}» no tiene los mismos puntos que el barrido.", status=422, hint="Revisa el circuito.")
            curves[probe] = _curve(x_values, real, unit, x_unit)
    return {"analysis": kind, "curves": curves}


def run(netlist: str, probes: Any = None, timeout: float = 20.0) -> dict[str, Any]:
    """Simula `netlist` por dentro y devuelve las curvas de `probes` (nudos o corrientes) con sus unidades.

    El circuito lleva título en la primera línea y una orden `.op`, `.tran`, `.dc` o `.ac`. Un fallo de ngspice sale
    como A3DError con su mensaje, y la biblioteca se vuelve a cargar para que el siguiente cálculo no herede el estado.
    """
    if not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0:
        raise A3DError("params_invalid", "El tiempo máximo tiene que ser un número positivo, en segundos.", status=422)
    lines, card_kinds, notes = _prepare(netlist)
    probe_list = _clean_probes(probes)
    with _ENGINE_LOCK:
        engine = _engine()
        try:
            engine.clean()
            baseline = set(engine.plots())
            engine.load(lines)
            if message := engine.fatal():
                raise A3DError("spice_error", f"ngspice no acepta el circuito: {message}", status=422,
                               hint="Corrige la línea que señala ngspice o quita lo que no entiende.", details={"ngspice": message})
            engine.run_background(timeout, baseline)
            if message := engine.fatal():
                raise A3DError("spice_error", f"ngspice no pudo terminar: {message}", status=422,
                               hint="Revisa el circuito: puede no converger, tener un corto o faltarle valores.", details={"ngspice": message})
            new_plots = [name for name in engine.plots() if name not in baseline and _plot_kind(name)]
            if not new_plots:
                tail = engine.fatal() or "ngspice no produjo resultados."
                raise A3DError("spice_error", f"ngspice no terminó el análisis: {tail}", status=422,
                               hint="Comprueba que la orden de análisis sea válida y que el circuito tenga nodos y masa.", details={"ngspice": tail})
            ordered: list[str] = []
            for kind in card_kinds:
                for name in sorted((p for p in new_plots if _plot_kind(p) == kind and p not in ordered), key=_plot_number):
                    ordered.append(name)
                    break
            ordered += [p for p in new_plots if p not in ordered]
            warnings = [*notes, *engine.warnings()]
            analyses = [_read_plot(engine, plot, probe_list) for plot in ordered]
            engine.clean()
            out: dict[str, Any] = {"analyses": analyses, "warnings": warnings, "engine": engine.version, "note": NOTE}
            if len(analyses) == 1:
                out["analysis"], out["curves"] = analyses[0]["analysis"], analyses[0]["curves"]
            return out
        except A3DError:
            _drop_engine()
            raise
        except Exception as exc:
            _drop_engine()
            raise A3DError("spice_error", f"ngspice falló: {type(exc).__name__}: {exc}", status=422,
                           hint="Prueba con un circuito más sencillo y revisa el texto.") from exc


# --- Proceso aparte -----------------------------------------------------------------------------

_Popen = subprocess.Popen


def _spawn(args: list[str], payload: bytes, timeout: float, limit: int) -> tuple[int, bytes, bytes]:
    """Lanza el proceso con límite de tiempo y de lo que devuelve. Separado para probarlo con uno de mentira."""
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    proc = _Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=flags)
    try:
        out, err = proc.communicate(payload, timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        try:
            out, err = proc.communicate(timeout=2)
        except Exception:
            out, err = b"", b""
        raise A3DError("spice_timeout", f"ngspice superó el tiempo máximo de {timeout:g} s y se le cerró el proceso.", status=408,
                       hint="Acorta el análisis o sube el tiempo máximo.") from None
    out = out or b""
    err = err or b""
    if len(out) > limit:
        raise A3DError("spice_too_large", f"ngspice devolvió más de {limit} bytes.", status=422,
                       hint="Pide menos sondas o curvas más cortas.")
    return int(proc.returncode or 0), out, err


def _raise_remote(error: dict[str, Any]) -> None:
    raise A3DError(str(error.get("code", "spice_error")), str(error.get("message", "ngspice falló.")),
                   status=int(error.get("status", 422)), hint=error.get("hint"), details=error.get("details"))


def run_isolated(netlist: str, probes: Any = None, timeout: float = 20.0) -> dict[str, Any]:
    """Lo mismo que `run`, pero en un proceso aparte que se puede cerrar si ngspice se descontrola."""
    payload = json.dumps({"netlist": netlist, "probes": probes, "timeout": timeout}, ensure_ascii=False).encode("utf-8")
    code, out, err = _spawn([sys.executable, "-m", "agent3d.plugins.electronics.spice"], payload, timeout + PROCESS_MARGIN, MAX_OUTPUT)
    text = out.decode("utf-8", "replace").strip()
    try:
        data = json.loads(text) if text else None
    except ValueError:
        data = None
    if isinstance(data, dict) and "error" in data:
        _raise_remote(data["error"])
    if code != 0 or not isinstance(data, dict) or "result" not in data:
        tail = err.decode("utf-8", "replace").strip()[-500:] or text[-500:]
        raise A3DError("spice_failed", f"ngspice se cerró sin devolver el resultado (código {code}).", status=422,
                       hint="Prueba con un circuito más sencillo; si se repite, revisa la instalación de ngspice.", details=tail)
    return data["result"]


def main() -> int:
    """Entrada de `python -m agent3d.plugins.electronics.spice`: lee un JSON por teclado y escribe otro."""
    try:
        raw = sys.stdin.buffer.read(MAX_NETLIST * 2 + 4096)
        request = json.loads(raw.decode("utf-8"))
        result = run(request["netlist"], request.get("probes"), float(request.get("timeout", 20.0)))
        answer: dict[str, Any] = {"result": result}
        code = 0
    except A3DError as exc:
        answer = {"error": {**exc.to_dict(), "status": exc.status}}
        code = 1
    except Exception as exc:  # noqa: BLE001 - el proceso aparte cuenta cualquier fallo como JSON
        answer = {"error": {"code": "spice_failed", "message": "ngspice falló de forma inesperada.", "hint": "Prueba con un circuito más sencillo.",
                            "details": f"{type(exc).__name__}: {exc}", "status": 500}}
        code = 1
    sys.stdout.write(json.dumps(answer, ensure_ascii=False))
    sys.stdout.flush()
    return code


if __name__ == "__main__":
    raise SystemExit(main())
