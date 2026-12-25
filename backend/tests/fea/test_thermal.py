"""Calor estacionario y tensión por dilatación: cuentas a mano con Gmsh y CalculiX de verdad, guardado y casos imposibles."""

from __future__ import annotations

import math
import re
import shutil
import tempfile
import time
from pathlib import Path

import numpy as np
import pytest
from build123d import Box, Cylinder, Pos

from agent3d.core.geometry import MeshData
from agent3d.core.models import Face, Material, Part, Pose
from agent3d.plugins.fea import results, solver, tools
from agent3d.plugins.fea.run import worst_stress

pytestmark = pytest.mark.usefixtures("_tools")


@pytest.fixture(autouse=True)
def _release_meshes():
    yield
    from agent3d.plugins.fea import fast, run

    run._meshes.clear()
    fast.forget()


def _thermal(rt, **params):
    res = rt.bus.execute("fea.thermal", params)
    assert res.ok, res.error
    info = rt.jobs.wait(res.job.id, 600)
    assert info.status == "done", info.error
    return info.result


def _error(rt, **params):
    res = rt.bus.execute("fea.thermal", params)
    if res.job:
        info = rt.jobs.wait(res.job.id, 120)
        assert info.status == "failed", info
        return info.error
    assert not res.ok, res.result
    return res.error


def _close(name: str, got: float, want: float, tol: float = 0.03) -> None:
    error = abs(got - want) / abs(want)
    print(f"\n{name}: {got:.5g} frente a {want:.5g} ({100 * error:.2f} %)")
    assert error < tol, f"{name}: {got} frente a {want}"


def _face(geo, axis: int, sign: int) -> str:
    return max((f for f in geo.faces if f.kind == "plane" and f.normal and f.normal[axis] * sign > 0.99),
               key=lambda f: f.center[axis] * sign).id


def _bar(add, length=200.0, width=10.0, height=10.0, *, pid="p_barra", material="steel", pose=None):
    return add(Pos(length / 2, 0, 0) * Box(length, width, height), pid=pid, material=material, pose=pose, name="Barra")


def test_two_temperatures_power_air_and_saved_result(rt, run, add, job):
    """Reparto recto, potencia y aire: las tres cuentas a mano; el resultado guardado y sus lectores."""
    geo = _bar(add)
    f0, f1 = _face(geo, 0, -1), _face(geo, 0, 1)
    two = _thermal(rt, part="p_barra", heat=[{"faces": [f0], "temperature": 100}, {"faces": [f1], "temperature": 0}], quality="draft")
    assert two["kind"] == "thermal" and two["steady_state"] is True
    assert [x["heat_w"] for x in two["heat"]][0] == pytest.approx(2.5, rel=0.03)
    assert [x["heat_w"] for x in two["heat"]][1] == pytest.approx(-2.5, rel=0.03)
    _close("Temperatura en el centro", _probe_temperature(run, two["result"], [100, -5, 0]), 50.0)
    assert two["heat_balance"]["error_percent"] < 1.0
    saved = results.decode(rt.project.results["fea/" + two["result"]])
    assert saved.head["summary"]["kind"] == "thermal" and "temperature" in saved.fields
    assert saved.fields["temperature"].max() == pytest.approx(100.0, abs=1e-2)
    assert saved.fields["temperature"].min() == pytest.approx(0.0, abs=1e-2)
    assert run("fea.show", result=two["result"], field="temperature")["field"] == "temperature"
    probed = run("fea.probe", result=two["result"], points=[[100, -5, 0]])
    assert probed["units"]["temperature"] == "°C" and probed["points"][0]["values"]["temperature"] == pytest.approx(50.0, abs=1.0)
    row = next(x for x in run("fea.list_results") if x["result"] == two["result"])
    assert row["kind"] == "thermal" and row["max_temperature"] == pytest.approx(100.0, abs=0.1) and not row["stale"]
    run("parts.set_material", parts=["p_barra"], material="pla")
    row = next(x for x in run("fea.list_results") if x["result"] == two["result"])
    assert row["stale"] and "material" in row["stale_reason"]
    assert worst_stress(rt, rt.project.document, "p_barra") is None
    run("safety.set_context", use="Prueba", carries_load=True)
    report = job("safety.review")
    assert "low_factor" not in {r["kind"] for r in report["risks"]}
    run("parts.set_material", parts=["p_barra"], material="steel")

    power = _thermal(rt, part="p_barra", heat=[{"faces": [f0], "temperature": 20}, {"faces": [f1], "power_w": 5}], quality="draft")
    _close("ΔT por potencia", power["max_temperature"]["value"], 20 + 5 * 1000 * 200 / (50 * 100))
    assert power["heat_balance"]["error_percent"] < 1.0
    air = _thermal(rt, part="p_barra", heat=[{"faces": [f0], "temperature": 100}, {"faces": [f1], "air_temperature": 20, "h": 10}], quality="draft")
    resistance = 200 / (50 * 100) + 1 / (10 * 1e-3 * 100)  # K/mW
    flow = (100 - 20) / resistance / 1000  # W
    assert abs(air["heat"][1]["heat_w"]) == pytest.approx(flow, rel=0.03)
    _close("Cara de aire", air["min_temperature"]["value"], 20 + flow * 1000 / (10 * 1e-3 * 100))
    assert air["heat_balance"]["error_percent"] < 1.0


def _probe_temperature(run, rid: str, point: list[float]) -> float:
    got = run("fea.probe", result=rid, points=[point])
    return float(got["points"][0]["values"]["temperature"])


def test_tube_and_fin(rt, run, add):
    """Tubo con dos temperaturas y aleta larga con aire: fórmulas de resistencias y cosh(m(L-x))."""
    tube = Pos(0, 0, 50) * (Cylinder(10, 100) - Cylinder(6, 100))
    geo = add(tube, pid="p_tubo", material="steel", name="Tubo")
    inner = next(f.id for f in geo.faces if f.kind == "cylinder" and f.radius and f.radius < 8)
    outer = next(f.id for f in geo.faces if f.kind == "cylinder" and f.radius and f.radius > 8)
    got = _thermal(rt, part="p_tubo", heat=[{"faces": [inner], "temperature": 100}, {"faces": [outer], "temperature": 0}], quality="normal")
    want = 2 * math.pi * 50 * 100 * 100 / math.log(10 / 6) / 1000
    _close("Calor del tubo", got["heat"][0]["heat_w"], want)
    assert got["heat_balance"]["error_percent"] < 1.0

    fin = add(Pos(50, 0, 0) * Box(100, 4, 4), pid="p_aleta", material="aluminum", name="Aleta")
    base = _face(fin, 0, -1)
    sides = [f.id for f in fin.faces if f.kind == "plane" and f.normal and abs(f.normal[0]) < 0.01]
    m = math.sqrt((50 * 1e-3) * 16 / (167 * 16))
    want_tip = 20 + 80 / math.cosh(m * 100)
    got = _thermal(rt, part="p_aleta", heat=[{"faces": [base], "temperature": 100},
                                             {"faces": sides, "air_temperature": 20, "h": 50}], quality="normal")
    _close("Punta de la aleta", got["min_temperature"]["value"], want_tip)
    assert got["heat_balance"]["error_percent"] < 1.0


def test_free_bar_and_between_stoppers(rt, run, add):
    """Libre se alarga α·L·ΔT sin tensión; entre dos topes deslizantes, σ = E·α·ΔT de compresión."""
    geo = _bar(add)
    f0, f1 = _face(geo, 0, -1), _face(geo, 0, 1)
    alpha, young, span, delta = 12e-6, 210_000.0, 200.0, 80.0
    free = _thermal(rt, part="p_barra", heat=[{"faces": [f0], "temperature": 100}, {"faces": [f1], "temperature": 100}], quality="draft")
    _close("Dilatación libre", free["expansion"]["value"], alpha * span * delta)
    assert free["max_von_mises"] is None and free["factor"] is None
    assert any("Sin sujeciones" in w for w in free["warnings"])

    run("fea.create_study", part="p_barra")
    sid = run("fea.list_studies")["active"]
    for face in (f0, f1):
        run("fea.set_fixture", study=sid, faces=[face], kind="slide")
    stopped = _thermal(rt, study=sid, heat=[{"faces": [f0], "temperature": 100}, {"faces": [f1], "temperature": 100}], quality="draft")
    _close("Tensión entre topes", stopped["max_von_mises"]["value"], young * alpha * delta)
    assert stopped["factor"] == pytest.approx(235 / (young * alpha * delta), rel=0.05)
    assert any("apoyos mínimos" in w for w in stopped["warnings"])


def test_heat_plus_load_rotated_and_softening(rt, run, add, job):
    """La tensión total es calor más carga; girar la pieza gira puntos y deja las cifras; PLA pasa de su ablandamiento."""
    geo = _bar(add)
    f0, f1, top = _face(geo, 0, -1), _face(geo, 0, 1), _face(geo, 2, 1)
    run("fea.create_study", part="p_barra")
    sid = run("fea.list_studies")["active"]
    run("fea.set_fixture", study=sid, faces=[f0], kind="fixed")
    run("fea.set_fixture", study=sid, faces=[f1], kind="slide")
    run("fea.set_load", study=sid, faces=[top], kind="force", value=500, direction="-z")
    both = _thermal(rt, study=sid, heat=[{"faces": [f0], "temperature": 100}, {"faces": [f1], "temperature": 100}], quality="draft")
    mech = job("fea.solve", quality="draft")
    _close("Tensión de las cargas sola", both["mechanical_stress"]["value"], mech["max_von_mises"]["value"], 0.05)
    assert both["max_von_mises"]["value"] >= max(both["thermal_stress"]["value"], both["mechanical_stress"]["value"])
    assert both["max_von_mises"]["value"] <= both["thermal_stress"]["value"] + both["mechanical_stress"]["value"]
    run("fea.remove_condition", ids=[run("fea.list_studies")["studies"][0]["loads"][0]["id"]])
    warm = _thermal(rt, study=sid, heat=[{"faces": [f0], "temperature": 100}, {"faces": [f1], "temperature": 100}], quality="draft")
    _close("Tensión del calor sola", both["thermal_stress"]["value"], warm["max_von_mises"]["value"], 0.01)

    # Pieza girada en el conjunto: mismas temperaturas y tensiones; los puntos giran con ella.
    angle = math.pi / 4
    quat = (math.sin(angle / 2), 0, 0, math.cos(angle / 2))
    rotated = _bar(add, pid="p_girada", pose=Pose(position=(10, 5, 7), quat=quat))
    g0, g1 = _face(rotated, 0, -1), _face(rotated, 0, 1)
    turned = _thermal(rt, part="p_girada", heat=[{"faces": [g0], "temperature": 100}, {"faces": [g1], "temperature": 0}], quality="draft")
    straight = _thermal(rt, part="p_barra", heat=[{"faces": [f0], "temperature": 100}, {"faces": [f1], "temperature": 0}], quality="draft")
    _close("Temperatura girada", turned["max_temperature"]["value"], straight["max_temperature"]["value"], 0.001)
    assert turned["max_temperature"]["world_point"] != straight["max_temperature"]["world_point"]

    rt.edit("Material PLA", lambda doc: setattr(doc.parts["p_barra"], "material", "pla"))
    pla = _thermal(rt, part="p_barra", heat=[{"faces": [f0], "temperature": 80}, {"faces": [f1], "temperature": 80}], quality="draft")
    assert pla["softening"]["exceeded"] is True and pla["softening"]["volume_percent"] > 99
    assert pla["factor"] is None and any("ablandamiento" in w for w in pla["warnings"])


def test_hot_tube_with_held_ends_and_a_loose_study(rt, run, add):
    """Tubo grueso caliente por dentro y con los extremos sin poder crecer: la fórmula de Timoshenko en la cara de dentro.
    A medio sujetar, el calor solo no inventa tensión ni giro; con carga se niega, como fea.solve."""
    inner, outer, long = 10.0, 20.0, 60.0
    geo = add(Pos(0, 0, long / 2) * (Cylinder(outer, long) - Cylinder(inner, long)), pid="p_grueso", material="steel", name="Grueso")
    inside, outside = (next(f.id for f in geo.faces if f.kind == "cylinder" and abs(f.radius - x) < 0.1) for x in (inner, outer))
    run("fea.create_study", part="p_grueso")
    sid = run("fea.list_studies")["active"]
    run("fea.set_fixture", study=sid, faces=[_face(geo, 2, -1), _face(geo, 2, 1)], kind="slide")
    heat = [{"faces": [inside], "temperature": 60}, {"faces": [outside], "temperature": 20}]
    got = _thermal(rt, study=sid, heat=heat, quality="normal")
    young, nu, grow = 210_000.0, rt.project.document.materials["steel"].poisson, 12e-6 * 40
    ratio = math.log(outer / inner)
    around = young * grow / (2 * (1 - nu) * ratio) * (1 - 2 * outer**2 / (outer**2 - inner**2) * ratio)
    along = nu * around - young * grow
    _close("Tubo caliente por dentro", got["max_von_mises"]["value"], math.sqrt(around**2 - around * along + along**2), 0.05)

    bar = _bar(add)
    f0, f1 = _face(bar, 0, -1), _face(bar, 0, 1)
    run("fea.create_study", part="p_barra")
    loose = run("fea.list_studies")["active"]
    run("fea.set_fixture", study=loose, faces=[f0], kind="slide")
    even = [{"faces": [f0], "temperature": 100}, {"faces": [f1], "temperature": 100}]
    free = _thermal(rt, study=loose, heat=even, quality="draft")
    assert free["max_von_mises"]["value"] < 0.5
    _close("Crece desde su apoyo", free["expansion"]["value"], 12e-6 * 200 * 80)
    run("fea.set_load", study=loose, faces=[f1], kind="force", value=100, direction="z")
    assert _error(rt, study=loose, heat=even, quality="draft")["code"] == "not_held"


def test_the_factor_away_from_the_support_is_told(rt, run, add):
    geo = _bar(add)
    f0, f1 = _face(geo, 0, -1), _face(geo, 0, 1)
    run("fea.create_study", part="p_barra")
    sid = run("fea.list_studies")["active"]
    run("fea.set_fixture", study=sid, faces=[f0, f1], kind="fixed")
    got = _thermal(rt, study=sid, heat=[{"faces": [f0], "temperature": 140}, {"faces": [f1], "temperature": 140}], quality="draft")
    assert got["max_von_mises"]["mesh_dependent"] and got["factor"] < got["factor_away"]
    _close("Factor lejos de la sujeción", got["factor_away"], 235 / (210_000 * 12e-6 * 120), 0.06)
    assert any("Se supera el límite" in w for w in got["warnings"])


def test_impossible_cases_open_mesh_and_cancel(rt, run, add):
    """Sin calor, sin salida, dos temperaturas en una cara, cara inexistente, frío extremo, h negativo, material y malla abierta."""
    geo = _bar(add)
    f0, f1 = _face(geo, 0, -1), _face(geo, 0, 1)
    assert _error(rt, part="p_barra", heat=[])["code"] == "no_heat"
    assert _error(rt, part="p_barra", heat=[{"faces": [f0], "power_w": 5}])["code"] == "no_heat_outlet"
    assert _error(rt, part="p_barra", heat=[{"faces": [f0], "temperature": 100}, {"faces": [f0], "temperature": 200}])["code"] == "thermal_conflict"
    assert _error(rt, part="p_barra", heat=[{"faces": ["f_nada"], "temperature": 100}])["code"] == "face_not_found"
    assert _error(rt, part="p_barra", heat=[{"faces": [f0], "temperature": -300}])["code"] == "thermal_condition_invalid"
    assert _error(rt, part="p_barra", heat=[{"faces": [f0], "temperature": 100}, {"faces": [f1], "air_temperature": 20, "h": -5}])["code"] == "thermal_condition_invalid"
    assert _error(rt, part="p_barra", heat=[{"faces": [f0], "temperature": 100}, {"faces": [f1]}])["code"] == "thermal_condition_invalid"
    assert _error(rt, part="p_barra")["code"] == "no_heat"

    # Material fuera de la tabla: dice qué falta y deja darlo en la llamada.
    custom = Material(id="raro_x", name="Material raro", density=2000, friction=0.4, young=2000, poisson=0.35, yield_strength=30)
    rt.edit("Material raro", lambda doc: doc.materials.update(raro_x=custom))
    rt.edit("Asignar raro", lambda doc: setattr(doc.parts["p_barra"], "material", "raro_x"))
    missing = _error(rt, part="p_barra", heat=[{"faces": [f0], "temperature": 100}, {"faces": [f1], "temperature": 0}], quality="draft")
    assert missing["code"] == "thermal_properties_missing" and "conductividad" in missing["message"]
    given = _thermal(rt, part="p_barra", heat=[{"faces": [f0], "temperature": 100}, {"faces": [f1], "temperature": 0}],
                     conductivity=0.2, expansion=70e-6, specific_heat=1500, softening=70, quality="draft")
    assert given["max_temperature"]["value"] == pytest.approx(100.0, abs=0.1)

    # Malla abierta.
    closed = rt.project.geometry.mesh(geo.id)
    open_mesh = MeshData(closed.positions, closed.normals, closed.indices[:-3], closed.edges, [("f_todo", 0, len(closed.indices) - 3)])
    open_face = Face(id="f_todo", kind="other", area=100.0, center=(0, 0, 0), normal=(0, 0, 1))
    mesh_geo = rt.project.geometry.add_mesh(open_mesh, "abierta", faces=[open_face], closed=False)

    def put_open(doc):
        doc.geometries[mesh_geo.id] = mesh_geo
        doc.parts["p_abierta"] = Part(id="p_abierta", name="Abierta", geometry=mesh_geo.id, material="steel", pose=Pose(), home=Pose())

    rt.edit("Añadir abierta", put_open)
    assert _error(rt, part="p_abierta", heat=[{"faces": ["f_todo"], "temperature": 100}], quality="draft")["code"] == "mesh_open"

    # Cancelar a mitad limpia la carpeta temporal.
    rt.edit("Volver a acero", lambda doc: setattr(doc.parts["p_barra"], "material", "steel"))
    info = run("fea.thermal", part="p_barra", heat=[{"faces": [f0], "temperature": 100}, {"faces": [f1], "temperature": 0}], quality="fine")
    deadline = time.monotonic() + 60
    while (rt.jobs.get(info.id).progress or 0) < 0.02 and time.monotonic() < deadline:
        time.sleep(0.02)
    run("jobs.cancel", job=info.id)
    assert rt.jobs.wait(info.id, 20).status == "cancelled"
    assert not list((rt.home / "cache").glob("a3d-fea-*"))


def test_conduction_matches_calculix_heat_transfer(rt, run, add):
    """La conducción en memoria se compara con *HEAT TRANSFER, STEADY STATE de CalculiX sobre la misma malla."""
    geo = _bar(add)
    f0, f1 = _face(geo, 0, -1), _face(geo, 0, 1)
    got = _thermal(rt, part="p_barra", heat=[{"faces": [f0], "temperature": 100}, {"faces": [f1], "temperature": 0}], quality="draft")
    from agent3d.plugins.fea import run as fea_run

    mesh = next(reversed(fea_run._meshes.values()))
    nodes, tets = mesh.nodes, mesh.tets
    index = {f.id: i for i, f in enumerate(geo.faces)}
    lines = ["*NODE, NSET=TODOS", "\n".join(f"{i},{x:.9g},{y:.9g},{z:.9g}" for i, (x, y, z) in enumerate(nodes.tolist(), 1)),
             "*ELEMENT, TYPE=C3D10, ELSET=PIEZA", "\n".join(f"{i}," + ",".join(map(str, row)) for i, row in enumerate((tets + 1).tolist(), 1)),
             "*MATERIAL, NAME=MAT", "*CONDUCTIVITY", "50.", "*DENSITY", "7.85e-9", "*SPECIFIC HEAT", "4.9e8",
             "*SOLID SECTION, ELSET=PIEZA, MATERIAL=MAT", "*BOUNDARY"]
    for face, temp in ((f0, 100.0), (f1, 0.0)):
        for node in np.unique(mesh.face_tris(index[face])).tolist():
            lines.append(f"{node + 1},11,11,{temp}")
    lines += ["*STEP", "*HEAT TRANSFER, STEADY STATE", "*NODE FILE", "NT", "*END STEP"]
    home = Path(rt.home)
    work = Path(tempfile.mkdtemp(prefix="a3d-fea-", dir=home / "cache"))
    (work / "calor.inp").write_text("\n".join(lines) + "\n", "ascii")
    _, ccx = tools.require(home)

    def launch(job):
        return job.run_process([str(ccx.path), "-i", "calor"], cwd=work, timeout=120)

    info = rt.jobs.wait(rt.jobs.start("x", "x", launch).id, 120)
    assert info.status == "done" and info.result[0] == 0, info.result[1][-1500:] if info.result else info.error
    raw = (work / "calor.frd").read_bytes().replace(b"\r\n", b"\n")
    hit = re.search(rb"\n -4  NDTEMP\s", raw)
    assert hit is not None
    at = hit.end()
    while raw[at - 1 : at + 3] != b"\n -1":
        at = raw.index(b"\n", at) + 1
    ccx_t = solver._columns(raw, at, len(nodes), 1)[:, 0]
    ours = results.decode(rt.project.results["fea/" + got["result"]]).fields["temperature"]
    used = np.unique(mesh.tris)
    assert np.max(np.abs(ccx_t[used] - ours)) < 1.0  # °C, menos del 1 % de 100 °C
    shutil.rmtree(work, ignore_errors=True)
