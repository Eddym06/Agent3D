"""Frecuencias naturales y resonancias: cuentas a mano con Gmsh y CalculiX de verdad, formato y casos imposibles."""

from __future__ import annotations

import math
import time

import numpy as np
import pytest
from build123d import Box, Pos

from agent3d.core.geometry import MeshData
from agent3d.core.models import Face, Part, Pose
from agent3d.plugins.fea import results

pytestmark = pytest.mark.usefixtures("_tools")


@pytest.fixture(autouse=True)
def _release_meshes():
    yield
    from agent3d.plugins.fea import fast, run

    run._meshes.clear()
    fast.forget()


def _modes(rt, **params):
    res = rt.bus.execute("fea.modes", params)
    assert res.ok, res.error
    info = rt.jobs.wait(res.job.id, 600)
    assert info.status == "done", info.error
    return info.result


def _error(rt, **params):
    res = rt.bus.execute("fea.modes", params)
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
    return next(f.id for f in geo.faces if f.kind == "plane" and f.normal and f.normal[axis] * sign > 0.99)


def _beam(add, length=200.0, width=10.0, height=10.0, *, pid="p_viga", material="steel", pose=None, name="Viga"):
    return add(Pos(length / 2, 0, 0) * Box(length, width, height), pid=pid, material=material, pose=pose, name=name)


def _beam_frequency(young: float, inertia: float, density_kg_m3: float, area: float, length: float, beta: float) -> float:
    return beta**2 / (2 * math.pi) * math.sqrt(young * inertia / (density_kg_m3 * 1e-12 * area * length**4))


def test_cantilever_three_bending_pairs_and_result(rt, run, add, job):
    """Viga 200×10×10 en voladizo: los tres β de Euler-Bernoulli en sus dos direcciones, forma y archivo."""
    length, b, h = 200.0, 10.0, 10.0
    geo = _beam(add, length, b, h)
    run("fea.create_study", part="p_viga")
    run("fea.set_fixture", faces=[_face(geo, 0, -1)])
    got = _modes(rt, study=run("fea.list_studies")["active"], quality="normal", modes=12)
    inertia = b * h**3 / 12
    base_args = (210_000.0, inertia, 7850.0, b * h, length)
    for number, beta in enumerate((1.8751, 4.6941, 7.8548), 1):
        want = _beam_frequency(*base_args, beta)
        mine = [m["frequency_hz"] for m in got["modes"][2 * (number - 1) : 2 * number]]
        assert len(mine) == 2
        for f in mine:
            _close(f"Voladizo β={beta}", f, want, 0.03)
    first = got["modes"][0]
    assert first["shape_max"] == 1.0 and first["direction_text"] and "mm del mundo" in first["description"]
    assert len(first["world_point"]) == 3
    assert got["near_percent"] == 20.0 and got["kind"] == "modes"
    assert got["total_mass_kg"] == pytest.approx(length * b * h * 1e-9 * 7850, rel=0.01)
    assert got["modes"][0].get("degenerate") and got["modes"][1].get("degenerate")
    # Forma guardada normalizada y enseñanza de un modo
    saved = results.decode(rt.project.results["fea/" + got["result"]])
    assert [x["value"] for x in saved.head["shapes"]] == pytest.approx([m["frequency_hz"] for m in got["modes"]], rel=1e-5)
    assert all(x["unit"] == "Hz" for x in saved.head["shapes"])
    assert len(saved.shapes) == 12
    assert all(np.linalg.norm(s, axis=1).max() == pytest.approx(1.0, rel=1e-5) for s in saved.shapes)
    shown = run("fea.show", result=got["result"], shape=2)
    assert shown["shape"] == 2
    bad = rt.bus.execute("fea.show", {"result": got["result"], "shape": 99})
    assert not bad.ok and bad.error["code"] == "shape_not_found"
    listed = [x for x in run("fea.list_results") if x["result"] == got["result"]][0]
    assert listed["kind"] == "modes" and listed["part"] == "p_viga" and listed["first_mode_hz"] == got["first_mode_hz"]
    assert run("fea.probe", result=got["result"])["points"] == []


def test_free_free_and_fixed_fixed(rt, run, add):
    """Viga suelta y viga sujeta por los dos extremos: β = 4,7300 y los seis modos de 0 Hz separados."""
    length, b, h = 200.0, 10.0, 10.0
    geo = _beam(add, length, b, h)
    base = (210_000.0, b * h**3 / 12, 7850.0, b * h, length)
    want = _beam_frequency(*base, 4.7300)
    free = _modes(rt, part="p_viga", free=True, quality="normal", modes=2)
    assert free["rigid_modes"] == 6 and free["free"] is True
    assert "Pieza suelta" in free["rigid_note"] and any("0 Hz" in a for a in free["assumptions"])
    for mode in free["modes"]:
        _close("Viga suelta", mode["frequency_hz"], want)
    run("fea.create_study", part="p_viga")
    sid = run("fea.list_studies")["active"]
    run("fea.set_fixture", study=sid, faces=[_face(geo, 0, -1)])
    run("fea.set_fixture", study=sid, faces=[_face(geo, 0, 1)])
    fixed = _modes(rt, study=sid, quality="normal", modes=2)
    assert fixed["rigid_modes"] == 0
    for mode in fixed["modes"]:
        _close("Viga fija en los dos extremos", mode["frequency_hz"], want)


def test_axial_bar_and_tip_mass(rt, run, add):
    """Barra a lo largo f=√(E/ρ)/(4L) y viga con 0,5 kg en la punta."""
    geo = _beam(add, 400.0, 10.0, 10.0, pid="p_barra", name="Barra")
    run("fea.create_study", part="p_barra")
    sid = run("fea.list_studies")["active"]
    run("fea.set_fixture", study=sid, faces=[_face(geo, 0, -1)])
    # En la barra los modos de flexión son más bajos: se piden 20 y se busca el axial (dirección X).
    got = _modes(rt, study=sid, quality="normal", modes=20)
    want = math.sqrt(210_000.0 / 7.85e-9) / (4 * 400.0)
    axial = min((m for m in got["modes"] if abs(m["direction"][0]) > 0.75), key=lambda m: abs(m["frequency_hz"] - want))
    _close("Barra a lo largo", axial["frequency_hz"], want)
    # Masa de 0,5 kg en la cara de la punta
    geo2 = _beam(add, 200.0, 10.0, 10.0, pid="p_masa", name="Viga con masa")
    run("fea.create_study", part="p_masa")
    sid2 = run("fea.list_studies")["active"]
    run("fea.set_fixture", study=sid2, faces=[_face(geo2, 0, -1)])
    tip = _face(geo2, 0, 1)
    mass = 0.5
    beam_mass = 200.0 * 10.0 * 10.0 * 1e-9 * 7850.0
    inertia = 10.0 * 10.0**3 / 12
    expected = math.sqrt(3 * 210_000.0 * inertia / ((mass + 0.2427 * beam_mass) * 1e-3 * 200.0**3)) / (2 * math.pi)
    heavy = _modes(rt, study=sid2, quality="draft", modes=1, masses=[{"kg": mass, "faces": [tip], "name": "motor"}])
    _close("Viga con masa en la punta", heavy["modes"][0]["frequency_hz"], expected, 0.03)
    assert heavy["total_mass_kg"] == pytest.approx(beam_mass + mass, rel=0.01)
    assert any("giro" in w for w in heavy["warnings"])
    # Un centro lejos de la cara lo dice aparte
    far = _modes(rt, study=sid2, quality="draft", modes=1,
                 masses=[{"kg": 0.5, "faces": [tip], "name": "motor", "center": [100, 40, 40]}])
    assert any("inercia de giro" in w for w in far["warnings"])


def test_materials_and_scale(rt, run, add):
    """La frecuencia va con √(E/ρ) y si todo es el doble de grande, la mitad."""
    geo = _beam(add, 100.0, 10.0, 10.0, material="steel", pid="p_escala", name="Pequeña")
    run("fea.create_study", part="p_escala")
    sid = run("fea.list_studies")["active"]
    run("fea.set_fixture", study=sid, faces=[_face(geo, 0, -1)])
    steel = _modes(rt, study=sid, quality="draft", modes=1)["modes"][0]["frequency_hz"]
    run("parts.set_material", parts=["p_escala"], material="aluminum")
    aluminum = _modes(rt, study=sid, quality="draft", modes=1)["modes"][0]["frequency_hz"]
    doc = rt.project.document
    m_steel, m_al = doc.materials["steel"], doc.materials["aluminum"]
    ratio = math.sqrt((m_al.young / m_al.density) / (m_steel.young / m_steel.density))
    _close("Cociente acero/aluminio", aluminum / steel, ratio, 0.02)
    big_geo = _beam(add, 200.0, 20.0, 20.0, material="steel", pid="p_grande", name="Grande")
    run("fea.create_study", part="p_grande")
    sid2 = run("fea.list_studies")["active"]
    run("fea.set_fixture", study=sid2, faces=[_face(big_geo, 0, -1)])
    big = _modes(rt, study=sid2, quality="draft", modes=1)["modes"][0]["frequency_hz"]
    _close("Doble de grande", big / steel, 0.5, 0.02)


def test_rotated_part_keeps_frequencies_and_turns_directions(rt, run, add):
    """Girar la pieza en el conjunto no cambia sus frecuencias; las direcciones giran con ella."""
    from agent3d.plugins.print.check import rotation

    length, b, h = 200.0, 20.0, 10.0  # sección rectangular: los dos modos no son iguales
    turn = rotation((math.sin(math.pi / 4), 0, 0, math.cos(math.pi / 4)))  # 90° alrededor de X
    geo_a = _beam(add, length, b, h, material="aluminum", pid="p_recta", name="Recta")
    geo_b = _beam(add, length, b, h, material="aluminum", pid="p_girada", name="Girada", pose=Pose(position=(10, 5, 7), quat=(math.sin(math.pi / 4), 0, 0, math.cos(math.pi / 4))))
    run("fea.create_study", part="p_recta")
    sid_a = run("fea.list_studies")["active"]
    run("fea.set_fixture", study=sid_a, faces=[_face(geo_a, 0, -1)])
    run("fea.create_study", part="p_girada")
    sid_b = run("fea.list_studies")["active"]
    run("fea.set_fixture", study=sid_b, faces=[_face(geo_b, 0, -1)])
    a = _modes(rt, study=sid_a, quality="draft", modes=2)
    b_got = _modes(rt, study=sid_b, quality="draft", modes=2)
    for ma, mb in zip(a["modes"], b_got["modes"], strict=True):
        _close("Misma frecuencia girada", mb["frequency_hz"], ma["frequency_hz"], 0.005)
        assert np.allclose(mb["direction"], turn @ np.array(ma["direction"]), atol=0.02)
        expected = turn @ np.array(ma["world_point"]) + np.array([10, 5, 7])
        assert np.allclose(mb["world_point"], expected, atol=0.05)


def test_sources_near_far_and_startup_sweep(rt, run, add):
    """Una fuente encima de un modo avisa; una lejos no; un arranque que lo cruza se dice aparte."""
    geo = _beam(add, 100.0, 10.0, 10.0)
    run("fea.create_study", part="p_viga")
    sid = run("fea.list_studies")["active"]
    run("fea.set_fixture", study=sid, faces=[_face(geo, 0, -1)])
    base = _modes(rt, study=sid, quality="draft", modes=2)
    f1 = base["modes"][0]["frequency_hz"]
    near = _modes(rt, study=sid, quality="draft", modes=2, sources=[{"name": "motor", "hz": f1}])
    assert near["resonances"] and near["resonances"][0]["distance_percent"] < 20
    assert any("rigidez" in w and "masa" in w and "velocidad" in w for w in near["warnings"])
    far = _modes(rt, study=sid, quality="draft", modes=2, sources=[{"name": "motor", "hz": f1 * 2.5}])
    assert far["resonances"] == [] and not any("«motor»" in w for w in far["warnings"])
    sweep = _modes(rt, study=sid, quality="draft", modes=2,
                   sources=[{"name": "motor", "rpm": [f1 * 60 * 0.4, f1 * 60 * 1.4], "orders": [1]}])
    assert sweep["crossings"] and any("Al arrancar" in w and "pasa por el modo" in w for w in sweep["warnings"])
    orders = _modes(rt, study=sid, quality="draft", modes=1,
                    sources=[{"name": "ventilador", "hz": f1 / 5.0, "orders": [5]}])
    assert orders["resonances"] and orders["resonances"][0]["order"] == 5


def test_mass_sum_approaches_total_and_never_exceeds(rt, run, add):
    """Con 20 modos en voladizo la suma de masa arrastrada se acerca a la masa total y no la pasa."""
    geo = _beam(add, 200.0, 10.0, 10.0)
    run("fea.create_study", part="p_viga")
    sid = run("fea.list_studies")["active"]
    run("fea.set_fixture", study=sid, faces=[_face(geo, 0, -1)])
    got = _modes(rt, study=sid, quality="draft", modes=20)
    total = got["total_mass_kg"]
    sums = {axis: sum(m["mass_kg"][axis] for m in got["modes"]) for axis in ("x", "y", "z")}
    print("\nMasa total:", total, "sumas:", sums)
    assert all(value <= total * 1.001 for value in sums.values())
    assert max(sums.values()) > 0.85 * total
    # Una masa encima también cuenta en el total
    tip = _face(geo, 0, 1)
    with_mass = _modes(rt, study=sid, quality="draft", modes=2, masses=[{"kg": 0.5, "faces": [tip]}])
    assert with_mass["total_mass_kg"] == pytest.approx(total + 0.5, rel=0.01)
    assert sum(m["mass_kg"]["z"] for m in with_mass["modes"]) <= with_mass["total_mass_kg"] * 1.001


def test_motion_run_rhythms_nyquist_and_errors(rt, run, add, job):
    """Un giro constante en una simulación da su frecuencia; se dice el límite de muestreo; vieja o borrada se niega."""
    _beam(add, 100.0, 10.0, 10.0, pid="p_giro", name="Barra giratoria")
    jid = run("joints.create", type="revolute", child="p_giro", origin=[0, 0, 0], axis=[0, 1, 0])["joint"]["id"]
    sim = job("motion.simulate", duration=0.2, floor=False, gravity=[0, 0, 0], fps=40,
              initial=[{"joint": jid, "velocity": 3600.0}])
    got = _modes(rt, part="p_giro", free=True, quality="draft", modes=1, run=sim["run"])
    motion = got["motion"]
    assert motion["run"] == sim["run"] and motion["nyquist_hz"] == pytest.approx(20.0, rel=0.15)
    assert motion["sources"] and any(abs(x["frequency_hz"] - 10.0) < 0.5 for x in motion["sources"])
    assert any("muestreada" in w and "mitad" in w for w in got["warnings"])
    # Un movimiento de una sola vez no tiene ritmo: no se inventa una frecuencia.
    once_sim = job("motion.simulate", duration=1.0, floor=False, gravity=[0, 0, 0], fps=40,
                   targets=[{"joint": jid, "kind": "position", "value": 90}])
    once = _modes(rt, part="p_giro", free=True, quality="draft", modes=1, run=once_sim["run"])
    assert once["motion"]["sources"] == [] and "una sola vez" in once["motion"]["note"]
    # Simulación vieja: cambia la densidad de la pieza
    run("parts.set_density", parts=["p_giro"], density=8000)
    assert _error(rt, part="p_giro", free=True, quality="draft", modes=1, run=sim["run"])["code"] == "run_stale"
    run("motion.delete_run", run=sim["run"])
    assert _error(rt, part="p_giro", free=True, quality="draft", modes=1, run=sim["run"])["code"] == "run_not_found"


def test_errors_and_elastomers(rt, run, add):
    """Lo imposible se niega con salida; caucho y TPU salen como borrador con aviso."""
    geo = add(Box(20, 20, 20), material=None, name="Cubo")
    assert _error(rt, part="p_pieza", free=True, quality="draft")["code"] == "material_missing"
    run("parts.set_material", parts=["p_pieza"], material="steel")
    run("fea.create_study", part="p_pieza")
    sid = run("fea.list_studies")["active"]
    assert _error(rt, study=sid, quality="draft")["code"] == "no_fixtures"
    top = _face(geo, 2, 1)
    run("fea.set_fixture", study=sid, faces=[top], kind="slide")
    assert _error(rt, study=sid, quality="draft", masses=[{"kg": 1, "faces": ["f_nada"]}])["code"] == "face_not_found"
    assert _error(rt, study=sid, quality="draft", masses=[{"kg": -1, "faces": [top]}])["code"] == "mass_invalid"
    assert _error(rt, study=sid, quality="draft", sources=[{"name": "motor"}])["code"] == "source_invalid"
    assert _error(rt, study=sid, quality="draft", sources=[{"name": "motor", "rpm": 0}])["code"] == "source_invalid"
    assert _error(rt, study=sid, quality="draft", sources=[{"name": "motor", "rpm": 10, "hz": 10}])["code"] == "source_invalid"
    # Parcialmente sujeta: deja moverse y avisa, no se niega
    partial = _modes(rt, study=sid, quality="draft", modes=1)
    assert partial["rigid_modes"] >= 1 and "totalmente sujeta" in partial["warnings"][0]
    run("parts.set_material", parts=["p_pieza"], material="rubber")
    rubber = _modes(rt, study=sid, quality="draft", modes=1)
    assert rubber["draft"] is True and any("elástico" in w and "borrador" in w for w in rubber["warnings"])


def test_open_mesh_is_refused(rt, run, add):
    """Una pieza de malla abierta no tiene frecuencias fiables."""
    geo = add(Box(30, 20, 10), pid="p_cerrada")
    store = rt.project.geometry
    mesh = store.mesh(geo.id)
    open_mesh = MeshData(mesh.positions, mesh.normals, mesh.indices[:-3], mesh.edges,
                         [("f_todo", 0, len(mesh.indices) - 3)])
    face = Face(id="f_todo", kind="other", area=100.0, center=(15, 0, 0), normal=(0, 0, 1))
    mesh_geo = store.add_mesh(open_mesh, "abierta", faces=[face], closed=False)
    rt.edit("Añadir abierta", lambda doc: (doc.geometries.update({mesh_geo.id: mesh_geo}),
                                          doc.parts.update({"p_abierta": Part(id="p_abierta", name="Abierta", geometry=mesh_geo.id,
                                                                              material="steel", pose=Pose(), home=Pose())})))
    assert _error(rt, part="p_abierta", free=True, quality="draft")["code"] == "mesh_open"


def test_cancel_midway_leaves_no_temp(rt, run, add):
    """Cancelar durante el cálculo para el programa y limpia la carpeta temporal."""
    geo = add(Pos(20, 0, 2) * Box(40, 20, 4) + Pos(2, 0, 20) * Box(4, 20, 40), material="pla", name="Escuadra")
    run("fea.create_study", part="p_pieza")
    run("fea.set_fixture", faces=[_face(geo, 0, -1)])
    info = run("fea.modes", quality="fine", modes=6)
    deadline = time.monotonic() + 60
    while (rt.jobs.get(info.id).progress or 0) < 0.02 and time.monotonic() < deadline:
        time.sleep(0.02)
    run("jobs.cancel", job=info.id)
    assert rt.jobs.wait(info.id, 20).status == "cancelled"
    assert not list((rt.home / "cache").glob("a3d-fea-*"))


def test_safety_does_not_take_a_mode_for_stress(rt, run, add, job):
    """Un resultado de modos no cuenta como cálculo de resistencia en la revisión de riesgos."""
    geo = add(Box(20, 20, 20), material="steel", name="Cubo")
    run("fea.create_study", part="p_pieza")
    sid = run("fea.list_studies")["active"]
    run("fea.set_fixture", study=sid, faces=[_face(geo, 2, -1)])
    got = _modes(rt, study=sid, quality="draft", modes=1)
    assert got["max_von_mises"] is None and got["factor"] is None
    run("safety.set_context", use="Prueba", carries_load=True)
    report = job("safety.review")
    kinds = {r["kind"] for r in report["risks"]}
    assert "low_factor" not in kinds and "no_analysis" in kinds
    assert [r for r in run("fea.list_results") if r["result"] == got["result"]][0]["kind"] == "modes"


def test_result_format_without_shapes_is_unchanged():
    """Sin formas, el archivo A3DR mide y se lee igual que antes; con formas añade cabecera y bloques."""
    nodes = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], float)
    tris = np.array([[0, 1, 2, 0, 1, 2]], np.int64)
    head = {"id": "res_00000000", "summary": {}}
    old = results.encode(head, nodes, np.zeros_like(nodes), [], tris, np.array([0]), ["f_a"])
    decoded = results.decode(old)
    assert "shapes" not in decoded.head and decoded.shapes == []
    assert len(old) == 12 + ((len(b'{"id":"res_00000000","summary":{},"vertices":3,"triangles":4,"faces":["f_a"],"fields":[]}') + 3) // 4 * 4) + 3 * 24 + 4 * 16
    shape = np.array([[0, 0, 1], [0, 0, 0.5], [0, 0, 0]], float)
    new = results.encode(head, nodes, np.zeros_like(nodes), [], tris, np.array([0]), ["f_a"], shapes=[("Modo 1", 10.0, "Hz", shape)])
    got = results.decode(new)
    assert got.head["shapes"] == [{"title": "Modo 1", "value": 10.0, "unit": "Hz"}]
    assert got.shapes[0].max() == pytest.approx(1.0) and len(new) > len(old) + 3 * 12
