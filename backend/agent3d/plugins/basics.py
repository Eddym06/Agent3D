"""Lo que Agent3D baja sin que nadie lo pida, porque la persona lo decidió así: lo básico (emuladores de placas y programas de
resistencia) al abrirse la primera vez, y el compilador de una placa en cuanto se pone en el circuito, para que esté listo al compilar.

Todo viene de sus autores o de nuestra publicación, con su suma comprobada; se ve en la isla de descargas y se puede cancelar. Solo lo
enciende `agent3d serve` (`start`): ni las pruebas ni quien use Agent3D como biblioteca bajan nada."""

from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..core.bus import Context, Params, command
from ..core.downloads import Downloads
from .fea import tools as fea
from .firmware import arduino, esp32, pico, stm32, tools

if TYPE_CHECKING:
    from ..core.events import Event
    from ..core.runtime import Runtime

log = logging.getLogger("agent3d.basics")
DECLINED = "herramientas/no-bajar-lo-basico"  # La persona canceló la descarga: no se vuelve a empezar sola

_FEA_MAX = max(sum(x["size"] for x in p["zstd"] + p["packages"]) for p in fea.LOCK["platforms"].values())
MB = round((tools.LOCK["size"] + tools.STM_BYTES + pico.EMULATOR_BYTES + _FEA_MAX) / 1e6)


def missing(home: Path) -> list[tuple[str, int]]:
    out = [] if tools.installed() else [(tools.ESP, tools.LOCK["size"])]
    out += [] if tools.stm_installed() else [(stm32.EMULATOR, tools.STM_BYTES)]
    out += [] if pico.emulator_ready() else [(pico.EMULATOR, pico.EMULATOR_BYTES)]
    if (info := fea.download_info()) and not all(fea.find(home, n) for n in ("gmsh", "ccx")):
        out.append((fea.TITLE, info["bytes"]))
    return out


@command("basics.status", "Qué falta de lo básico", blocking=True)
def status(ctx: Context) -> dict[str, Any]:
    """Qué emuladores de placas y programas de resistencia faltan, y cuánto pesan. Los compiladores van aparte, al usarlos."""
    return {"missing": [{"name": n, "mb": round(size / 1e6, 1)} for n, size in missing(ctx.app.home)]}


class InstallParams(Params):
    auto: bool = False


@command("basics.install", "Descargar lo básico", kind="control", job=True, download=True,
         confirm=f"Descarga lo que falte de los emuladores de ESP32, STM32 y Raspberry Pi Pico y de Gmsh y CalculiX (hasta {MB} MB), "
                 "de sus páginas oficiales, y lo guarda en la carpeta de Agent3D.")
def install(ctx: Context, p: InstallParams) -> dict[str, Any]:
    """Baja de una vez los emuladores de placas y los programas de resistencia que falten."""
    items = missing(ctx.app.home)
    names = [n for n, _ in items]
    with Downloads(ctx.job, list(items), {"auto": True} if p.auto else {}) as d:
        # Cada uno queda puesto al acabar: si el siguiente falla, no se repite
        if tools.ESP in names:
            tools.install(d=d)
        if stm32.EMULATOR in names:
            tools.install_stm(d, stm32.EMULATOR)
        if pico.EMULATOR in names:
            pico.install_emulator(d)
        if fea.TITLE in names:
            fea.install(ctx.app.home, ctx.job, d=d)
            ctx.emit("fea.tools", {})
    return {"installed": names}


def order(board: str) -> dict[str, Any] | None:
    """Con qué se pide a `firmware.install_tools` el compilador de esa placa. None si no la ejecutamos."""
    from .electronics.net import runs

    if not runs(board):
        return None
    core = arduino.core_of(board)
    if core == arduino.ESPRESSIF:
        return {"esp32": True, "chip": esp32.chip_of(board)}
    return {"stm32": True} if core == arduino.STM else {"pico": True} if core == arduino.PICO else {}


class Ahead:
    """Baja por adelantado. Cada cosa se intenta una vez por sesión: si falla o se cancela, ya la pedirá quien la use."""

    def __init__(self, rt: Runtime) -> None:
        self.rt, self.tried, self._lock = rt, set[str](), threading.Lock()
        self.closing = threading.Event()
        rt.closers.insert(0, self.closing.set)

    def begin(self) -> None:
        self.rt.hub.listen(self._changed)
        self._apart(self._basics)

    def _apart(self, fn: Any, *args: Any) -> None:
        def work() -> None:
            try:
                fn(*args)
            except Exception:
                log.exception("No se pudo bajar por adelantado")

        threading.Thread(target=work, name="a3d-adelanto", daemon=True).start()

    def _basics(self) -> None:
        no = self.rt.home / DECLINED
        if no.exists() or not missing(self.rt.home):
            return
        job = self.rt.bus.execute("basics.install", {"auto": True}, actor="system", confirmed=True).job
        if job and self.rt.jobs.wait(job.id).status == "cancelled" and not self.closing.is_set():
            no.parent.mkdir(parents=True, exist_ok=True)
            no.write_text("Cancelaste la descarga de los emuladores. Borra este archivo para que Agent3D la vuelva a intentar.\n", "utf-8")

    def _changed(self, event: Event) -> None:
        """Al cambiar el circuito, no al abrir un proyecto: mirar un ejemplo no baja nada."""
        if event.type == "document.patch" and "ext" in event.data.get("patch", {}):
            self._apart(self._boards)

    def _boards(self) -> None:
        from .electronics.schema import board_of, load

        with self.rt.bus.lock:
            data = load(self.rt.project.document)
            boards = {board_of(data, cid) for cid, c in data.components.items() if data.known[c.type]["kind"] == "board"}
        for board in sorted(boards):
            with self._lock:
                if board in self.tried:
                    continue
                self.tried.add(board)
            params = order(board)
            if params is not None and arduino.find(self.rt.home, arduino.core_of(board), board) is None:
                self.rt.bus.execute("firmware.install_tools", params, actor="system", confirmed=True)


def start(rt: Runtime) -> None:
    Ahead(rt).begin()
