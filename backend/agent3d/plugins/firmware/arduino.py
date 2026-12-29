"""arduino-cli: encontrarlo, descargarlo con permiso y compilar con él. Siempre como programa aparte."""

from __future__ import annotations

import io
import json
import os
import platform
import shutil
import subprocess
import tarfile
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ...core.downloads import Downloads
from ...core.errors import A3DError
from ...core.jobs import JobContext, JobManager
from . import esp32, pico, stm32, tools, trimmed

LOCK: dict[str, Any] = json.loads(Path(__file__).with_name("arduino.lock.json").read_text("utf-8"))
_EXE = "arduino-cli.exe" if os.name == "nt" else "arduino-cli"
AVR, ESPRESSIF, STM, PICO = "arduino:avr", "esp32:esp32", "STMicroelectronics:stm32", "rp2040:rp2040"
MB, DISK_MB = 96, 395  # El CI de Windows mide lo que ocupa de verdad: tests/firmware/instalar.py
CLI, AVR_NAME, AVR_BYTES = "arduino-cli", "Compilador de Arduino", 75_000_000
STM_MB, STM_DISK_MB = round(sum(p["mb"] for p in stm32.trimmed_info()["packages"])), stm32.LOCK["disk_mb"]
_lacks: dict[str, tuple[float, dict[str, str]]] = {}  # Lo mismo cuando no está, solo unos segundos
_ready: dict[str, dict[str, str]] = {}  # Núcleos instalados según cada programa. Solo se recuerda si está el que hace falta


@dataclass
class Toolchain:
    exe: Path
    origin: str  # agent3d, variable, path o ide
    env: dict[str, str] = field(default_factory=dict)

    def extra(self, board: str) -> list[str]:
        """El compilador de STM32 busca una cabecera por una ruta que da rodeos y, en Windows, pasa de 260 letras: se le dice dónde está."""
        root = Path(self.env.get("ARDUINO_DIRECTORIES_DATA", "")) / "packages/STMicroelectronics/tools/xpack-arm-none-eabi-gcc"
        found = next(root.glob(f"*/arm-none-eabi/include/c++/*/arm-none-eabi/{'thumb/v7e-m+fp/hard' if stm32.is_f4(board) else 'thumb/v7-m/nofp'}"), None) if self.origin == "stm32" else None
        return ["--build-property", f"compiler.cpp.extra_flags=-isystem {found.as_posix()}"] if found else []

    def call(self, *args: str, timeout: float = 60) -> Any:
        done = subprocess.run([str(self.exe), *args, "--json"], capture_output=True, timeout=timeout, env={**os.environ, **self.env},  # noqa: S603
                              creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        return read_json(done.stdout.decode("utf-8", "replace"))

    def cores(self, need: str = AVR) -> dict[str, str]:
        """Núcleos instalados: {"arduino:avr": "1.8.6"}."""
        key = str(self.exe) + self.env.get("ARDUINO_DIRECTORIES_DATA", "")
        if need not in _ready.get(key, {}):
            at, cores = _lacks.get(key, (0.0, {}))
            if at and time.monotonic() - at < 20 and need not in cores:  # Preguntar cuesta segundos y se pregunta varias veces seguidas
                return cores
            try:
                found = self.call("core", "list")
                cores = {p["id"]: p.get("installed_version", "") for p in found.get("platforms") or []}
            except (OSError, subprocess.SubprocessError, ValueError, KeyError, AttributeError):
                return {}
            if need not in cores:
                _lacks[key] = (time.monotonic(), cores)
                return cores
            _ready[key] = cores
        return _ready[key]


def read_json(text: str) -> Any:
    """arduino-cli puede escribir avisos antes del JSON."""
    start = text.find("{")
    if start < 0:
        raise ValueError(text[-500:])
    return json.JSONDecoder().raw_decode(text[start:])[0]


def folder(home: Path) -> Path:
    return home / "herramientas" / f"arduino-cli-{LOCK['version']}"


def _own(home: Path) -> Toolchain:
    root = folder(home)
    data = {"DATA": root / "datos", "DOWNLOADS": root / "descargas", "USER": root / "usuario"}
    return Toolchain(root / _EXE, "agent3d", {f"ARDUINO_DIRECTORIES_{k}": str(v) for k, v in data.items()} | {"ARDUINO_UPDATER_ENABLE_NOTIFICATION": "false"})


def candidates(home: Path) -> list[Toolchain]:
    """El de Agent3D, el que diga AGENT3D_ARDUINO_CLI, el del PATH y el que trae Arduino IDE 2. Los tres últimos usan los
    núcleos y bibliotecas que la persona ya tenga instalados."""
    out = [_own(home)]
    if raw := os.environ.get("AGENT3D_ARDUINO_CLI"):
        out.append(Toolchain(Path(raw), "variable"))
    if hit := shutil.which("arduino-cli"):
        out.append(Toolchain(Path(hit), "path"))
    ide = Path("resources/app/lib/backend/resources") / _EXE
    for var, sub in (("LOCALAPPDATA", "Programs/Arduino IDE"), ("LOCALAPPDATA", "Programs/arduino-ide"), ("ProgramFiles", "Arduino IDE")):
        if var in os.environ:
            out.append(Toolchain(Path(os.environ[var]) / sub / ide, "ide"))
    return [t for t in out if t.exe.is_file()]


def coming(jobs: JobManager) -> set[str]:
    """Los trabajos que están bajando un compilador."""
    return {j.id for j in jobs.list() if j.command == "firmware.install_tools" and not j.finished}


def core_of(board: str) -> str:
    if board.startswith(STM + ":"):
        return STM
    if board.startswith(PICO + ":"):
        return PICO
    return ESPRESSIF if board.startswith("esp32:") else AVR


def find(home: Path, core: str = AVR, board: str = "") -> Toolchain | None:
    """El primero que tiene ese soporte. Con `board`, en ESP32, el nuestro solo cuenta si trae su chip."""
    options = candidates(home)
    if core == ESPRESSIF and (esp32.ready(esp32.chip_of(board)) if board else any(map(esp32.ready, esp32.CHIPS))):
        options = [_esp(t) for t in options[:1]] + options
    if core == STM:  # Primero el que descargó Agent3D, con su carpeta aparte: no toca los núcleos de la persona
        # Sin nada instalado ni se le pregunta: arduino-cli bajaría sus índices, sin permiso y sin que se vea
        options = [_stm(t) for t in options[:1] if stm32.ready(stm_root(), board)] + options
    if core == PICO and pico.ready():
        options = [_pico(t) for t in options[:1]] + options
    if len(options) > 1:
        with ThreadPoolExecutor(len(options)) as pool:
            return next((t for t, cores in zip(options, pool.map(lambda t: t.cores(core), options), strict=True) if core in cores), None)
    return next((t for t in options if core in t.cores(core)), None)


def _stm(base: Toolchain) -> Toolchain:
    return _apart(base, "stm32", stm_root(), tools.STM["index"])


def _esp(base: Toolchain) -> Toolchain:
    return _apart(base, "esp32", esp32.root(), esp32.LOCK["index"])


def _pico(base: Toolchain) -> Toolchain:
    return _apart(base, "pico", pico.root(), pico.LOCK["index"])


def _apart(base: Toolchain, origin: str, root: Path, index: str) -> Toolchain:
    data = {"DIRECTORIES_DATA": root / "datos", "DIRECTORIES_DOWNLOADS": root / "descargas", "DIRECTORIES_USER": root / "usuario", "BOARD_MANAGER_ADDITIONAL_URLS": index}
    return Toolchain(base.exe, origin, {f"ARDUINO_{k}": str(v) for k, v in data.items()} | {"ARDUINO_UPDATER_ENABLE_NOTIFICATION": "false"})


def stm_root() -> Path:
    return (tools.base() / "stm32").resolve()  # arduino-cli no lee sus núcleos a través de un enlace de carpeta


def esp_download(home: Path, chip: str) -> dict[str, Any]:
    """Qué bajaría `install_esp` y con qué parámetros se pide. La isla lo enseña tal cual."""
    info = esp32.info(chip)
    if not candidates(home):
        info["packages"].insert(0, {"name": CLI, "mb": trimmed.mb(_package()["size"])})
    return {**info, "params": {"esp32": True, "chip": chip}}


def esp_downloads(home: Path) -> dict[str, Any]:
    """Los chips que faltan. Ninguno si la persona ya tiene el soporte de Espressif."""
    lack = [c for c in esp32.CHIPS if find(home, ESPRESSIF, f"esp32:esp32:{c}") is None] if trimmed.supported() else []
    return {c: esp_download(home, c) for c in lack}


def missing(core: str = AVR, board: str = "", home: Path | None = None) -> A3DError:
    chip = esp32.chip_of(board)
    if core == ESPRESSIF and chip and home and trimmed.supported():
        info = esp_download(home, chip)
        return A3DError("esp32_missing", f"Falta el compilador de {esp32.CHIPS[chip]['name']}.", status=409, details={"download": info},
                        hint=f"Descárgalo con firmware.install_tools, esp32=true y chip={chip} (unos {sum(p['mb'] for p in info['packages']):.0f} MB, {info['disk_mb']} MB en disco), con permiso del usuario.")
    if core == ESPRESSIF:
        return A3DError("esp32_compiler_missing", "Falta el compilador de ESP32.", status=409,
                        hint="La persona puede ponerlo desde Arduino IDE: Gestor de placas, «esp32» de Espressif Systems. Ocupa varios GB.")
    if core == STM:
        return A3DError("stm32_missing", "Falta lo necesario para el STM32.", status=409,
                        hint=f"Descárgalo con firmware.install_tools y stm32=true (unos {STM_MB} MB, {STM_DISK_MB} MB en disco), con permiso del usuario.", details={"download": stm32.trimmed_info()})
    if core == PICO:
        info = pico.info(compiler=trimmed.supported())
        return A3DError("pico_missing", "Falta el compilador de Raspberry Pi Pico.", status=409, details={"download": info} if trimmed.supported() else None,
                        hint=f"Descárgalo con firmware.install_tools y pico=true (unos {sum(p['mb'] for p in info['packages']):.0f} MB, {info['disk_mb']} MB en disco), con permiso del usuario." if trimmed.supported()
                        else "Ponlo desde Arduino IDE: Gestor de placas, «Raspberry Pi Pico/RP2040/RP2350» de Earle Philhower.")
    return A3DError("compiler_missing", "Falta el compilador de Arduino.", status=409,
                    hint="Instálalo desde el banco Electrónica o con firmware.install_tools, con permiso del usuario. "
                         "Si ya tienes arduino-cli, indica su ruta en AGENT3D_ARDUINO_CLI.",
                    details={"download": download_info()})


def download_info() -> dict[str, Any]:
    return {"version": LOCK["version"], "license": LOCK["license"], "core": LOCK["core"], "libraries": LOCK["libraries"], "mb": MB, "disk_mb": DISK_MB}


def install_stm(home: Path, job: JobContext, official: bool = False) -> Toolchain:
    """Compilador, soporte y emulador de la Blue Pill y la Black Pill. Si la persona ya tiene el soporte en su Arduino, se usa el suyo."""
    chain, base = find(home, STM, stm32.F4), next(iter(candidates(home)), None)
    if chain is None and not trimmed.supported():
        return _install_stm_by_cli(home, job)
    info = stm32.LOCK
    items = [] if base else [(CLI, _package()["size"])]
    if chain is None:
        items += [(stm32.COMPILER, info["official" if official else "trimmed"]["size"]), (stm32.SUPPORT, sum(p["size"] for p in info["parts"]))]
    items.append((stm32.EMULATOR, tools.STM_BYTES))
    with Downloads(job, items, {"stm32": True, "official": official}) as d:
        base = base or fetch_cli(home, d)
        if chain is None:
            chain = _stm(base)
            root = stm_root()
            root.mkdir(parents=True, exist_ok=True)
            stm32.install(root, job, d, official)
            _run(chain, job, ["core", "update-index"], root)
            _lacks.clear()
            if STM not in chain.cores(STM):
                raise missing(STM)
            d.done(stm32.SUPPORT)
            shutil.rmtree(root / "descargas", ignore_errors=True)
        tools.install_stm(d, stm32.EMULATOR)
    return chain


def install_esp(home: Path, job: JobContext, chip: str, official: bool = False) -> Toolchain | None:
    """Compilador, bibliotecas de un chip y emulador. Si la persona ya tiene el soporte en su Arduino, se usa el suyo y no se toca."""
    chain = find(home, ESPRESSIF, f"esp32:esp32:{chip}")
    ours = chain is None and trimmed.supported()
    base = next(iter(candidates(home)), None)
    items: list[tuple[str, int | None]] = [(CLI, _package()["size"])] if ours and base is None else []
    with Downloads(job, [*items, *(esp32.items(chip, official) if ours else []), (tools.ESP, tools.LOCK["size"])], {"esp32": True, "chip": chip, "official": official}) as d:
        if ours:
            chain, root = _esp(base or fetch_cli(home, d)), esp32.root()
            root.mkdir(parents=True, exist_ok=True)
            esp32.install(chip, job, d, official)
            _run(chain, job, ["core", "update-index"], root)
            _lacks.clear()
            if ESPRESSIF not in chain.cores(ESPRESSIF):
                raise missing(ESPRESSIF)
            if any(i.name == esp32.SUPPORT for i in d.state.items):
                d.done(esp32.SUPPORT)
            shutil.rmtree(root / "descargas", ignore_errors=True)
        tools.install(d=d)
    return chain


def install_pico(home: Path, job: JobContext) -> Toolchain | None:
    """Compilador, soporte y emulador de la Pico. Si la persona ya tiene ese soporte en su Arduino, se usa el suyo y no se toca."""
    chain, base = find(home, PICO), next(iter(candidates(home)), None)
    ours = chain is None and trimmed.supported()
    items: list[tuple[str, int | None]] = [(CLI, _package()["size"])] if ours and base is None else []
    with Downloads(job, [*items, *(pico.items() if ours else []), (pico.EMULATOR, pico.EMULATOR_BYTES)], {"pico": True}) as d:
        if ours:
            chain, root = _pico(base or fetch_cli(home, d)), pico.root()
            root.mkdir(parents=True, exist_ok=True)
            pico.install(job, d)
            _run(chain, job, ["core", "update-index"], root)
            _lacks.clear()
            if PICO not in chain.cores(PICO):
                raise missing(PICO)
            if any(i.name == pico.SUPPORT for i in d.state.items):
                d.done(pico.SUPPORT)
            shutil.rmtree(root / "descargas", ignore_errors=True)
        pico.install_emulator(d)
    return chain


def _run(chain: Toolchain, job: JobContext, args: list[str], cwd: Path, timeout: float = 1200, enough: Any = None) -> None:
    code, log = job.run_process([str(chain.exe), *args, "--no-color"], cwd=cwd, env=chain.env, timeout=timeout, enough=enough)
    if code:
        raise A3DError("download_failed", "Arduino no pudo descargar sus herramientas.", details=log[-1500:],
                       hint="Comprueba la conexión y prueba otra vez: sigue por donde iba.")


def _install_stm_by_cli(home: Path, job: JobContext) -> Toolchain:
    """Fuera de Windows no hay paquete recortado: lo baja entero arduino-cli, del índice oficial de stm32duino."""
    chain = _stm((candidates(home) or [install(home, job)])[0])
    job.progress(None, "Descargando el emulador de STM32")
    tools.install_stm()
    root = stm_root()
    if shutil.disk_usage(tools.base().parent).free < 5e9:
        raise A3DError("disk_full", "No hay sitio: el soporte de STM32 ocupa 3 GB y hacen falta 5 libres para descargarlo.", status=409)
    root.mkdir(parents=True, exist_ok=True)
    job.progress(None, "Leyendo el índice de STM32")
    _run(chain, job, ["core", "update-index"], root)
    job.progress(None, f"Descargando el compilador de STM32: unos {tools.STM['core_mb']} MB")
    _run(chain, job, ["core", "install", tools.STM["core"], "--skip-post-install"], root, 3600)
    shutil.rmtree(root / "descargas", ignore_errors=True)
    _lacks.clear()
    if STM not in chain.cores(STM):
        raise missing(STM)
    return chain


def _package() -> dict[str, Any]:
    key = {"nt": "win-64", "posix": "linux-64"}.get(os.name, "")
    if key not in LOCK["platforms"] or platform.machine().lower() not in ("amd64", "x86_64") or platform.system() == "Darwin":
        raise A3DError("unsupported_os", "La descarga automática solo está preparada para Windows y Linux de 64 bits.",
                       hint="Instala arduino-cli y define AGENT3D_ARDUINO_CLI.")
    return LOCK["platforms"][key]


def _unpack(raw: bytes, name: str) -> dict[str, bytes]:
    """Solo el programa y su licencia."""
    keep = {_EXE, "LICENSE.txt"}
    if name.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            return {n: z.read(n) for n in z.namelist() if n in keep}
    with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
        return {m.name: f.read() for m in tar.getmembers() if m.name in keep and (f := tar.extractfile(m))}


def libraries(chain: Toolchain, job: Any) -> None:
    """Las bibliotecas de los componentes, para quien instaló cuando eran menos. Solo en el compilador de Agent3D: lo de la persona no se toca."""
    if chain.origin != "agent3d":
        return
    code, log = job.run_process([str(chain.exe), "lib", "install", *LOCK["libraries"], "--no-color"], cwd=chain.exe.parent, env=chain.env, timeout=1200)
    if code:
        raise A3DError("download_failed", "Arduino no pudo descargar las bibliotecas.", details=log[-1500:], hint="Comprueba la conexión y prueba otra vez.")


def fetch_cli(home: Path, d: Downloads) -> Toolchain:
    package, own, root = _package(), _own(home), folder(home)
    archive = d.fetch(CLI, LOCK["url"] + package["file"], package["size"], package["sha256"], root / package["file"])
    d.installing(CLI)
    for name, data in sorted(_unpack(archive.read_bytes(), package["file"]).items(), key=lambda x: x[0] == _EXE):
        (root / name).write_bytes(data)
    own.exe.chmod(0o755)
    archive.unlink()
    d.done(CLI)
    return own


def install(home: Path, job: JobContext) -> Toolchain:
    own, root = _own(home), folder(home)
    # Lo que arduino-cli baja por su cuenta se mide mirando cuánto crece su carpeta de descargas.
    with Downloads(job, [*([] if own.exe.is_file() else [(CLI, _package()["size"])]), (AVR_NAME, AVR_BYTES)]) as d:
        if not own.exe.is_file():
            fetch_cli(home, d)
        d.count(AVR_NAME, 0)
        looked = 0.0

        def look() -> bool:
            nonlocal looked
            if time.monotonic() - looked > 0.5:
                looked = time.monotonic()
                d.count(AVR_NAME, max(d.state.items[-1].done, min(_weight(root / "descargas"), AVR_BYTES)))
            return False

        for args in (["core", "update-index"], ["lib", "update-index"], ["core", "install", LOCK["core"], "--skip-post-install"], ["lib", "install", *LOCK["libraries"]]):
            _run(own, job, args, root, enough=look)
        _ready.pop(str(own.exe), None)
        _lacks.clear()
        shutil.rmtree(root / "descargas", ignore_errors=True)
        if "arduino:avr" not in own.cores():
            raise missing()
        d.done(AVR_NAME)
    return own


def _weight(folder: Path) -> int:
    total = 0
    for p in folder.rglob("*"):
        with suppress(OSError):  # arduino-cli renombra mientras se mira
            total += p.stat().st_size if p.is_file() else 0
    return total
