"""Lo no guardado sobrevive a un cierre de golpe, y nada de la persona se pisa."""

import subprocess
import sys
import time

import pytest

from agent3d.core import rescue
from agent3d.core.runtime import Runtime

BOX = 'forgedown 1\npart "Base" {\n  a = add box [20, 20, 5] mm at [0, 0, 0]\n}'


def until(what, seconds=20.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if out := what():
            return out
        time.sleep(0.05)
    raise AssertionError("no llegó a tiempo")


def die(rt):
    """Como si se cortara la luz: ni copia final ni limpieza, y el sistema suelta la llave."""
    rt.rescue._stop.set()
    rt.rescue._thread.join()
    rt.rescue._thread = None
    rt.rescue._key.close()


def do(rt, name, /, actor="human", **params):
    out = rt.bus.execute(name, params, actor=actor)
    assert out.ok, out.error
    return out.result


def test_work_survives_a_crash(tmp_path, monkeypatch):
    monkeypatch.setattr(rescue, "QUIET", 0.0)
    first = Runtime(tmp_path)
    first.rescue.start()
    do(first, "forge.create", source=BOX)
    saved = do(first, "project.save")["path"]
    before = open(saved, "rb").read()
    do(first, "forge.create", source=BOX.replace("Base", "Tapa"))
    until(lambda: first.rescue.mine and (first.rescue.mine / "ficha.json").is_file())
    # Otro Agent3D abierto a la vez no se la queda: la primera sigue viva.
    other = Runtime(tmp_path)
    assert do(other, "project.recover") == {"copies": []} and "recoverable" not in do(other, "project.get_state")
    other.close()
    die(first)

    second = Runtime(tmp_path)
    second.rescue.start()
    [lost] = do(second, "project.get_state", actor="agent")["recoverable"]["copies"]
    assert (lost["parts"], lost["original"]) == (2, saved)
    do(second, "project.rename", name="Otra cosa")
    assert second.bus.execute("project.recover", {"id": lost["id"]}).error["code"] == "unsaved_changes"
    assert do(second, "project.recover", id=lost["id"], discard=True)["copies"] == []
    p = second.project
    assert sorted(x.name for x in p.document.parts.values()) == ["Base", "Tapa"] and p.dirty and p.path is None
    # Guardar no pisa el archivo de la persona, ni aun recuperado de él.
    assert second.bus.execute("project.save").error["code"] == "file_exists" and open(saved, "rb").read() == before
    die(second)  # Se vuelve a ir la luz recién recuperado

    third = Runtime(tmp_path)
    third.rescue.start()
    [again] = do(third, "project.recover")["copies"]
    assert do(third, "project.recover", id=again["id"], drop=True) == {"copies": []}
    assert third.bus.execute("project.recover", {"id": again["id"]}).error["code"] == "recovery_not_found"
    third.close()


def test_saving_and_closing_leave_the_right_thing(tmp_path, monkeypatch):
    monkeypatch.setattr(rescue, "QUIET", 0.0)
    rt = Runtime(tmp_path)
    rt.rescue.start()
    do(rt, "forge.create", source=BOX)
    until(lambda: rt.rescue.mine and (rt.rescue.mine / "ficha.json").is_file())
    do(rt, "project.save")
    until(lambda: not (rt.rescue.mine / "proyecto.a3d").is_file())
    rt.close()
    assert list((tmp_path / "cache" / "recuperar").iterdir()) == [], "guardado: no hay nada que recuperar"
    monkeypatch.setattr(rescue, "QUIET", 999)
    rt = Runtime(tmp_path)
    rt.rescue.start()
    do(rt, "forge.create", source=BOX)
    rt.close()  # Cerrado con cambios, antes de que tocara copiar
    rt = Runtime(tmp_path)
    [lost] = do(rt, "project.recover")["copies"]
    (tmp_path / "cache" / "recuperar" / lost["id"] / "proyecto.a3d").write_bytes(b"PK a medias")
    assert rt.bus.execute("project.recover", {"id": lost["id"]}).error["code"] == "a3d_corrupt"
    rt.close()


def test_the_key_is_released_when_the_process_dies(tmp_path):
    folder = tmp_path / "r_1"
    code = f"import sys; from pathlib import Path; from agent3d.core import rescue; f = (Path({str(tmp_path)!r}) / 'r_1' / 'llave').open('w+b'); f.write(b'0'); f.flush(); f.seek(0); assert rescue._lock(f); print('ya', flush=True); sys.stdin.read()"
    folder.mkdir()
    child = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, stdin=subprocess.PIPE)
    try:
        assert child.stdout.readline().strip() == b"ya" and not rescue._free(folder)
    finally:
        child.kill()
        child.wait()
    until(lambda: rescue._free(folder))


@pytest.mark.parametrize("ext", [{}, {"nota": {"x": 1}}])
def test_an_empty_project_is_not_worth_a_copy(rt, ext):
    rt.edit("x", lambda d: d.ext.update(ext) or setattr(d, "name", "Vacío"))
    rt.rescue.copy()
    assert (rt.rescue.mine is not None) == bool(ext)
    if rt.rescue._key:
        rt.rescue._key.close()


def test_saving_drops_the_copy_at_once(tmp_path, monkeypatch):
    """Copiar un proyecto grande cuesta y se espacia; quitar la copia de lo ya guardado, no: si se cerrara antes, ofrecería recuperar lo mismo."""
    monkeypatch.setattr(rescue, "QUIET", 0.0)
    monkeypatch.setattr(rescue, "SHARE", 1_000_000)
    rt = Runtime(tmp_path)
    rt.rescue.start()
    do(rt, "forge.create", source=BOX)
    until(lambda: rt.rescue.mine and (rt.rescue.mine / "ficha.json").is_file())
    do(rt, "project.save")
    until(lambda: not (rt.rescue.mine / "proyecto.a3d").is_file(), 6)
    rt.close()
