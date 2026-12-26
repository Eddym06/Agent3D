"""Programas de las placas: escribirlos, compilarlos y hablarles por serie.

Compilar usa arduino-cli como programa aparte. Lo compilado solo corre en un emulador, en un proceso de Node sin escritura y sin
acceso a otros archivos (`host/`). Nunca se graba una placa real.
"""

from __future__ import annotations

from typing import Any

from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from ..electronics.schema import board_of, check, component, load, program, store
from . import arduino, build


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


class CompileParams(Params):
    component: str = Field("uno", description="Placa")


@command("firmware.compile", "Compilar", kind="control", job=True, examples=[{"component": "uno"}])
def compile_(ctx: Context, p: CompileParams) -> dict[str, Any]:
    """Compila el programa de una placa. `ok: false` no es un fallo del comando: `errors` dice archivo, línea, columna, el mensaje
    del compilador y qué suele querer decir. Corrige con firmware.set_program y repite. `size` es lo que ocupa. No arranca nada."""
    from ..electronics import compile_and_store

    data = load(ctx.doc)
    component(data, p.component)
    if p.component not in data.programs:
        raise A3DError("no_program", f"«{p.component}» no tiene programa.", hint="Escríbelo con firmware.set_program.")
    return build.public(compile_and_store(ctx, p.component, data.programs[p.component])) or {}


class SendParams(Params):
    component: str = Field("uno", description="Placa")
    text: str = Field(max_length=500)
    newline: bool = Field(True, description="Añadir un salto de línea al final")


@command("firmware.send", "Escribir por serie", kind="control", blocking=True, examples=[{"component": "uno", "text": "abrir"}])
def send(ctx: Context, p: SendParams) -> dict[str, Any]:
    """Escribe en el puerto serie de una placa encendida, como desde el monitor serie. Lo que conteste sale en electronics.read."""
    from ..electronics import running

    live, bench = running(ctx.app)
    if p.component not in bench.boards:
        raise A3DError("no_program", f"«{p.component}» no está en marcha.", hint="Enciende con electronics.start.")
    with live.cond:
        bench.type(p.component, p.text + ("\n" if p.newline else ""))
    return {"sent": len(p.text) + p.newline}


@command("firmware.tools", "Estado del compilador", blocking=True)
def tools_(ctx: Context) -> dict[str, Any]:
    """Dice si hay un compilador de Arduino listo, de quién es y, si no, qué se descargaría."""
    chain = arduino.find(ctx.app.home)
    lock = arduino.LOCK
    return {"available": chain is not None, "origin": chain.origin if chain else None, "path": str(chain.exe) if chain else None,
            "cores": chain.cores() if chain else {}, "download": None if chain else {
                "version": lock["version"], "license": lock["license"], "core": lock["core"], "libraries": lock["libraries"], "mb": MB, "disk_mb": DISK_MB}}


MB, DISK_MB = 90, 370  # El CI de Windows mide lo que ocupa de verdad: tests/firmware/instalar.py


@command("firmware.install_tools", "Descargar el compilador de Arduino", kind="control", job=True,
         confirm=f"Descarga arduino-cli {arduino.LOCK['version']} de su GitHub oficial y, desde los servidores de Arduino, el compilador para Arduino Uno y dos "
                 f"bibliotecas (unos {MB} MB en total, {DISK_MB} MB en disco).")
def install(ctx: Context) -> dict[str, Any]:
    """Descarga arduino-cli con versión y suma fijadas, el compilador para Arduino Uno y las bibliotecas Servo y LiquidCrystal I2C, y
    los deja en la carpeta de Agent3D. No instala nada en Windows ni toca Arduino IDE. Si ya hay un arduino-cli listo, no hace nada."""
    chain = arduino.find(ctx.app.home) or arduino.install(ctx.app.home, ctx.job)
    return {"path": str(chain.exe), "origin": chain.origin}
