"""Un diseño con varios fallos los dice todos de una vez, y no inventa los que solo vienen de otro."""

import pytest

from agent3d.core.errors import A3DError
from agent3d.plugins.forge import engine

BOX = "  b = add box [40, 30, 10] mm at [0, 0, 0]\n"


def lines(source: str) -> list[int]:
    with pytest.raises(A3DError) as caught:
        engine.make("forgedown 1\n" + source)
    lines.error = caught.value
    return [x["line"] for x in caught.value.details["lines"]]


def test_independent_failures_come_together():
    assert lines('part "P" {\n' + BOX + "  r = chamfer 12 mm edges b.top\n  h = hole M99 on b.top\n  c = cut cylinder d 5 mm h 20 mm at [ancho, 0, 0]\n  k = hole M4 on b.top at [60, 0] mm\n}") == [4, 5, 6, 7]
    assert "Línea 4: El mayor que sale es" in lines.error.hint and "Línea 5: " in lines.error.hint


def test_what_depends_on_a_failure_is_not_blamed():
    # `ancho` falla; el paso que lo usa, el que usa ese paso y el taladro en un material que no llegó a ponerse no son fallos propios
    assert lines('part "P" {\n' + BOX + "  let ancho = 5 mm + 3 deg\n  a = add box [ancho, 10 mm, 5 mm] at [50, 0, 0] mm\n  h = hole M4 on a.top\n"
                 "  g = cut cylinder d 5 mm h 20 mm at [50, 0, 0] mm\n  w = hole M99 on b.top\n}") == [4, 8]


def test_every_broken_piece_is_named():
    piece = '  piece {0} "{0}" {{\n    b = add box [10, 10, 10] mm at [0, 0, 0]\n    r = round {1} mm edges b.top\n  }}\n'
    assert lines('assembly "X" {\n' + piece.format("uno", 9) + piece.format("dos", 1) + piece.format("tres", 8) + "}") == [5, 13]
    assert "«uno»" in lines.error.message and "«tres»" in lines.error.message
