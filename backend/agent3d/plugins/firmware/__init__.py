"""Programas de las placas: escribirlos, compilarlos y hablarles por serie.

Compilar usa arduino-cli como programa aparte. Lo compilado solo corre en un emulador, en un proceso de Node sin escritura y sin
acceso a otros archivos (`host/`). Nunca se graba una placa real.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any, Literal

from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from ..electronics.schema import board_of, check, component, load, program, store
from . import arduino, build, pico, stm32, tools


class ProgramParams(Params):
    component: str = Field(description="Placa, por ejemplo uno")
    files: dict[str, str | None] = Field(description="Nombre → texto completo. Los que no se nombran se quedan como están; null borra uno")


@command("firmware.set_program", "Cambiar el programa", kind="edit", examples=[{"component": "uno", "files": {"main.ino": "void setup() {}\nvoid loop() {}\n"}}])
def set_program(ctx: Context, p: ProgramParams) -> dict[str, Any]:
    """Escribe el programa de una placa. El archivo principal es main.ino; se pueden añadir .h y .cpp propios. No compila ni
    arranca nada: sigue con firmware.compile. Si el montaje está encendido, sigue con el programa anterior hasta electronics.start."""
    data = load(ctx.doc)
    component(data, p.component)
    files = dict(data.programs[p.component].files) if p.component in data.programs else {}
    for name, text in p.files.items():
        if text is None:
            files.pop(name, None)
        else:
            files[name] = text
    data.programs[p.component] = program(files, board_of(data, p.component))
    check(data, ctx.doc, set())
    store(ctx.doc, data)
    return {"files": {k: len(v.splitlines()) for k, v in files.items()}}


def _which(cid: str, programmed: Iterable[str]) -> str:
    """La placa que se nombra o, si no se nombra, la única que tiene programa."""
    known = sorted(programmed)
    if cid or not known:
        return cid or "uno"
    if len(known) > 1:
        raise A3DError("params_invalid", "Hay varias placas con programa.", hint=f"Di cuál en `component`: {', '.join(known)}.")
    return known[0]


class CompileParams(Params):
    component: str = Field("", description="Placa; vacío = la única con programa")


@command("firmware.compile", "Compilar", kind="control", job=True, examples=[{"component": "uno"}])
def compile_(ctx: Context, p: CompileParams) -> dict[str, Any]:
    """Compila el programa de una placa. `ok: false` no es un fallo del comando: `errors` dice archivo, línea, columna, el mensaje
    del compilador y qué suele querer decir. Corrige con firmware.set_program y repite. `size` es lo que ocupa. No arranca nada."""
    from ..electronics import compile_and_store

    data = load(ctx.doc)
    cid = _which(p.component, data.programs)
    component(data, cid)
    if cid not in data.programs:
        raise A3DError("no_program", f"«{cid}» no tiene programa.", hint="Escríbelo con firmware.set_program.")
    return build.public(compile_and_store(ctx, cid, data.programs[cid])) or {}


class SendParams(Params):
    component: str = Field("", description="Placa; vacío = la única en marcha")
    text: str = Field("", max_length=500)
    newline: bool = Field(True, description="Añadir un salto de línea al final")
    http: str | None = Field(None, max_length=2000, description="ESP32: pide su página, «GET /servo?a=90»")
    ble: str | None = Field(None, max_length=1200, description="ESP32 por Bluetooth: vacío lista, «UUID» lee, «UUID 5a» escribe en hexadecimal")


@command("firmware.send", "Escribir por serie", kind="control", blocking=True, examples=[{"component": "uno", "text": "abrir"}])
def send(ctx: Context, p: SendParams) -> dict[str, Any]:
    """Escribe en el puerto serie de una placa encendida. Lo que conteste sale en electronics.read."""
    from ..electronics import running

    live, bench = running(ctx.app)
    cid = _which(p.component, bench.boards)
    if cid not in bench.boards:
        raise A3DError("no_program", f"«{cid}» no está en marcha.", hint="Enciende con electronics.start.")
    if p.http or p.ble is not None:
        web = bench.boards[cid].web
        if web is None:
            raise A3DError("no_wifi", f"«{cid}» no tiene Wi-Fi ni Bluetooth.", hint="Solo las ESP32.", status=409)
        return web.request(p.http) if p.http else web.bluetooth(p.ble or "")
    with live.cond:
        bench.type(cid, p.text + ("\n" if p.newline else ""))
    return {"sent": len(p.text) + p.newline}


@command("firmware.tools", "Estado del compilador", blocking=True)
def tools_(ctx: Context) -> dict[str, Any]:
    """Dice si hay compilador y, si no, qué se descargaría. `esp32`: su compilador y su emulador."""
    chain = arduino.find(ctx.app.home)
    return {"available": chain is not None, "origin": chain.origin if chain else None, "path": str(chain.exe) if chain else None,
            "cores": chain.cores() if chain else {},
            "esp32": {"compiler": arduino.find(ctx.app.home, arduino.ESPRESSIF) is not None, "emulator": tools.installed()},
            "stm32": arduino.find(ctx.app.home, arduino.STM, stm32.F4) is not None and tools.stm_installed(),
            "pico": {"compiler": arduino.find(ctx.app.home, arduino.PICO) is not None, "emulator": pico.emulator_ready()},
            "stm32_download": stm32.trimmed_info(), "esp32_downloads": arduino.esp_downloads(ctx.app.home),
            "download": None if chain else arduino.download_info()}


class InstallParams(Params):
    esp32: bool = False
    chip: Literal["esp32", "esp32s3", "esp32c3", "esp32p4"] = Field("esp32", description="Con `esp32`: el de la placa; CAM y DevKit son esp32")
    stm32: bool = False
    pico: bool = False
    official: bool = Field(False, description="El compilador oficial de STM32 o ESP32 entero, si no se pudo bajar el recortado")


@command("firmware.install_tools", "Descargar el compilador de Arduino", kind="control", job=True, download=True,
         confirm=f"Descarga arduino-cli {arduino.LOCK['version']} de su GitHub oficial y, desde los servidores de Arduino, el compilador para Arduino Uno y las "
                 f"bibliotecas de los componentes (unos {arduino.MB} MB en total, {arduino.DISK_MB} MB en disco). Con `esp32`, lo que falte para su `chip`: el compilador recortado del GitHub de Agent3D y las bibliotecas y el emulador del GitHub de Espressif (unos 140 a 170 MB, 0,7 GB en disco). "
                 f"Con `stm32`, el compilador de STM32 recortado del GitHub de Agent3D, el soporte oficial de stm32duino y su emulador (unos {arduino.STM_MB} MB, {arduino.STM_DISK_MB} MB en disco). "
                 f"Con `pico`, el compilador y el soporte de Raspberry Pi Pico, del GitHub de su autor, y su emulador (unos {sum(x['mb'] for x in pico.info(every=True)['packages']):.0f} MB, {pico.LOCK['disk_mb']} MB en disco). "
                 f"Con `official`, el compilador es el oficial entero: {stm32.LOCK['official']['size'] / 1e6:.0f} MB el de STM32, 414 el de ESP32 y S3 y 706 el de C3 y P4, y se recorta al instalarlo.")
def install(ctx: Context, p: InstallParams) -> dict[str, Any]:
    """Descarga el compilador de Arduino a la carpeta de Agent3D, si no hay ya uno, con las bibliotecas de los componentes.
    No toca Arduino IDE. Con `esp32`, `stm32` o `pico`, en su lugar, el compilador y el emulador de esa familia."""
    if p.pico:
        chain = arduino.install_pico(ctx.app.home, ctx.job)
        return {"path": str(chain.exe) if chain else str(pico.folder())}
    if p.stm32:
        return {"path": str(arduino.install_stm(ctx.app.home, ctx.job, p.official).exe)}
    if p.esp32:
        chain = arduino.install_esp(ctx.app.home, ctx.job, p.chip, p.official)
        return {"path": str(chain.exe) if chain else str(tools.folder())}
    if chain := arduino.find(ctx.app.home):
        arduino.libraries(chain, ctx.job)
    else:
        chain = arduino.install(ctx.app.home, ctx.job)
    return {"path": str(chain.exe), "origin": chain.origin}
