"""Compila `backend/tests/electronics/NOMBRE.ino` para Uno y guarda su `.uno.hex`. Se ejecuta desde la raíz."""
import base64
import json
import pathlib
import sys
import tempfile

sys.path.insert(0, "backend")
from agent3d.core.runtime import Runtime
from agent3d.plugins.firmware import build

name = sys.argv[1]
here = pathlib.Path("backend/tests/electronics")
app = Runtime(pathlib.Path(tempfile.mkdtemp()))
r = app.bus.execute("electronics.apply", {"components": {"uno": {"type": "arduino_uno"}}, "programs": {"uno": {"files": {"main.ino": (here / f"{name}.ino").read_text("utf-8")}}}})
assert r.ok, r.error
r = app.bus.execute("firmware.compile", {"component": "uno"})
info = app.jobs.wait(r.job.id, 600)
assert info.status == "done", info.error
rep = json.loads(app.project.results[build.key("uno")])
assert rep["ok"], rep["errors"]
(here / f"{name}.uno.hex").write_bytes(base64.b64decode(rep["hex"]))
print("compilado", len(rep["hex"]))
app.close()
