"""Contra soluciones conocidas. El error medido se imprime con `pytest -s` y es el que cita el informe."""

from __future__ import annotations

import math

import pytest
from build123d import Box, Cylinder, Pos

from agent3d.core.models import Material, Pose

pytestmark = pytest.mark.usefixtures("_tools")


def close(name: str, got: float, want: float, tol: float) -> None:
    error = abs(got - want) / abs(want)
    print(f"\n{name}: {got:.5g} frente a {want:.5g} ({100 * error:.2f} %)")
    assert error < tol, f"{name}: {got} frente a {want}"


def test_cantilever(rt, run, add, face, job):
    """Viga en voladizo de 100 × 10 × 10 mm con 100 N en la punta: flecha de Timoshenko y tensión a media luz."""
    geo = add(Box(100, 10, 10))
    run("fea.create_study", part="p_pieza")
    run("fea.set_fixture", faces=[face(geo, 0, -1)])
    run("fea.set_load", kind="force", faces=[face(geo, 0, 1)], value=100, direction="-z")
    r = job("fea.solve")
    inertia, young = 10**4 / 12, 210_000
    bend, shear = 100 * 100**3 / (3 * young * inertia), 100 * 100 / (young / 2.6 * 100 * 5 / 6)
    close("Flecha (mm)", r["max_displacement"]["value"], bend + shear, 0.015)
    seen = run("fea.probe", points=[[0, 0, 5]])["points"][0]
    close("Tensión a media luz (MPa)", seen["values"]["von_mises"], 100 * 50 * 5 / inertia, 0.02)
    assert seen["displacement"][2] < 0
    assert r["max_von_mises"]["mesh_dependent"] and r["max_von_mises"]["why"] == "fixture"
    assert r["reactions"][0]["force"] == pytest.approx([0, 0, 100], abs=0.01) and r["equilibrium_error_percent"] < 0.01
    assert r["factor"] == pytest.approx(235 / r["max_von_mises"]["value"], rel=0.01)


def test_tension_with_sliding_supports(rt, run, add, face, job):
    """Tracción con apoyos deslizantes: sin nada que impida encoger de lado, la tensión es F/A en toda la pieza."""
    turned = Pose(position=(5, 6, 7), quat=(0.2, 0.3, 0.1, 0.9))
    geo = add(Box(60, 12, 8), pose=turned)
    run("fea.create_study", part="p_pieza")
    for axis in range(3):
        run("fea.set_fixture", faces=[face(geo, axis, -1)], kind="slide")
    run("fea.set_load", faces=[face(geo, 0, 1)], value=9600, direction="pull")
    r = job("fea.solve", quality="draft")
    close("Tensión F/A (MPa)", r["max_von_mises"]["value"], 100, 1e-3)
    faces = run("fea.probe", faces=[face(geo, 0, 1)])["faces"]
    close("Alargamiento (mm)", math.sqrt(faces[face(geo, 0, 1)]["displacement"]["min"] ** 2), 100 / 210_000 * 60, 0.01)
    assert r["equilibrium_error_percent"] < 0.01


def test_plate_with_hole(rt, run, add, face, job):
    """Placa con agujero a tracción (d/W = 0,1): concentración de Heywood."""
    width, d, t = 100, 10, 4
    geo = add(Box(200, width, t) - Cylinder(d / 2, 10))
    run("fea.create_study", part="p_pieza")
    run("fea.set_fixture", faces=[face(geo, 0, -1)])
    run("fea.set_load", faces=[face(geo, 0, 1)], value=100 * width * t, direction="x")
    r = job("fea.solve", quality="draft", converge=True)
    k_net = 2 + (1 - d / width) ** 3
    best = r["max_away"] or r["max_von_mises"]
    close("Tensión en el agujero (MPa)", best["value"], 100 * k_net / (1 - d / width), 0.04)
    assert abs(math.hypot(best["point"][0], best["point"][1]) - d / 2) < 0.6
    assert r["convergence"]["settled"] and len(r["convergence"]["levels"]) >= 2


def test_free_part_is_refused(rt, run, add):
    """Un tubo entero apoyado solo por los extremos puede girar: hay que decirlo antes de calcular."""
    inner, p = 10.0, 50.0
    geo = add(Cylinder(20, 15) - Cylinder(inner, 20))
    bore = next(f.id for f in geo.faces if f.kind == "cylinder" and f.radius == pytest.approx(inner))
    ends = [f.id for f in geo.faces if f.kind == "plane"]
    run("fea.create_study", part="p_pieza")
    run("fea.set_fixture", faces=ends, kind="slide")
    run("fea.set_load", kind="pressure", faces=[bore], value=p)
    info = rt.jobs.wait(run("fea.solve").id, 300)
    assert info.status == "failed" and info.error["code"] == "not_held" and "girar alrededor de Z" in info.error["message"]


def test_thick_cylinder(rt, run, add, job):
    """Tubo grueso a presión interior, un cuarto con simetría y en deformación plana: Lamé."""
    inner, outer, p, nu = 10.0, 20.0, 50.0, 0.3
    quarter = (Cylinder(outer, 15) - Cylinder(inner, 20)) & Pos(50, 50, 0) * Box(100, 100, 100)
    geo = add(quarter)
    bore = next(f.id for f in geo.faces if f.kind == "cylinder" and f.radius == pytest.approx(inner))
    run("fea.create_study", part="p_pieza")
    run("fea.set_fixture", faces=[f.id for f in geo.faces if f.kind == "plane"], kind="slide")
    run("fea.set_load", kind="pressure", faces=[bore], value=p)
    r = job("fea.solve", quality="fine")
    a = p * inner**2 / (outer**2 - inner**2)
    hoop, radial = a * (1 + outer**2 / inner**2), -p
    axial = nu * (hoop + radial)
    vm = math.sqrt(((hoop - radial) ** 2 + (radial - axial) ** 2 + (axial - hoop) ** 2) / 2)
    got = run("fea.probe", faces=[bore])["faces"][bore]
    close("Von Mises interior (MPa)", got["von_mises"]["mean"], vm, 0.02)
    grow = p * inner * (1 + nu) / 210_000 * ((1 - 2 * nu) * inner**2 + outer**2) / (outer**2 - inner**2)
    close("Crecimiento del radio (mm)", got["displacement"]["mean"], grow, 0.01)
    assert r["equilibrium_error_percent"] < 0.05


def test_torsion_and_moment_equilibrium(rt, run, add, face, job):
    """Eje a torsión: tensión cortante y giro de Saint-Venant."""
    radius, length, torque = 8.0, 80.0, 60.0
    geo = add(Cylinder(radius, length))
    run("fea.create_study", part="p_pieza")
    run("fea.set_fixture", faces=[face(geo, 2, -1)])
    run("fea.set_load", kind="moment", faces=[face(geo, 2, 1)], value=torque, direction="z")
    job("fea.solve")
    polar = math.pi * radius**4 / 2
    seen = run("fea.probe", points=[[radius, 0, 0]])["points"][0]
    close("Cortante (MPa)", seen["values"]["von_mises"] / math.sqrt(3), torque * 1000 * radius / polar, 0.02)
    close("Giro a media altura (mm)", seen["displacement"][1], torque * 1000 * (length / 2) / (210_000 / 2.6 * polar) * radius, 0.02)


def test_own_weight(rt, run, add, face, job):
    """Barra colgada por arriba: se estira ρ·g·L²/2E y la fijación aguanta su peso."""
    rt.edit("Material", lambda doc: doc.materials.update(blando=Material(id="blando", name="Blando", density=2000, young=10, poisson=0.0, yield_strength=5)))
    geo = add(Box(20, 20, 200), material="blando", pose=Pose(quat=(1, 0, 0, 0)))  # boca abajo
    run("fea.create_study", part="p_pieza", gravity=True)
    run("fea.set_fixture", faces=[face(geo, 2, -1)])  # en el mundo, la de arriba
    r = job("fea.solve", quality="draft")
    weight = 2000 * 9.81 * 20 * 20 * 200 * 1e-9
    close("Peso (N)", r["reactions"][0]["force"][2], weight, 1e-3)
    close("Alargamiento por peso (mm)", r["max_displacement"]["value"], 2000e-9 * 9.81 * 200**2 / (2 * 10), 0.01)


def test_plasticity_follows_the_curve(rt, run, add, face, job):
    """Tracción por encima del límite elástico: deformación plástica de la curva y lo que queda al descargar."""
    geo = add(Box(60, 12, 8))
    run("fea.create_study", part="p_pieza", model="plastic")
    for axis in range(3):
        run("fea.set_fixture", faces=[face(geo, axis, -1)], kind="slide")
    run("fea.set_load", faces=[face(geo, 0, 1)], value=300 * 96, direction="pull")
    r = job("fea.solve", quality="draft")
    from agent3d.plugins.fea.run import curve_of

    (sy, _), (su, eu), _ = curve_of(rt.project.document.materials["steel"])[0]
    want = (300 - sy) / (su - sy) * eu
    close("Deformación plástica (%)", r["plastic"]["max_strain_percent"], 100 * want, 0.01)
    close("Alargamiento permanente (mm)", run("fea.probe", faces=[face(geo, 0, 1)])["faces"][face(geo, 0, 1)]["displacement"]["min"] - 300 / 210_000 * 60, 60 * want, 0.01)
    side = 0.5 * want * 12, 0.5 * want * 8  # encoge de lado sin cambiar de volumen
    assert r["plastic"]["collapse_percent"] is None and r["factor"] is None
    close("Lo que queda al descargar (mm)", r["plastic"]["permanent_mm"], math.hypot(60 * want, *side), 0.01)


def test_collapse_load(rt, run, add, job):
    """Tubo grueso casi sin endurecimiento: se hunde a la presión límite exacta, (2/√3)·σy·ln(b/a) en deformación plana."""
    rt.edit("Material", lambda doc: doc.materials.update(ideal=Material(id="ideal", name="Ideal", density=7850, young=210_000, poisson=0.3, yield_strength=235, ultimate_strength=225)))
    geo = add((Cylinder(20, 10) - Cylinder(10, 20)) & Pos(50, 50, 0) * Box(100, 100, 100), material="ideal")
    bore = next(f.id for f in geo.faces if f.kind == "cylinder" and f.radius == pytest.approx(10))
    limit = 2 / math.sqrt(3) * 235 * math.log(2)
    run("fea.create_study", part="p_pieza", model="plastic")
    run("fea.set_fixture", faces=[f.id for f in geo.faces if f.kind == "plane"], kind="slide")
    run("fea.set_load", kind="pressure", faces=[bore], value=1.25 * limit)
    r = job("fea.solve")
    assert r["plastic"]["collapse_percent"] and "se hunde" in r["warnings"][0]
    close("Presión de colapso (MPa)", r["plastic"]["collapse_percent"] / 100 * 1.25 * limit, limit, 0.03)


def test_rubber_stretch(rt, run, add, face, job):
    """Caucho a tracción: neo-Hooke casi incompresible, s = (E/3)(λ − λ⁻²)."""
    geo = add(Box(40, 10, 10), material="rubber")
    assert run("fea.create_study", part="p_pieza")["model"] == "hyperelastic"
    for axis in range(3):
        run("fea.set_fixture", faces=[face(geo, axis, -1)], kind="slide")
    young, stretch = 6.0, 1.3
    run("fea.set_load", faces=[face(geo, 0, 1)], value=young / 3 * (stretch - stretch**-2) * 100, direction="pull")
    r = job("fea.solve", quality="draft")
    end = run("fea.probe", points=[[20, -5, -5]])["points"][0]
    close("Estiramiento", 1 + end["displacement"][0] / 40, stretch, 0.015)
    assert r["factor"] is None and any("30 %" in w for w in r["warnings"]) == (r["max_stretch_percent"] > 30)


CASES = {
    # forma, material, sujeción, cara cargada (eje, lado), dirección
    "maciza con agujero": (lambda: Box(50, 40, 30) - Cylinder(8, 60), "steel", [((2, -1), "fixed")], (0, 1), "z"),
    "esbelta": (lambda: Box(200, 6, 6), "steel", [((0, -1), "fixed")], (0, 1), "-z"),
    "chapa fina": (lambda: Box(80, 60, 1.5), "pla", [((0, -1), "fixed")], (0, 1), "-z"),
    "goma, casi incompresible": (lambda: Box(30, 20, 10), "tpu", [((2, -1), "fixed")], (2, 1), "x"),
    "apoyos deslizantes girados": (lambda: Box(40, 30, 20), "steel", [((0, -1), "slide"), ((1, -1), "slide"), ((2, -1), "slide")], (0, 1), "pull"),
}


@pytest.mark.parametrize("name", CASES)
def test_own_solver_matches_calculix(rt, run, add, face, job, monkeypatch, name):
    """El cálculo lineal se hace en memoria; CalculiX, con los mismos tetraedros, tiene que dar lo mismo."""
    from agent3d.plugins.fea import fast

    shape, material, fixtures, loaded, direction = CASES[name]
    geo = add(shape(), material=material, pose=Pose(position=(5, 6, 7), quat=(0.2, 0.3, 0.1, 0.9)))
    run("fea.create_study", part="p_pieza", model="linear")
    for where, kind in fixtures:
        run("fea.set_fixture", faces=[face(geo, *where)], kind=kind)
    run("fea.set_load", faces=[face(geo, *loaded)], kind="force", value=50, direction=direction)
    solved, real = [], fast.solve
    monkeypatch.setattr(fast, "solve", lambda *a: solved.append(real(*a)) or solved[-1])
    own = job("fea.solve", quality="draft")
    assert len(solved) == 1, "no ha convergido"

    def fail(*_):
        raise fast.NotConverged("prueba")

    monkeypatch.setattr(fast, "solve", fail)
    calculix = job("fea.solve", quality="draft")
    assert own["max_displacement"]["value"] == pytest.approx(calculix["max_displacement"]["value"], rel=1e-3)
    assert own["max_von_mises"]["value"] == pytest.approx(calculix["max_von_mises"]["value"], rel=2e-3)
    assert own["equilibrium_error_percent"] < 0.01


def test_own_solver_declines_a_loose_part():
    """Si algo puede moverse como un sólido, no inventa un resultado."""
    import numpy as np

    from agent3d.plugins.fea import fast

    corners = np.array([[0, 0, 0], [10, 0, 0], [0, 10, 0], [0, 0, 10]], float)
    nodes = np.vstack([corners, [(corners[a] + corners[b]) / 2 for a, b in fast.EDGES]])
    pull = np.zeros((10, 3))
    pull[3, 2] = 1.0
    with pytest.raises(fast.NotConverged):
        fast.solve(nodes, np.arange(10)[None], 210_000, 0.3, {0: np.eye(3)}, pull)


def _arm():
    """Un brazo con un agujero a 10 mm de la esquina viva de una ranura: el máximo está en el agujero."""
    return Box(160, 20, 12) - Pos(-40, 0, 0) * Cylinder(3, 40) - Box(60, 10, 40)


def test_a_hole_near_a_corner_is_not_blamed_on_the_corner(rt, run, add, face, job):
    """Con malla gruesa la zona apartada por la esquina se tragaba el agujero, y se daba por estable un valor un 30 % bajo."""
    geo = add(_arm())
    run("fea.create_study", part="p_pieza")
    run("fea.set_fixture", faces=[face(geo, 0, -1)])
    run("fea.set_load", faces=[face(geo, 0, 1)], value=300, direction="-z")
    rough, checked = job("fea.solve", quality="draft"), job("fea.solve", quality="normal", converge=True)
    values = [(r["max_away"] or r["max_von_mises"]) for r in (rough, checked)]
    for v in values:
        assert v["point"][0] == pytest.approx(-40, abs=1) and abs(v["point"][1]) == pytest.approx(3, abs=0.3)
    assert values[0]["value"] == pytest.approx(values[1]["value"], rel=0.12)
    assert checked["convergence"]["settled"] and checked["convergence"]["levels"][0]["elements"] < 15_000, "empieza gruesa y afina donde hace falta"
