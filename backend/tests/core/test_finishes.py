"""El acabado de una pieza: solo aspecto, igual en el servidor que en la interfaz, y sin tocar lo que ya se veía."""

from __future__ import annotations

import json
from typing import get_args

import numpy as np
import pytest

from agent3d.contracts import FINISHES as SHARED
from agent3d.core.errors import A3DError
from agent3d.core.finishes import FINISHES, look_of, table
from agent3d.core.materials import CATALOG
from agent3d.core.models import Camera, Finish, Part, SectionPlane
from agent3d.plugins.agent.render import render
from agent3d.plugins.phone.model import gather, glb, usdz

CLOSE = Camera(position=(0, -120, 40), target=(0, 0, 10))


def test_every_finish_has_its_look_and_the_interface_reads_the_same_table():
    assert set(FINISHES) == set(get_args(Finish))
    assert json.loads(SHARED.read_text("utf-8")) == table(), "ejecuta: agent3d contracts"


def test_without_a_finish_a_part_looks_like_its_material():
    part, steel = Part(id="p", name="x", geometry="g"), CATALOG["steel"]
    assert look_of(part, steel) == (steel.color, steel.roughness, steel.metalness, 1.0)
    assert look_of(part, None) == ("#9aa3ab", 0.5, 0.0, 1.0)
    part.finish = "matte"
    assert look_of(part, steel) == (steel.color, 0.95, steel.metalness, 1.0), "un acero mate sigue siendo metal"
    part.finish, part.color = "translucent", "#ff0000"
    assert look_of(part, steel) == ("#ff0000", 0.12, 0.0, 0.4)


@pytest.fixture
def ball(rt, run):
    """Una pieza sola, y cómo se ve con cada acabado."""
    pid = run("forge.create", source='forgedown 1\npart "Bola" {\n  material abs\n  color "#3070c0"\n  c = add sphere 40 mm at [0, 0, 10] mm\n}')["part"]

    def picture(finish, **more):
        rt.edit("Acabado", lambda doc: setattr(doc.parts[pid], "finish", finish))
        try:
            return render(rt.project.document, rt.project.geometry, CLOSE, 240, 180, set(), **more).astype(int)
        except A3DError:
            pytest.skip("Aquí no hay OpenGL")
    return picture


def test_each_finish_shows_in_the_captures(ball):
    plain, seen = ball(None), {k: ball(k) for k in FINISHES}
    for i, a in enumerate(seen):
        for b in list(seen)[i + 1:]:
            assert np.abs(seen[a] - seen[b]).max() > 8, f"{a} y {b} se ven igual"
    centre = lambda im: im[80:100, 110:130].mean(axis=(0, 1))  # noqa: E731
    back = plain[5, 5]
    assert np.abs(centre(seen["translucent"]) - back).sum() < np.abs(centre(plain) - back).sum() * 0.7, "deja ver el fondo"
    assert np.ptp(seen["mirror"].sum(-1)) > np.ptp(seen["matte"].sum(-1)), "el espejo tiene más contraste que el mate"


def test_a_cut_looks_solid_whatever_the_finish(ball):
    cut = SectionPlane(enabled=True, normal=(0, -1, 0), offset=0)
    assert np.array_equal(ball(None, section=cut), ball("translucent", section=cut))


def test_the_phone_model_carries_it(rt, run, ball):
    ball("translucent")
    scene = gather(rt.project.document, rt.project.geometry)
    assert b'"alphaMode":"BLEND"' in glb(scene) and b"inputs:opacity = 0.4" in usdz(scene)
    ball(None)
    scene = gather(rt.project.document, rt.project.geometry)
    assert b"alphaMode" not in glb(scene) and b"inputs:opacity" not in usdz(scene)


def test_it_never_changes_mass_and_survives_saving(rt, run, ball, tmp_path):
    ball(None)
    before = run("parts.inspect")["total"]["mass"]
    ball("mirror")
    assert run("parts.inspect")["total"]["mass"] == before
    rt.project.save(tmp_path / "home" / "x.a3d")
    run("project.open", path=str(tmp_path / "home" / "x.a3d"), discard=True)
    assert [p.finish for p in rt.project.document.parts.values()] == ["mirror"]


def test_an_old_project_opens_without_finishes_and_gains_the_new_materials(prensa):
    doc = prensa.project.document
    assert all(p.finish is None for p in doc.parts.values())
    assert set(CATALOG) <= set(doc.materials)
