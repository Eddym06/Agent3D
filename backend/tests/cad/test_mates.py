"""De restricciones a juntas, con ensambles inventados: no hace falta SolidWorks."""

import numpy as np
import pytest

from agent3d.core.materials import family, recognise
from agent3d.plugins.cad.mates import (
    ANGLE,
    COINCIDENT,
    CONCENTRIC,
    DISTANCE,
    GEAR,
    HINGE,
    LOCK,
    PARALLEL,
    solve,
)

X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)


def part(name, at=(0, 0, 0), fixed=False, **more):
    m = np.eye(4)
    m[:3, 3] = at
    return {"name": name, "matrix": m.tolist(), "fixed": fixed, "flexible": False, "assembly": False, "config": "Default", **more}


def end(component, kind, point, direction, sketch=False):
    return {"component": component, "kind": kind, "point": list(point), "dir": list(direction), "radius": 0, "sketch": sketch}


def mate(kind, *ends, span=(0, 0), name=None, inside=None, **more):
    return {"name": name or f"m{kind}", "type": kind, "suppressed": False, "span": list(span), "inside": inside, "entities": list(ends), **more}


def moving(out):
    return [j for j in out["joints"] if j["type"] != "fixed"]


def ab(*mates, at=(0, 0, 0)):
    return solve({"components": [part("a-1", fixed=True), part("b-1", at)], "mates": list(mates)})


def plane(point, d):
    return [end(c, "plane", point, d) for c in ("a-1", "b-1")]


def axis(point, d):
    return [end(c, "cylinder", point, d) for c in ("a-1", "b-1")]


@pytest.mark.parametrize("mates, kind", [
    ([mate(CONCENTRIC, *axis((5, 0, 0), Z)), mate(COINCIDENT, *plane((0, 0, 10), Z))], "revolute"),
    ([mate(CONCENTRIC, *axis((5, 0, 0), Z))], "cylindrical"),
    ([mate(COINCIDENT, *plane((0, 0, 0), Z)), mate(COINCIDENT, *plane((0, 0, 0), Y))], "slider"),
    ([mate(COINCIDENT, *plane((0, 0, 0), Z))], "planar"),
    ([mate(CONCENTRIC, *[end(c, "sphere", (1, 2, 3), (0, 0, 0)) for c in ("a-1", "b-1")])], "ball"),
    ([mate(COINCIDENT, *plane((0, 0, 0), d), name=f"p{i}") for i, d in enumerate((X, Y, Z))], "fixed"),
    ([mate(LOCK, *plane((0, 0, 0), Z))], "fixed"),
    ([mate(HINGE, *axis((5, 0, 0), X), *plane((0, 0, 0), X))], "revolute"),
])
def test_common_pairs(mates, kind):
    found = [j for j in ab(*mates)["joints"] if j["parent"] is not None]
    assert [j["type"] for j in found] == [kind] and (found[0]["parent"], found[0]["child"]) == ("a-1", "b-1")


def test_axis_passes_where_it_should():
    j = moving(ab(mate(CONCENTRIC, *axis((5, 7, 0), Z)), mate(COINCIDENT, *plane((0, 0, 10), Z)), at=(300, 0, 0)))[0]
    assert np.allclose(j["axis"], Z) and np.allclose(j["origin"][:2], (5, 7), atol=1e-6)


def test_mates_with_others_count_too():
    """Un eje que solo toca dos apoyos: cada pareja sola deja correr, las dos juntas no."""
    raw = {"components": [part("a-1", fixed=True), part("b-1"), part("c-1")], "mates": [
        mate(CONCENTRIC, end("a-1", "cylinder", (0, 0, 0), Z), end("b-1", "cylinder", (0, 0, 0), Z)),
        mate(CONCENTRIC, end("b-1", "cylinder", (0, 0, 0), Z), end("c-1", "cylinder", (0, 0, 0), Z)),
        mate(COINCIDENT, end("b-1", "plane", (0, 0, 5), Z), end("c-1", "plane", (0, 0, 5), Z)),
        mate(COINCIDENT, end("a-1", "plane", (0, 0, 9), Z), end("c-1", "plane", (0, 0, 9), Z))]}
    assert {j["type"] for j in moving(solve(raw))} == {"revolute"}


def test_pose_mates_do_not_lock():
    hinge = [mate(CONCENTRIC, *axis((0, 0, 0), Z)), mate(COINCIDENT, *plane((0, 0, 0), Z))]
    pose = mate(ANGLE, *[end(c, "plane", (0, 0, 0), d) for c, d in (("a-1", X), ("b-1", (0.6, 0.8, 0)))], name="Postura")
    out = ab(*hinge, pose)
    assert moving(out)[0]["type"] == "revolute" and out["held"] == ["Postura"] and any("Postura" in n for n in out["notes"])
    raw = {"components": [part("a-1", fixed=True), part("b-1")], "mates": [*hinge, pose]}
    assert not moving(solve(raw, free_pose=False))


def test_limits_are_measured_from_here():
    turned = [end("a-1", "plane", (0, 0, 0), X), end("b-1", "plane", (0, 0, 0), (0.0, 1.0, 0))]
    j = moving(ab(mate(CONCENTRIC, *axis((0, 0, 0), Z)), mate(COINCIDENT, *plane((0, 0, 0), Z)), mate(ANGLE, *turned, span=(np.pi / 4, np.pi))))[0]
    assert j["limits"] == pytest.approx({"lower": -45, "upper": 90})
    gap = [end("a-1", "plane", (0, 0, 0), X), end("b-1", "plane", (20, 0, 0), X)]
    j = moving(ab(mate(COINCIDENT, *plane((0, 0, 0), Z)), mate(COINCIDENT, *plane((0, 0, 0), Y)), mate(DISTANCE, *gap, span=(0.005, 0.05))))[0]
    assert j["type"] == "slider" and j["limits"] == pytest.approx({"lower": -15, "upper": 30})


def test_gears_and_loose_parts_are_told():
    out = ab(mate(GEAR, *axis((0, 0, 0), Z), name="Engrane"))
    assert not moving(out) and any("Engrane" in n for n in out["notes"]) and any("«b»" in n for n in out["notes"])


def test_rigid_and_flexible_groups():
    box = part("caja-1", (100, 0, 0), assembly=True)
    raw = {"components": [part("a-1", fixed=True), box, part("caja-1/p-1", (100, 0, 0)), part("caja-1/q-1", (100, 0, 0))],
           "mates": [mate(LOCK, end("a-1", "plane", (0, 0, 0), Z), end("caja-1/p-1", "plane", (0, 0, 0), Z))]}
    assert {j["type"] for j in solve(raw)["joints"]} == {"fixed"} and len(solve(raw)["joints"]) == 3
    # Flexible: la bisagra de dentro se leyó en su propio documento, con la pieza en otro sitio.
    raw["components"][1] = {**box, "flexible": True}
    own = np.eye(4).tolist()
    inner = [mate(CONCENTRIC, *[end(c, "cylinder", (5, 0, 0), Z) for c in ("p-1", "q-1")]), mate(COINCIDENT, *[end(c, "plane", (0, 0, 0), Z) for c in ("p-1", "q-1")])]
    raw["mates"] += [{**m, "inside": "caja-1", "frames": {"p-1": own, "q-1": own}} for m in inner]
    j = moving(solve(raw))
    assert [x["type"] for x in j] == ["revolute"] and np.allclose(j[0]["origin"][:2], (105, 0))


def test_parallel_faces_only_keep_the_tilt():
    assert not moving(ab(mate(PARALLEL, *plane((0, 0, 0), Z))))


def test_materials_from_a_cad_are_recognised():
    assert recognise("Cast Stainless Steel", 7700) == "stainless" and recognise("Alloy Steel", 7700, 620) == "steel_hard" and recognise("AISI 1020 Steel", 7900, 350) == "steel"
    assert recognise("6061-T6 (SS)", 2700) == "aluminum" and recognise("Acero inoxidable", 8000) == "stainless" and recognise("ABS", 1020) == "abs"
    assert recognise("Pure Gold", 19000) is None and recognise("Rubber Steel", 100) is None
    assert family("stainless__aisi_304") == "stainless" and family("pla") == "pla" and family(None) is None
