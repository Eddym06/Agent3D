"""El dibujo de la placa lo hace KiCad: se comprueba que cada pieza trae su nombre y su sitio, y que sin KiCad no pasa nada."""

from __future__ import annotations

import json
import struct

import pytest

from agent3d.core.runtime import Runtime
from agent3d.plugins.electronics import looks
from agent3d.plugins.electronics.schema import load

PCB = '''(kicad_pcb (version 20241229) (general (thickness 1.6)) (layers (0 "F.Cu" signal) (2 "B.Cu" signal) (25 "Edge.Cuts" user)) (net 0 "") (net 1 "a") (net 2 "b")
%s(footprint "LED_THT:LED_D5.0mm" (layer "F.Cu") (at 110 105) (uuid "aaa") (attr through_hole) (property "Reference" "D1") (property "Value" "LED")
  (pad "1" thru_hole rect (at 0 0) (size 1.8 1.8) (drill 0.9) (layers "*.Cu") (net 1 "a")) (pad "2" thru_hole circle (at 2.54 0) (size 1.8 1.8) (drill 0.9) (layers "*.Cu") (net 2 "b"))
  (model "${KICAD9_3DMODEL_DIR}/LED_THT.3dshapes/LED_D5.0mm.step" (offset (xyz 0 0 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0)))))
'''
EDGE = '(gr_rect (start 100 90) (end 140 110) (stroke (width 0.05) (type solid)) (fill no) (layer "Edge.Cuts"))\n'


@pytest.mark.parametrize("edge", [EDGE, ""])
def test_kicad_draws_each_piece_where_it_is(tmp_path, edge):
    if looks.cli() is None:
        pytest.skip("KiCad no está instalado")
    folder = tmp_path / "home" / "mia"
    folder.mkdir()
    path = folder / "placa.kicad_pcb"
    path.write_text(PCB % edge, encoding="utf-8")
    rt = Runtime(tmp_path / "home")
    assert rt.bus.execute("electronics.import_board", {"path": str(path)}).ok
    data = load(rt.project.document)
    done = rt.bus.execute("electronics.board_look", {"sha256": data.board["sha256"]})
    raw = (rt.home / looks.FOLDER / done.result["file"].rsplit("/", 1)[1]).read_bytes()
    nodes = json.loads(raw[20:20 + struct.unpack("<I", raw[12:16])[0]])["nodes"]
    at = next(n for n in nodes if n.get("name") == "D1")["translation"]
    x, y, _ = data.components["D1"].pose.position
    assert at[0] * 1000 == pytest.approx(x, abs=0.01) and -at[2] * 1000 == pytest.approx(y, abs=0.01)
    assert [f.name for f in folder.iterdir()] == ["placa.kicad_pcb"]  # KiCad no deja nada en la carpeta del dueño


def test_without_kicad_there_is_no_drawing(tmp_path, monkeypatch):
    monkeypatch.setattr(looks, "cli", lambda: None)
    looks.remember(tmp_path, tmp_path / "x.kicad_pcb", "0" * 64, [0, 0], 1)
    assert looks.draw(tmp_path, "0" * 64) is None


def test_old_boards_find_their_models(tmp_path):
    """KiCad cambia el nombre de esa carpeta en cada versión, y las placas de internet traen el de la suya."""
    program = tmp_path / "bin/kicad-cli"
    (tmp_path / "share/kicad/3dmodels").mkdir(parents=True)
    (tmp_path / "share/kicad/3dmodels/a,1.step").touch()
    here = (tmp_path / "share/kicad/3dmodels").as_posix()
    text = '(model "${KICAD6_3DMODEL_DIR}/a,1.wrl") (model ${KISYS3DMOD}/b.wrl) (model "${MIO}/c.step")'
    assert looks._models(text, program) == f'(model "{here}/a,1.step") (model {here}/b.wrl) (model "${{MIO}}/c.step")'
    assert looks._models(text, tmp_path / "otro/bin/kicad-cli") == text
