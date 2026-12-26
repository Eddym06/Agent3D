"""Las dos bibliotecas de componentes: comparar, traer y mandar sobre copias de mentira en `tmp_path`.

Nunca se toca la biblioteca real: solo se leen componentes para hacer las copias."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import struct
import subprocess
from pathlib import Path

import pytest

from agent3d.core.errors import A3DError
from agent3d.core.runtime import REPO
from agent3d.plugins.electronics import sync

LIB = REPO / "backend/agent3d/plugins/electronics/library"
FRONT = REPO / "frontend/src/plugins/electronics/library"
MODELS = REPO / "modelos/componentes"


# --- Copias de mentira -------------------------------------------------------------------------------------------

def _copy_ours(root: Path, tipo: str) -> None:
    """Pone un componente real en la biblioteca de mentira `root`."""
    _, ident = sync.PIECES[tipo]
    (root / sync.LIBRARY / tipo).mkdir(parents=True, exist_ok=True)
    shutil.copy(LIB / tipo / "ficha.json", root / sync.LIBRARY / tipo / "ficha.json")
    if (LIB / tipo / "forma.forge").is_file():
        shutil.copy(LIB / tipo / "forma.forge", root / sync.LIBRARY / tipo / "forma.forge")
    if (FRONT / tipo / "modelo.glb").is_file():
        (root / sync.MODELS / tipo).mkdir(parents=True, exist_ok=True)
        shutil.copy(FRONT / tipo / "modelo.glb", root / sync.MODELS / tipo / "modelo.glb")
    source, target = MODELS / ident, root / "modelos/componentes" / ident
    target.mkdir(parents=True, exist_ok=True)
    for name in ("NOTAS.md", "modelo.mjs", "textura.py", "ficha.json"):
        if (source / name).is_file():
            shutil.copy(source / name, target / name)
    (target / "vistas.jpg").write_bytes(b"\xff\xd8\xff\xd9 vistas de prueba")


def _copy_theirs(theirs: Path, ours: Path, tipo: str, extras: dict | None = None) -> Path:
    """Pone la pieza correspondiente en el repositorio de mentira, como la tendría el compañero."""
    ficha = json.loads((ours / sync.LIBRARY / tipo / "ficha.json").read_text(encoding="utf-8"))
    pieza, ident = sync.PIECES[tipo]
    target = theirs / "componentes" / sync.CLASS_OF_KIND[ficha["kind"]] / pieza
    (target / "fuente").mkdir(parents=True, exist_ok=True)
    ours_model = ours / sync.MODELS / tipo / "modelo.glb"
    if ours_model.is_file():
        shutil.copy(ours_model, target / "modelo.glb")
    forma = ours / sync.LIBRARY / tipo / "forma.forge"
    if forma.is_file():
        shutil.copy(forma, target / "forma.forge")
    source = ours / "modelos/componentes" / ident
    destinos = {"NOTAS.md": "NOTAS.md", "modelo.mjs": "fuente/modelo.mjs", "textura.py": "fuente/textura.py", "ficha.json": "fuente/ficha.json"}
    for name, rel in destinos.items():
        if (source / name).is_file():
            shutil.copy(source / name, target / rel)
    if (source / "vistas.jpg").is_file():
        shutil.copy(source / "vistas.jpg", target / "vista.jpg")
    fields = {"manufacturer": "Acme", "mpn": "MPN-1", "aliases": [tipo], "license": "MIT", "author": "compa",
              "kicad": {"simbolo": tipo.upper()}, "contains": []}
    fields.update(extras or {})
    (target / "ficha.json").write_text(json.dumps({**ficha, **fields}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (target / "simulacion.json").write_text('{"corriente_mA": 10}\n', encoding="utf-8")
    return target


def _theirs_repo(base: Path) -> Path:
    theirs = base / "kicad-ai-components"
    (theirs / "tools").mkdir(parents=True)
    (theirs / "componentes").mkdir(parents=True)
    (theirs / "ORGANIZACION.md").write_text("# Organizacion\n", encoding="utf-8")
    (theirs / "tools/carpetas.py").write_text("# No se ejecuta nunca\n", encoding="utf-8")
    return theirs


def _equal(ours: Path, theirs: Path, tipo: str, extras: dict | None = None) -> None:
    _copy_ours(ours, tipo)
    _copy_theirs(theirs, ours, tipo, extras)


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _snapshot(root: Path) -> dict[str, str]:
    return {str(p.relative_to(root)): _digest(p) for p in sorted(root.rglob("*")) if p.is_file()}


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.delenv("AGENT3D_KICAD_COMPONENTS", raising=False)
    ours = tmp_path / "Agent3D"
    (ours / sync.LIBRARY).mkdir(parents=True)
    return ours, _theirs_repo(tmp_path)


# --- 1. Encontrar el otro repositorio -----------------------------------------------------------------------------

def test_find_beside_agent3d_and_one_level_inside_a_neighbour(tmp_path, monkeypatch):
    monkeypatch.delenv("AGENT3D_KICAD_COMPONENTS", raising=False)
    agent = tmp_path / "Agent3D"
    (agent / "backend/agent3d/plugins/electronics").mkdir(parents=True)
    assert sync.find(agent) is None

    theirs = _theirs_repo(tmp_path)
    assert sync.find(agent) == theirs.resolve()

    separada = tmp_path / "separada"
    (separada / "Agent3D/backend/agent3d/plugins/electronics").mkdir(parents=True)
    profunda = separada / "repos" / "kicad-ai-components"
    (profunda / "tools").mkdir(parents=True)
    (profunda / "componentes").mkdir()
    (profunda / "ORGANIZACION.md").write_text("x", encoding="utf-8")
    (profunda / "tools/carpetas.py").write_text("x", encoding="utf-8")
    assert sync.find(separada / "Agent3D") == profunda.resolve()


def test_find_uses_environment_variable_and_returns_none_if_it_is_wrong(tmp_path, monkeypatch):
    theirs = _theirs_repo(tmp_path)
    monkeypatch.setenv("AGENT3D_KICAD_COMPONENTS", str(theirs))
    assert sync.find(tmp_path) == theirs.resolve()
    vacio = tmp_path / "vacio" / "Agent3D"
    vacio.mkdir(parents=True)
    monkeypatch.setenv("AGENT3D_KICAD_COMPONENTS", str(tmp_path / "no-existe"))
    assert sync.find(vacio) is None


# --- 2. El plan ----------------------------------------------------------------------------------------------------

def test_equal_both_first_time_and_with_history(world):
    ours, theirs = world
    _equal(ours, theirs, "dht22")
    first = sync.plan(ours, theirs)
    assert first["counts"] == {"equal": 1, "bring": 0, "send": 0, "clash": 0, "waiting": 0}
    assert first["pieces"]["dht22"]["status"] == "equal"
    assert (ours / sync.STATE_PATH).is_file()
    assert sync.plan(ours, theirs)["pieces"]["dht22"]["status"] == "equal"
    state = json.loads((ours / sync.STATE_PATH).read_text(encoding="utf-8"))
    assert list(state["piezas"]) == ["dht22"] and "ficha.json" in state["piezas"]["dht22"]


def test_whitespace_key_order_and_crlf_do_not_count(world):
    ours, theirs = world
    _equal(ours, theirs, "dht22")
    piece = theirs / "componentes/sensores/dht22"
    ficha = json.loads((piece / "ficha.json").read_text(encoding="utf-8"))
    reordered = {k: ficha[k] for k in reversed(list(ficha))}
    (piece / "ficha.json").write_text(json.dumps(reordered, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    nota = (piece / "NOTAS.md").read_text(encoding="utf-8").replace("\n", "\r\n")
    (piece / "NOTAS.md").write_bytes(nota.encode("utf-8"))
    assert sync.plan(ours, theirs)["pieces"]["dht22"]["status"] == "equal"


def test_new_there_is_bring_and_bringing_reviews_it_first(world):
    ours, theirs = world
    _copy_ours(ours, "dht22")
    piece = _copy_theirs(theirs, ours, "dht22")
    # Nosotros aún no tenemos nada de dht22.
    (ours / sync.LIBRARY / "dht22").rename(ours / sync.LIBRARY / "fuera")
    shutil.rmtree(ours / sync.LIBRARY / "fuera")
    shutil.rmtree(ours / sync.MODELS / "dht22")
    shutil.rmtree(ours / "modelos/componentes/dht22")

    report = sync.plan(ours, theirs)
    assert report["pieces"]["dht22"]["status"] == "bring" and "modelo.glb" in report["pieces"]["dht22"]["files"]
    result = sync.bring(ours, theirs, ["dht22"])
    assert result["brought"] == ["dht22"] and not result["rejected"]
    assert (ours / sync.LIBRARY / "dht22/ficha.json").is_file()
    assert (ours / sync.MODELS / "dht22/modelo.glb").is_file()
    assert (ours / "modelos/componentes/dht22/vistas.jpg").is_file()
    assert (ours / "modelos/componentes/dht22/fuente").exists() is False
    ficha = json.loads((ours / sync.LIBRARY / "dht22/ficha.json").read_text(encoding="utf-8"))
    assert "manufacturer" not in ficha and "kicad" not in ficha
    assert sync.plan(ours, theirs)["pieces"]["dht22"]["status"] == "equal"

    # Si la de allí no cumple lo que pide componente.py, no se copia nada.
    (piece / "NOTAS.md").write_text("cambio\n", encoding="utf-8")
    ficha = json.loads((piece / "ficha.json").read_text(encoding="utf-8"))
    ficha["size"] = [999, 999, 999]
    (piece / "ficha.json").write_text(json.dumps(ficha), encoding="utf-8")
    antes = _snapshot(ours)
    bad = sync.bring(ours, theirs, ["dht22"])
    assert bad["brought"] == [] and "dht22" in bad["rejected"]
    assert "cuerpo mide" in bad["rejected"]["dht22"]
    assert _snapshot(ours) == antes


def test_new_here_is_send_with_required_fields_and_warnings(world):
    ours, theirs = world
    _copy_ours(ours, "dht22")
    assert sync.plan(ours, theirs)["pieces"]["dht22"]["status"] == "send"
    result = sync.send(ours, theirs, ["dht22"], "Ana")
    assert result["sent"] == ["dht22"] and not result["rejected"]
    assert any("Genérico" in w for w in result["warnings"]["dht22"])
    target = theirs / "componentes/sensores/dht22"
    for name in ("ficha.json", "modelo.glb", "forma.forge", "NOTAS.md", "vista.jpg", "fuente/modelo.mjs", "fuente/ficha.json"):
        assert (target / name).is_file(), name
    ficha = json.loads((target / "ficha.json").read_text(encoding="utf-8"))
    assert ficha["manufacturer"] == "Genérico" and ficha["mpn"] == ficha["name"]
    assert ficha["author"] == "Ana"
    assert set(sync.THEIRS_ONLY) <= set(ficha)
    assert not (target / "simulacion.json").exists()
    assert sync.plan(ours, theirs)["pieces"]["dht22"]["status"] == "equal"


def test_a_change_on_one_side_only_goes_the_right_way(world):
    ours, theirs = world
    _equal(ours, theirs, "dht22")
    assert sync.plan(ours, theirs)["pieces"]["dht22"]["status"] == "equal"
    piece = theirs / "componentes/sensores/dht22"
    (piece / "NOTAS.md").write_text("nota nueva de allí\n", encoding="utf-8")
    changed = sync.plan(ours, theirs)["pieces"]["dht22"]
    assert changed["status"] == "bring" and changed["files"] == ["NOTAS.md"]
    assert sync.bring(ours, theirs, ["dht22"])["brought"] == ["dht22"]
    assert (ours / "modelos/componentes/dht22/NOTAS.md").read_text(encoding="utf-8") == "nota nueva de allí\n"

    (ours / "modelos/componentes/dht22/modelo.mjs").write_text("// cambiado aqui\n", encoding="utf-8")
    changed = sync.plan(ours, theirs)["pieces"]["dht22"]
    assert changed["status"] == "send" and changed["files"] == ["fuente/modelo.mjs"]
    assert sync.send(ours, theirs, ["dht22"], "Ana")["sent"] == ["dht22"]
    assert (piece / "fuente/modelo.mjs").read_text(encoding="utf-8") == "// cambiado aqui\n"
    assert sync.plan(ours, theirs)["pieces"]["dht22"]["status"] == "equal"


def test_a_change_on_both_sides_is_a_clash(world):
    ours, theirs = world
    _equal(ours, theirs, "dht22")
    assert sync.plan(ours, theirs)["pieces"]["dht22"]["status"] == "equal"
    (theirs / "componentes/sensores/dht22/NOTAS.md").write_text("allí\n", encoding="utf-8")
    (ours / "modelos/componentes/dht22/NOTAS.md").write_text("aquí\n", encoding="utf-8")
    changed = sync.plan(ours, theirs)["pieces"]["dht22"]
    assert changed["status"] == "clash" and changed["files"] == ["NOTAS.md"]
    assert sync.bring(ours, theirs, None)["brought"] == []
    assert sync.send(ours, theirs, None, "Ana")["sent"] == []
    assert (theirs / "componentes/sensores/dht22/NOTAS.md").read_text(encoding="utf-8") == "allí\n"
    assert (ours / "modelos/componentes/dht22/NOTAS.md").read_text(encoding="utf-8") == "aquí\n"


def test_deleting_anything_is_a_clash_and_nothing_is_deleted(world):
    ours, theirs = world
    _equal(ours, theirs, "dht22")
    assert sync.plan(ours, theirs)["pieces"]["dht22"]["status"] == "equal"
    (theirs / "componentes/sensores/dht22/NOTAS.md").unlink()
    changed = sync.plan(ours, theirs)["pieces"]["dht22"]
    assert changed["status"] == "clash" and "se borró NOTAS.md allí" in changed["reason"]
    assert (ours / "modelos/componentes/dht22/NOTAS.md").is_file()
    assert sync.bring(ours, theirs, None)["brought"] == []
    assert (ours / "modelos/componentes/dht22/NOTAS.md").is_file()

    shutil.rmtree(theirs / "componentes/sensores/dht22")
    changed = sync.plan(ours, theirs)["pieces"]["dht22"]
    assert changed["status"] == "clash" and "se borró allí" in changed["reason"]
    assert (ours / "backend/agent3d/plugins/electronics/library/dht22/ficha.json").is_file()


def test_first_time_without_history_distinct_is_a_clash(world):
    ours, theirs = world
    _equal(ours, theirs, "dht22")
    piece = theirs / "componentes/sensores/dht22"
    (piece / "NOTAS.md").write_text("otra cosa\n", encoding="utf-8")
    changed = sync.plan(ours, theirs)["pieces"]["dht22"]
    assert changed["status"] == "clash" and "no hay historia" in changed["reason"]
    state = json.loads((ours / sync.STATE_PATH).read_text(encoding="utf-8")) if (ours / sync.STATE_PATH).is_file() else {"piezas": {}}
    assert "dht22" not in state["piezas"]
    assert sync.bring(ours, theirs, None)["brought"] == []


# --- 3. Esperas, fichas rotas y nombres cogidos ------------------------------------------------------------------

def _bare_piece(theirs: Path, clase: str, pieza: str, ficha: dict | None = None) -> Path:
    target = theirs / "componentes" / clase / pieza
    (target / "fuente").mkdir(parents=True)
    base = {"name": "Pieza", "kind": "sensor", "pins": {}, "figures": [], "size": [10, 10, 10], "about": "x" * 10}
    base.update(ficha or {})
    (target / "ficha.json").write_text(json.dumps(base), encoding="utf-8")
    (target / "modelo.glb").write_bytes(b"glTF" + b"\x00" * 12)
    return target


def test_unknown_kind_and_missing_or_broken_ficha_wait(world):
    ours, theirs = world
    _bare_piece(theirs, "chips", "un-chip", {"kind": "chip"})
    waiting = sync.plan(ours, theirs)["pieces"]["un_chip"]
    assert waiting["status"] == "waiting" and "chip" in waiting["reason"] and "no existe" in waiting["reason"]
    assert sync.bring(ours, theirs, ["un_chip"])["rejected"]["un_chip"]

    _bare_piece(theirs, "sensores", "sin-modelo")
    (theirs / "componentes/sensores/sin-modelo/modelo.glb").unlink()
    assert "falta modelo.glb" in sync.plan(ours, theirs)["pieces"]["sin_modelo"]["reason"]

    _bare_piece(theirs, "sensores", "sin-ficha")
    (theirs / "componentes/sensores/sin-ficha/ficha.json").unlink()
    assert "falta ficha.json" in sync.plan(ours, theirs)["pieces"]["sin_ficha"]["reason"]

    rota = _bare_piece(theirs, "sensores", "ficha-rota")
    (rota / "ficha.json").write_text("{no es json", encoding="utf-8")
    assert "no es JSON" in sync.plan(ours, theirs)["pieces"]["ficha_rota"]["reason"]
    (rota / "ficha.json").write_text("[1, 2, 3]", encoding="utf-8")
    assert "no es un objeto" in sync.plan(ours, theirs)["pieces"]["ficha_rota"]["reason"]
    (rota / "ficha.json").write_text(json.dumps({"name": "x"}), encoding="utf-8")
    assert "le falta" in sync.plan(ours, theirs)["pieces"]["ficha_rota"]["reason"]


def test_a_servo_sheet_that_breaks_the_schema_waits(world):
    ours, theirs = world
    ficha = json.loads((LIB / "servo_mg90s" / "ficha.json").read_text(encoding="utf-8"))
    ficha["pins"].pop("SIG")
    _bare_piece(theirs, "motores", "servo-mg90s", ficha)
    info = sync.plan(ours, theirs)["pieces"]["servo_mg90s"]
    assert info["status"] == "waiting" and "SIG" in info["reason"]


def test_malicious_content_is_rejected(world):
    ours, theirs = world
    extra = _bare_piece(theirs, "sensores", "con-extras")
    (extra / "run.sh").write_text("echo no\n", encoding="utf-8")
    info = sync.plan(ours, theirs)["pieces"]["con_extras"]
    assert info["status"] == "waiting" and "no toca" in info["reason"]
    assert sync.bring(ours, theirs, ["con_extras"])["rejected"]["con_extras"]

    ajeno = _bare_piece(theirs, "sensores", "fuente-ajena")
    (ajeno / "fuente/script.py").write_text("print('no')\n", encoding="utf-8")
    assert "no toca" in sync.plan(ours, theirs)["pieces"]["fuente_ajena"]["reason"]

    falso = _bare_piece(theirs, "sensores", "glb-falso")
    (falso / "modelo.glb").write_bytes(b"PK\x03\x04 no es glTF")
    assert "glTF" in sync.plan(ours, theirs)["pieces"]["glb_falso"]["reason"]

    gordo = _bare_piece(theirs, "sensores", "glb-gordo")
    (gordo / "modelo.glb").write_bytes(b"glTF" + b"\x00" * (901 * 1024))
    assert "900 kB" in sync.plan(ours, theirs)["pieces"]["glb_gordo"]["reason"]

    (theirs / "componentes/sensores/malo_raro").mkdir()
    with pytest.raises(A3DError) as error:
        sync.plan(ours, theirs)
    assert "no vale" in error.value.message


def test_symlinks_are_rejected_when_the_system_allows_them(world, tmp_path):
    ours, theirs = world
    _equal(ours, theirs, "dht22")
    assert sync.plan(ours, theirs)["pieces"]["dht22"]["status"] == "equal"
    piece = theirs / "componentes/sensores/dht22"
    fuera = tmp_path / "secreto.txt"
    fuera.write_text("no se lee\n", encoding="utf-8")
    (piece / "NOTAS.md").unlink()
    try:
        os.symlink(fuera, piece / "NOTAS.md")
    except (OSError, NotImplementedError):
        pytest.skip("El sistema no deja crear enlaces simbólicos")
    info = sync.plan(ours, theirs)["pieces"]["dht22"]
    assert info["status"] == "waiting" and "enlace simbólico" in info["reason"]
    (ours / "modelos/componentes/dht22/NOTAS.md").unlink()
    assert sync.bring(ours, theirs, ["dht22"])["rejected"]["dht22"]
    assert not (ours / "modelos/componentes/dht22/NOTAS.md").exists()


def test_a_name_already_taken_is_a_clash_not_an_overwrite(world):
    ours, theirs = world
    _equal(ours, theirs, "dht22")
    assert sync.plan(ours, theirs)["pieces"]["dht22"]["status"] == "equal"
    otro = _bare_piece(theirs, "placas", "dht22")
    (otro / "ficha.json").write_text(json.dumps({"name": "Otro", "kind": "board", "pins": {}, "figures": [], "size": [1, 1, 1]}), encoding="utf-8")
    info = sync.plan(ours, theirs)["pieces"]["dht22"]
    assert info["status"] == "clash" and "dos piezas" in info["reason"]

    # Un tipo nuevo de aquí que se queda con la pieza de otro tipo de la tabla.
    _copy_ours(ours, "battery_aa_1")
    ficha = json.loads((ours / sync.LIBRARY / "dht22/ficha.json").read_text(encoding="utf-8"))
    nuevo = ours / sync.LIBRARY / "portapilas_aa_1"
    nuevo.mkdir(parents=True)
    (nuevo / "ficha.json").write_text(json.dumps(ficha), encoding="utf-8")
    despues = sync.plan(ours, theirs)["pieces"]
    assert despues["battery_aa_1"]["status"] == "clash" and "comparten la pieza" in despues["battery_aa_1"]["reason"]
    assert despues["portapilas_aa_1"]["status"] == "clash"
    with pytest.raises(A3DError):
        sync.send(ours, theirs, ["portapilas_aa_1"], "Ana")


# --- 4. Copias atómicas, repetidas y de ida y vuelta ---------------------------------------------------------------

def test_copy_failing_halfway_leaves_no_half_piece(world, monkeypatch):
    ours, theirs = world
    _copy_ours(ours, "dht22")
    real = sync._store
    calls = {"n": 0}

    def fallo(path, data):
        calls["n"] += 1
        if calls["n"] == 2:
            raise OSError("disco lleno")
        real(path, data)

    monkeypatch.setattr(sync, "_store", fallo)
    result = sync.send(ours, theirs, ["dht22"], "Ana")
    assert result["sent"] == [] and "dht22" in result["rejected"]
    assert not (theirs / "componentes/sensores/dht22").exists()
    assert not list(theirs.rglob("*.sync-tmp"))

    # Al traer, si falla a mitad, lo que ya había se queda como estaba.
    monkeypatch.setattr(sync, "_store", real)
    _equal(ours, theirs, "dht22")
    assert sync.plan(ours, theirs)["pieces"]["dht22"]["status"] in ("equal", "clash")
    (theirs / "componentes/sensores/dht22/NOTAS.md").write_text("nueva\n", encoding="utf-8")
    antes = _digest(ours / "modelos/componentes/dht22/NOTAS.md")
    calls["n"] = 0
    monkeypatch.setattr(sync, "_store", fallo)
    bad = sync.bring(ours, theirs, ["dht22"])
    assert bad["brought"] == [] and "dht22" in bad["rejected"]
    assert _digest(ours / "modelos/componentes/dht22/NOTAS.md") == antes
    assert not list(ours.rglob("*.sync-tmp"))


def test_bringing_or_sending_twice_leaves_the_same(world):
    ours, theirs = world
    _copy_ours(ours, "dht22")
    _copy_theirs(theirs, ours, "dht22")
    (ours / sync.LIBRARY / "dht22").rename(ours / sync.LIBRARY / "tmp")
    shutil.rmtree(ours / sync.LIBRARY / "tmp")
    shutil.rmtree(ours / sync.MODELS / "dht22")
    shutil.rmtree(ours / "modelos/componentes/dht22")
    assert sync.bring(ours, theirs, ["dht22"])["brought"] == ["dht22"]
    despues = _snapshot(ours)
    second = sync.bring(ours, theirs, ["dht22"])
    assert second["brought"] == [] and second["already"] == ["dht22"]
    assert _snapshot(ours) == despues

    antes = _snapshot(theirs)
    (ours / "modelos/componentes/dht22/NOTAS.md").write_text("otra\n", encoding="utf-8")
    assert sync.send(ours, theirs, ["dht22"], "Ana")["sent"] == ["dht22"]
    tras = _snapshot(theirs)
    again = sync.send(ours, theirs, ["dht22"], "Ana")
    assert again["sent"] == [] and again["already"] == ["dht22"]
    assert _snapshot(theirs) == tras and tras != antes


def test_round_trip_keeps_manufacturer_kicad_and_simulacion(world):
    ours, theirs = world
    extras = {"manufacturer": "MicroSens", "mpn": "DHT-22-A", "kicad": {"simbolo": "DHT22", "huella": "DHT22:H"}}
    _equal(ours, theirs, "dht22", extras)
    assert sync.plan(ours, theirs)["pieces"]["dht22"]["status"] == "equal"

    ficha = json.loads((ours / sync.LIBRARY / "dht22/ficha.json").read_text(encoding="utf-8"))
    ficha["name"] = "Sensor DHT22 revisado"
    (ours / sync.LIBRARY / "dht22/ficha.json").write_text(json.dumps(ficha, ensure_ascii=False, indent=1), encoding="utf-8")
    assert sync.plan(ours, theirs)["pieces"]["dht22"]["status"] == "send"
    assert sync.send(ours, theirs, ["dht22"], "Ana")["sent"] == ["dht22"]
    target = theirs / "componentes/sensores/dht22"
    guardada = json.loads((target / "ficha.json").read_text(encoding="utf-8"))
    assert guardada["name"] == "Sensor DHT22 revisado"
    assert guardada["manufacturer"] == "MicroSens" and guardada["mpn"] == "DHT-22-A"
    assert guardada["kicad"] == {"simbolo": "DHT22", "huella": "DHT22:H"}
    assert guardada["author"] == "compa" and guardada["license"] == "MIT"
    assert (target / "simulacion.json").read_text(encoding="utf-8").strip() == '{"corriente_mA": 10}'

    (target / "NOTAS.md").write_text("nota de vuelta\n", encoding="utf-8")
    assert sync.bring(ours, theirs, ["dht22"])["brought"] == ["dht22"]
    nuestra = json.loads((ours / sync.LIBRARY / "dht22/ficha.json").read_text(encoding="utf-8"))
    assert "manufacturer" not in nuestra and "kicad" not in nuestra
    assert (target / "simulacion.json").is_file()
    assert sync.plan(ours, theirs)["pieces"]["dht22"]["status"] == "equal"


def test_send_refuses_without_vista_or_notas_and_says_what_is_missing(world):
    ours, theirs = world
    _copy_ours(ours, "dht22")
    (ours / "modelos/componentes/dht22/vistas.jpg").unlink()
    result = sync.send(ours, theirs, ["dht22"], "Ana")
    assert result["sent"] == [] and "vistas.jpg" in result["rejected"]["dht22"]
    assert not (theirs / "componentes/sensores/dht22").exists()

    _copy_ours(ours, "dht22")
    (ours / "modelos/componentes/dht22/NOTAS.md").unlink()
    result = sync.send(ours, theirs, ["dht22"], "Ana")
    assert result["sent"] == [] and "NOTAS.md" in result["rejected"]["dht22"]


def test_nothing_chosen_changes_nothing(world):
    ours, theirs = world
    _equal(ours, theirs, "dht22")
    assert sync.plan(ours, theirs)["pieces"]["dht22"]["status"] == "equal"
    antes_ours, antes_theirs = _snapshot(ours), _snapshot(theirs)
    assert sync.bring(ours, theirs, [])["brought"] == []
    assert sync.send(ours, theirs, [], "Ana")["sent"] == []
    assert _snapshot(ours) == antes_ours and _snapshot(theirs) == antes_theirs


def test_a_rotated_node_or_a_broken_glb_is_not_brought(world):
    ours, theirs = world
    _copy_ours(ours, "dht22")
    piece = _copy_theirs(theirs, ours, "dht22")
    (ours / sync.LIBRARY / "dht22").rename(ours / sync.LIBRARY / "tmp")
    shutil.rmtree(ours / sync.LIBRARY / "tmp")
    shutil.rmtree(ours / sync.MODELS / "dht22")
    shutil.rmtree(ours / "modelos/componentes/dht22")

    raw = (piece / "modelo.glb").read_bytes()
    length = struct.unpack_from("<I", raw, 12)[0]
    data = json.loads(raw[20 : 20 + length])
    node = next(n for n in data["nodes"] if "mesh" in n or n.get("children"))
    node["rotation"] = [0, 0, 0.3826834, 0.9238795]
    chunk = json.dumps(data).encode("utf-8")
    chunk += b" " * ((4 - len(chunk) % 4) % 4)
    resto = raw[20 + length :]
    nuevo = b"glTF" + struct.pack("<II", 2, 12 + 8 + len(chunk) + len(resto)) + struct.pack("<I", len(chunk)) + b"JSON" + chunk + resto
    (piece / "modelo.glb").write_bytes(nuevo)
    result = sync.bring(ours, theirs, ["dht22"])
    assert result["brought"] == [] and "girado" in result["rejected"]["dht22"]
    assert not (ours / sync.LIBRARY / "dht22").exists()

    (piece / "modelo.glb").write_bytes(b"glTF" + b"\x00" * 8)
    result = sync.bring(ours, theirs, ["dht22"])
    assert result["brought"] == [] and "no se puede leer" in result["rejected"]["dht22"]


def test_a_servo_brought_from_there_passes_the_whole_check(world):
    ours, theirs = world
    _copy_ours(ours, "servo_mg90s")
    _copy_theirs(theirs, ours, "servo_mg90s")
    shutil.rmtree(ours / sync.LIBRARY / "servo_mg90s")
    shutil.rmtree(ours / sync.MODELS / "servo_mg90s")
    shutil.rmtree(ours / "modelos/componentes/mg90s")
    assert sync.plan(ours, theirs)["pieces"]["servo_mg90s"]["status"] == "bring"
    result = sync.bring(ours, theirs, ["servo-mg90s"])  # También vale el nombre de allí
    assert result["brought"] == ["servo_mg90s"], result
    assert sync.plan(ours, theirs)["pieces"]["servo_mg90s"]["status"] == "equal"


def test_a_piece_missing_its_model_here_waits(world):
    ours, theirs = world
    _copy_ours(ours, "dht22")
    _copy_theirs(theirs, ours, "dht22")
    shutil.rmtree(ours / sync.MODELS / "dht22")
    info = sync.plan(ours, theirs)["pieces"]["dht22"]
    assert info["status"] == "waiting" and "aquí falta modelo.glb" in info["reason"]


def test_the_command_line_only_counts_the_plan_and_exits_one_on_clash(world, monkeypatch, capsys):
    import importlib.util
    import sys

    spec = importlib.util.spec_from_file_location("sincronizar_de_prueba", REPO / "scripts/sincronizar.py")
    cli = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = cli
    spec.loader.exec_module(cli)
    ours, theirs = world
    monkeypatch.setattr(cli, "ROOT", ours)
    _equal(ours, theirs, "dht22")
    monkeypatch.setattr(sys, "argv", ["sincronizar.py", "--con", str(theirs), "--json"])
    assert cli.main() == 0
    output = json.loads(capsys.readouterr().out)
    assert output["counts"]["equal"] == 1

    (theirs / "componentes/sensores/dht22/NOTAS.md").write_text("otra\n", encoding="utf-8")
    (ours / "modelos/componentes/dht22/NOTAS.md").write_text("mía\n", encoding="utf-8")
    assert cli.main() == 1
    capsys.readouterr()


def test_componente_py_still_says_cumple_in_process(capsys, monkeypatch):
    """El guion sigue haciendo lo mismo; se comprueba en proceso porque lanzar Python está limitado aquí."""
    import runpy
    import sys

    script = str(REPO / "scripts/componente.py")
    monkeypatch.setattr(sys, "argv", [script, "dht22"])
    with pytest.raises(SystemExit) as error:
        runpy.run_path(script, run_name="__main__")
    assert error.value.code == 0
    assert "CUMPLE" in capsys.readouterr().out


def test_the_command_line_brings_and_sends(world, monkeypatch, capsys):
    import importlib.util
    import sys

    spec = importlib.util.spec_from_file_location("sincronizar_de_prueba_2", REPO / "scripts/sincronizar.py")
    cli = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = cli
    spec.loader.exec_module(cli)
    ours, theirs = world
    monkeypatch.setattr(cli, "ROOT", ours)
    _copy_ours(ours, "dht22")
    monkeypatch.setattr(sys, "argv", ["sincronizar.py", "--mandar", str(theirs), "--autor", "Ana"])
    assert cli.main() == 0
    text = capsys.readouterr().out
    assert "Mandadas: dht22" in text and "Genérico" in text
    assert (theirs / "componentes/sensores/dht22/ficha.json").is_file()

    (theirs / "componentes/sensores/dht22/NOTAS.md").write_text("de allí\n", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["sincronizar.py", "--con", str(theirs), "--traer"])
    assert cli.main() == 0
    assert "Traídas: dht22" in capsys.readouterr().out
    assert (ours / "modelos/componentes/dht22/NOTAS.md").read_text(encoding="utf-8") == "de allí\n"


def test_a_missing_sheet_is_not_a_difference(world):
    """Git no guarda vistas.jpg aquí: en una copia recién bajada falta, y eso no es un choque."""
    ours, theirs = world
    _copy_ours(ours, "dht22")
    sync.send(ours, theirs, ["dht22"], "alguien")
    (ours / "modelos/componentes/dht22/vistas.jpg").unlink()
    assert sync.plan(ours, theirs)["pieces"]["dht22"]["status"] == "equal"
    card = ours / "backend/agent3d/plugins/electronics/library/dht22/ficha.json"
    data = json.loads(card.read_text(encoding="utf-8"))
    card.write_text(json.dumps({**data, "about": data["about"] + " Mejor."}, ensure_ascii=False), encoding="utf-8")
    assert sync.send(ours, theirs, ["dht22"], "alguien")["sent"] == ["dht22"]


def test_a_proposal_is_not_remembered_until_it_lands(world, tmp_path):
    ours, theirs = world
    _copy_ours(ours, "dht22")
    copy = tmp_path / "propuesta"
    shutil.copytree(theirs, copy)
    assert "dht22" in sync.send(ours, copy, ["dht22"], "alguien", remember=False)["sent"]
    assert sync.plan(ours, theirs)["pieces"]["dht22"]["status"] == "send"  # Sigue pendiente, no «se borró allí»


def test_at_start_brings_what_is_new_and_never_stops_the_app(world, monkeypatch):
    ours, theirs = world
    _copy_ours(ours, "dht22")
    monkeypatch.setenv("AGENT3D_KICAD_COMPONENTS", str(theirs))
    assert "por mandar" in sync.at_start(ours)
    (ours / sync.STATE_PATH).write_text("roto", encoding="utf-8")
    assert "sin sincronizar" in sync.at_start(ours)
    monkeypatch.setenv("AGENT3D_SYNC", "0")
    assert sync.at_start(ours) is None


def test_at_start_pulls_only_a_clean_main(world, tmp_path, monkeypatch):
    ours, theirs = world
    _copy_ours(ours, "dht22")

    def git(*args, where=theirs):
        subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@x", *args], cwd=where, check=True, capture_output=True)

    (theirs / "componentes/.gitkeep").unlink(missing_ok=True)
    piece = _copy_theirs(theirs, ours, "dht22")
    git("init", "-q", "-b", "main")
    git("add", "-A")
    git("commit", "-q", "-m", "uno")
    remote, other = tmp_path / "remoto.git", tmp_path / "otra"
    git("clone", "-q", "--bare", str(theirs), str(remote))
    git("remote", "add", "origin", str(remote))
    git("fetch", "-q")
    git("branch", "-q", "-u", "origin/main")
    git("clone", "-q", str(remote), str(other))
    _copy_ours(ours, "light_ldr")
    _copy_theirs(other, ours, "light_ldr")  # El compañero sube una pieza nueva
    for folder in (sync.LIBRARY / "light_ldr", sync.MODELS / "light_ldr", Path("modelos/componentes/light-ldr")):
        shutil.rmtree(ours / folder)
    git("add", "-A", where=other)
    git("commit", "-q", "-m", "dos", where=other)
    git("push", "-q", where=other)
    monkeypatch.setenv("AGENT3D_KICAD_COMPONENTS", str(theirs))

    (piece / "NOTAS.md").write_text("a medias\n", encoding="utf-8")
    assert "cambios sin guardar" in sync.at_start(ours) and not (ours / sync.LIBRARY / "light_ldr").exists()
    assert (piece / "NOTAS.md").read_text(encoding="utf-8") == "a medias\n"
    git("checkout", "-q", "--", ".")
    git("switch", "-q", "-c", "suya")
    assert "no está en main" in sync.at_start(ours)
    git("switch", "-q", "main")
    assert "traídos light_ldr" in sync.at_start(ours)
    git("remote", "set-url", "origin", str(tmp_path / "no-existe"))
    assert "no se pudo bajar" in sync.at_start(ours)
