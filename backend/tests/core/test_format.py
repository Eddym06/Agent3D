"""El formato .a3d entre versiones: lo viejo se abre siempre, y lo nuevo dice que hay que actualizar."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from agent3d import contracts
from agent3d.core.models import SCHEMA_VERSION, Manifest, Model

OLD = Path(__file__).parents[1] / "data" / "formatos"


def rewritten(source: Path, target: Path, change) -> Path:
    """Copia de un proyecto con su manifest.json cambiado."""
    with zipfile.ZipFile(source) as src, zipfile.ZipFile(target, "w") as dst:
        for item in src.namelist():
            data = src.read(item)
            if item == "manifest.json":
                manifest = json.loads(data)
                change(manifest)
                data = json.dumps(manifest).encode()
            dst.writestr(item, data)
    return target


@pytest.mark.parametrize("number", range(1, SCHEMA_VERSION))
def test_every_past_format_opens_and_is_saved_as_the_current_one(rt, run, number):
    """Si falta el archivo: guarda un proyecto pequeño, que use lo último de ese formato, con el Agent3D de antes de subir el número."""
    run("project.open", path=str(OLD / f"v{number}.a3d"))
    before = rt.project.document.model_dump()
    assert before["parts"] and before["joints"]
    saved = rt.home / "proyectos" / "hoy.a3d"
    rt.project.save(saved)
    with zipfile.ZipFile(saved) as z:
        assert json.loads(z.read("manifest.json"))["version"] == SCHEMA_VERSION
    run("project.open", path=str(saved), discard=True)
    after = rt.project.document.model_dump()
    assert {k: after[k] for k in ("parts", "joints", "couplings", "steps")} == {k: before[k] for k in ("parts", "joints", "couplings", "steps")}


def test_the_last_of_format_one_keeps_its_spring_and_its_finish(rt, run):
    run("project.open", path=str(OLD / "v1.a3d"))
    doc = rt.project.document
    assert doc.joints["j_jaw"].spring.stiffness == 0.5 and doc.parts["p_spindle"].finish == "mirror"


def test_a_field_from_the_future_asks_to_update_and_a_wrong_one_does_not(rt, prensa_file):
    """Lo que pasaba sin subir el número: el proyecto estaba bien y se decía que no cumplía el formato."""

    def grow(m):
        m["document"]["parts"]["p_base"]["aroma"] = None

    def spoil(m):
        grow(m)
        m["document"]["parts"]["p_base"]["visible"] = "quizá"

    for name, change, code in (("nuevo", grow, "a3d_newer"), ("roto", spoil, "a3d_invalid")):
        file = rewritten(prensa_file, rt.home / "proyectos" / f"{name}.a3d", change)
        error = rt.bus.execute("project.open", {"path": file.name}).error
        assert error["code"] == code and error["details"][0]["at"].startswith("document.parts.p_base")
    assert rt.project.document.parts == {}


def test_changing_what_is_saved_without_a_new_number_is_refused(monkeypatch, tmp_path, capsys):
    now = contracts.fingerprint()
    assert contracts.formats({"2": "otra"}, 3, now) == {"2": "otra", "3": now}
    assert contracts.formats({"3": now}, 3, now) == {"3": now}
    assert contracts.formats({"3": "otra"}, 3, now) is None

    folder = tmp_path / "contracts"
    folder.mkdir()
    (folder / contracts.FORMATS).write_text(json.dumps({str(SCHEMA_VERSION): "otra"}), "utf-8")
    monkeypatch.setattr(contracts, "REPO", tmp_path)
    for check in (True, False):
        assert contracts.write_contracts(check=check) == 1 and "SCHEMA_VERSION" in capsys.readouterr().err
    assert [f.name for f in folder.iterdir()] == [contracts.FORMATS], "no escribe nada hasta que se suba el número"


def test_the_fingerprint_sees_fields_and_limits_but_not_texts():
    def made(text: str = "a", **fields) -> str:
        return contracts.fingerprint(type("M", (Model,), {"__doc__": text, "__annotations__": fields}))

    same = made(title=str, size=int)
    assert made("otro texto", title=str, size=int) == same
    assert made(title=str) != same and made(title=str, size=float) != same and made(name=str, size=int) != same
    assert contracts.fingerprint() == contracts.fingerprint(Manifest)
