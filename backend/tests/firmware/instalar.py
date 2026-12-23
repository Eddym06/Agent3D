"""Instala el compilador de verdad con firmware.install_tools, como lo haría la interfaz, y dice cuánto pesa y tarda.

    python tests/firmware/instalar.py <carpeta>      # deja allí entorno.sh, para que las pruebas usen esa instalación

No es una prueba de pytest porque descarga unos 90 MB. La usa el CI de Windows.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

from agent3d.core.runtime import Runtime
from agent3d.plugins.firmware import arduino


def main() -> None:
    rt = Runtime(Path(sys.argv[1]))
    before = arduino.candidates(rt.home)
    print("Antes:", [(t.origin, str(t.exe)) for t in before])
    weigh, clean = lambda folder: sum(f.stat().st_size for f in Path(folder).rglob("*") if f.is_file()) >> 20, arduino.shutil.rmtree  # noqa: E731

    def told(folder, **options):  # La carpeta de descargas se borra al acabar: se pesa justo antes.
        print(f"Descargado, además de arduino-cli: {weigh(folder)} MB")
        clean(folder, **options)

    arduino.shutil.rmtree = told
    began = time.time()
    info = rt.jobs.wait(rt.bus.execute("firmware.install_tools", {}).job.id, 1200)
    assert info.status == "done", info.error
    own = arduino._own(rt.home)
    root = arduino.folder(rt.home)
    print(f"Instalado en {time.time() - began:.0f} s; {weigh(root)} MB en disco;", rt.bus.execute("firmware.tools").result)
    assert own.exe.is_file(), "se usó otro arduino-cli en vez de instalar el de Agent3D"
    lines = [f"export AGENT3D_ARDUINO_CLI='{own.exe.as_posix()}'", *(f"export {k}='{Path(v).as_posix() if k != 'ARDUINO_UPDATER_ENABLE_NOTIFICATION' else v}'" for k, v in own.env.items())]
    (rt.home / "entorno.sh").write_text("\n".join(lines) + "\n", "utf-8", newline="\n")
    rt.close()


if __name__ == "__main__":
    main()
