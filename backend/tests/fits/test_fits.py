"""Ajustes: sugerencia, probeta, lo medido manda, y comparación con las piezas reales."""

from __future__ import annotations

import pytest
from build123d import Box, Cylinder, Pos

from agent3d.core.models import Joint, Part, Pose
from agent3d.core.runtime import Runtime

HERE = {"printer": "Impresora A 0.4", "material": "petg", "layer_height": 0.2}


@pytest.fixture
def add(rt):
    def _add(pid, shape, pos=(0, 0, 0), material="petg"):
        geo = rt.project.geometry.add(shape, pid)

        def put(doc):
            doc.geometries[geo.id] = geo
            pose = Pose(position=pos)
            doc.parts[pid] = Part(id=pid, name=pid, geometry=geo.id, material=material, pose=pose, home=pose)

        rt.edit("Añadir", put)

    return _add


@pytest.fixture
def job(rt, run):
    def _job(name, **params):
        info = rt.jobs.wait(run(name, **params).id, 60)
        assert info.status == "done", info.error
        return info.result

    return _job


def test_suggestions_name_their_source(run):
    fits = {f["kind"]: f for f in run("fits.recommend")["fits"]}
    assert set(fits) == {"press", "snap", "turn", "slide"} and all(f["basis"] == "suggested" and f["source"] for f in fits.values())
    assert fits["press"]["clearance"] < fits["slide"]["clearance"] < fits["turn"]["clearance"]
    assert fits["turn"]["url"].startswith("https://help.prusa3d.com") and fits["press"]["url"] is None and "sin fuente" in fits["press"]["source"]
    assert "PETG" in run("fits.recommend", kind="turn", material="petg")["fits"][0]["source"]


@pytest.mark.parametrize("kind", ["press", "turn", "slide", "snap"])
def test_coupon_holes_match_what_it_says(rt, run, kind):
    """Cada hueco mide lo que dice, lleva sus puntos y las dos piezas son sólidos únicos posados en la cama."""
    c = run("fits.create_coupon", kind=kind, size=8, **HERE)
    doc = rt.project.document
    plate, tester = (doc.parts[p] for p in c["parts"])
    geos = [doc.geometries[x.geometry] for x in (plate, tester)]
    assert all(g.solids == 1 and g.closed and g.bbox_min[2] + x.pose.position[2] == pytest.approx(0, abs=1e-6) for g, x in zip(geos, (plate, tester), strict=True))
    assert all(x.supply == "print" and x.material == "petg" for x in (plate, tester)) and len(c["values"]) == 7
    dots = [f for f in geos[0].faces if f.kind == "cylinder" and f.radius == pytest.approx(0.8)]
    assert len(dots) == sum(range(1, 8))
    if kind in ("press", "turn"):
        holes = sorted((f for f in geos[0].faces if f.kind == "cylinder" and f.radius > 2), key=lambda f: f.axis_origin[0])
        assert [round(f.radius - 4, 3) for f in holes] == pytest.approx(c["values"])
        shaft = next(f for f in geos[1].faces if f.kind == "cylinder" and f.radius < 5)
        assert shaft.radius == pytest.approx(4)
        # Encima de cada agujero, tantos puntos como su número.
        for n, h in enumerate(holes, 1):
            assert sum(abs(d.axis_origin[0] - h.axis_origin[0]) < 6 for d in dots) == n
    box = [b - a for a, b in zip(geos[0].bbox_min, geos[0].bbox_max, strict=True)]
    assert box[0] < 130 and box[2] == pytest.approx(6)


def test_snap_tongue_clicks_and_holds():
    """El gancho sobresale más que la holgura: pasa doblándose y queda detrás de la placa."""
    from agent3d.plugins.fits import coupon

    clip, plate = coupon.tester("snap", 8), coupon.plate("snap", 8, [0.2, 0.25, 0.3])
    assert clip.bounding_box().size.Z == pytest.approx(8) and len(clip.solids()) == 1
    arm = coupon._arm(8)
    assert arm + coupon.HOOK > arm + 2 * 0.3  # no cabe sin doblarse ni en el hueco mayor
    assert plate.is_valid and clip.is_valid


def test_measured_beats_suggested_everywhere(rt, run, tmp_path):
    c = run("fits.create_coupon", kind="turn", **HERE)
    out = run("fits.record", coupon=c["id"], hole=3)
    assert out["clearance"] == c["values"][2] and out["warning"] is None
    best = run("fits.recommend", kind="turn", **HERE)["fits"][0]
    assert best["basis"] == "measured" and best["clearance"] == c["values"][2]
    # Otra altura de capa: se usa, pero se avisa. Otra impresora o material: vuelve la sugerencia.
    assert run("fits.recommend", kind="turn", **{**HERE, "layer_height": 0.28})["fits"][0]["basis"] == "measured_other_layer"
    assert run("fits.recommend", kind="turn", **{**HERE, "printer": "Otra"})["fits"][0]["basis"] == "suggested"
    assert run("fits.recommend", kind="turn", **{**HERE, "material": "pla"})["fits"][0]["basis"] == "suggested"
    assert run("fits.recommend", kind="press", **HERE)["fits"][0]["basis"] == "suggested"
    # Vale para otros proyectos de este equipo, y viaja con este a otro equipo.
    file = tmp_path / "home" / "proyectos" / "f.a3d"
    run("project.save", path=str(file))
    run("project.new")
    assert run("fits.recommend", kind="turn", **HERE)["fits"][0]["basis"] == "measured"
    away = Runtime(tmp_path / "otro")
    try:
        (away.home / "proyectos" / "f.a3d").write_bytes(file.read_bytes())
        assert away.bus.execute("project.open", {"path": "f.a3d"}).ok
        assert away.bus.execute("fits.recommend", {"kind": "turn", **HERE}).result["fits"][0]["basis"] == "measured"
    finally:
        away.close()
    # Repetir la medida sustituye a la anterior; olvidarla devuelve la sugerencia.
    again = run("fits.record", kind="turn", clearance=0.22, **HERE)
    assert [m["clearance"] for m in run("fits.list")["measures"]] == [0.22]
    run("fits.forget", measure=again["id"])
    assert run("fits.recommend", kind="turn", **HERE)["fits"][0]["basis"] == "suggested"


def test_edge_hole_asks_for_another_coupon(rt, run):
    c = run("fits.create_coupon", kind="press", **HERE)
    assert "Haz otra" in run("fits.record", coupon=c["id"], hole=7)["warning"]
    no = rt.bus.execute("fits.record", {"coupon": c["id"]})
    assert not no.ok and "puntos" in no.error["hint"]
    assert rt.bus.execute("fits.record", {"kind": "turn", "clearance": 0.2}).error["code"] == "printer_missing"
    run("fits.remove_coupon", coupon=c["id"])
    assert run("fits.list")["coupons"] == [] and rt.project.document.parts == {} and rt.project.document.groups == {}
    assert len(run("fits.list")["measures"]) == 1


def test_real_pair_today_and_wanted(run, add, job):
    add("p_buje", Box(30, 30, 20) - Cylinder(5.1, 30))
    add("p_eje", Cylinder(5, 60), pos=(0.05, 0, 0))
    (row,) = job("fits.check", parts=["p_buje", "p_eje"], kind="turn", **HERE)["fits"]
    assert row["today"] == pytest.approx(0.1) and row["recommended"] == 0.3 and row["verdict"] == "tight"
    assert row["change"] == {"hole": pytest.approx(10.6), "shaft": pytest.approx(9.6)} and row["hole_in"] == "p_buje"
    run("fits.record", kind="turn", clearance=0.1, **HERE)
    (row,) = job("fits.check", parts=["p_buje", "p_eje"], kind="turn", **HERE)["fits"]
    assert row["verdict"] == "matches" and row["basis"] == "measured" and row["change"] is None


def test_all_joints_and_flat_guides(rt, add, job):
    add("p_guia", Box(60, 20, 10) - Pos(0, 0, 2.5) * Box(70, 10.3, 5.1))
    add("p_carro", Pos(0, 0, 3) * Box(20, 10, 6))
    rt.edit("Junta", lambda d: d.joints.update(j=Joint(id="j", name="Carro", type="slider", parent="p_guia", child="p_carro", origin=(0, 0, 0), axis=(1, 0, 0))))
    rows = job("fits.check", **HERE)["fits"]
    sides = [r for r in rows if r["today"] == pytest.approx(0.15, abs=1e-6)]
    assert rows and all(r["kind"] == "slide" and r["shape"] == "flat" for r in rows) and len(sides) == 2 and sides[0]["change"]["move_apart"] == pytest.approx(0.05)


def test_coupon_can_be_sliced(rt, run):
    """Con OrcaSlicer instalado, la probeta se lamina como cualquier pieza."""
    if not run("print.slicer")["available"]:
        pytest.skip("OrcaSlicer no está instalado")
    c = run("fits.create_coupon", kind="turn", **HERE)
    printer = run("print.profiles", search="bambu a1 0.4")["printers"][0]["name"]
    info = rt.jobs.wait(run("print.slice", printer=printer, parts=c["parts"]).id, 300)
    assert info.status == "done", info.error


def test_coupon_passes_the_print_check(rt, run, job):
    """Nada de voladizos grandes ni paredes finas: la probeta tiene que salir bien a la primera."""
    for kind in ("press", "turn", "slide", "snap"):
        c = run("fits.create_coupon", kind=kind, **HERE)
        r = job("print.check", parts=c["parts"])
        assert r["high"] == 0, r["parts"]


def test_warped_parts_leave_less_room(add, job):
    """Un eje largo tumbado se curva y roza en su agujero; uno corto apenas cambia. Una pieza comprada no se deforma."""
    from build123d import Rot

    def pair(length):
        shaft = Rot(0, 90, 0) * Cylinder(5, length)
        add(f"p_s{length}", shaft, material="abs")
        add(f"p_h{length}", Box(length, 24, 24) - Rot(0, 90, 0) * Cylinder(5.3, 2 * length), material="steel")
        return job("fits.check", parts=[f"p_s{length}", f"p_h{length}"], kind="turn", warp=True)["printed"][0]

    long, short = pair(140), pair(20)
    print(long, short)
    assert long["gap_before"] == pytest.approx(0.3, abs=0.02) and list(long["taken_straight"]) == ["p_h140"]
    assert long["gap_after"] < short["gap_after"] <= short["gap_before"] and short["lost"] < 0.05 and long["lost"] > 0.1


def test_print_in_place_needs_a_layer(add, job):
    add("p_a", Box(30, 30, 4))
    add("p_b", Pos(0, 0, 4.15) * Box(20, 20, 4))
    out = job("fits.check", parts=["p_a", "p_b"], kind="slide", in_place=True)
    assert out["welded"][0]["gap"] == pytest.approx(0.15, abs=0.01)
    assert not job("fits.check", parts=["p_a", "p_b"], kind="slide", in_place=True, layer_height=0.1)["welded"]
