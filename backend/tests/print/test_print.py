from __future__ import annotations

import json
import struct
import sys
import zipfile
from pathlib import Path

import numpy as np
import pytest
from build123d import Box, Cylinder, Pos

from agent3d.core.geometry import GeometryStore
from agent3d.plugins.print import explore, gcode, opc, orca, programs
from agent3d.plugins.print.check import Solid, best_orientations, check, rotation

ARGS = {"material": "pla", "nozzle": 0.4, "layer": 0.2, "limit": 45, "bed": (256, 256, 256)}
UP = [0, 0, 0, 1]


def solid(shape):
    store = GeometryStore()
    g = store.add(shape)
    return Solid(store.mesh(getattr(g, "id", g), "draft"))


def codes(result):
    return {w["code"]: w["level"] for w in result["warnings"]}


def test_box_is_clean():
    r = check(solid(Box(30, 20, 10)), UP, **ARGS)
    assert r["warnings"] == [] and r["volume_cm3"] == 6 and r["contact_mm2"] == 600 and r["min_thickness_mm"] == 10


def test_t_shape_overhang_and_orientation():
    s = solid(Box(10, 10, 30) + Pos(0, 0, 17.5) * Box(60, 10, 5))
    r = check(s, UP, **ARGS)
    assert r["overhang_mm2"] == pytest.approx(500, rel=0.01)  # (60-10)*10
    assert codes(r)["overhang"] == "high"
    best = best_orientations(s, 45, 0.2)[0]
    assert best["overhang"] == 0 and best["contact"] > 500


@pytest.mark.parametrize(("wall", "level"), [(0.3, "high"), (0.6, "medium"), (1.2, None)])
def test_thin_wall(wall, level):
    r = check(solid(Box(30, 30, 3) + Pos(0, 0, 11.5) * Box(30, wall, 20)), UP, **ARGS)
    assert codes(r).get("thin_wall") == level
    assert r["min_thickness_mm"] == pytest.approx(min(wall, 3), abs=0.01)


def test_other_risks():
    assert codes(check(solid(Box(300, 20, 5)), UP, **ARGS))["too_big"] == "high"
    assert codes(check(solid(Box(180, 120, 5)), UP, **{**ARGS, "material": "abs"}))["warping"] == "high"
    assert "warping" not in codes(check(solid(Box(180, 120, 5)), UP, **ARGS))
    assert "slender" in codes(check(solid(Cylinder(4, 100)), UP, **ARGS))
    assert "unstable" in codes(check(solid(Box(10, 10, 20) + Pos(30, 0, 12.5) * Box(70, 10, 5)), UP, **ARGS))


GCODE = """; estimated printing time (normal mode) = 1h 2m 3s
G90
M83
;LAYER_CHANGE
;Z:0.2
;HEIGHT:0.2
;TYPE:Outer wall
;WIDTH:0.45
G1 Z0.2
G1 X0 Y0 F9000
G1 X10 Y0 E0.5
G1 E-0.8
G1 X20 Y0
G1 E0.8
G3 X0 Y0 I-10 J0 E1
;LAYER_CHANGE
;TYPE:Support
G1 Z0.4
G1 X5 Y5 E.2
; filament used [g] = 1.50, 0.25
"""


def test_gcode():
    t = gcode.parse(GCODE)
    assert [(z, n) for z, _, n in t.layers][1] == (0.4, 1) and len(t.layers) == 2
    assert t.info["time_s"] == 3723 and t.info["filament_g"] == 1.75
    arc = t.segments[1 : t.layers[0][2]]
    assert np.allclose(np.hypot(arc[:, 3] - 10, arc[:, 4]), 10, atol=1e-3) and arc[:, 4].max() > 9.9, "G3 va por arriba"
    assert t.segments[0, 6] == pytest.approx(0.45) and gcode.TYPES[t.kinds[-1]] == "support"
    raw = t.encode()
    size = struct.unpack("<II", raw[4:12])[1]
    head = json.loads(raw[12 : 12 + size])
    assert len(raw) == 12 + size + head["segments"] * 33
    assert len(gcode.parse("").segments) == 0


def test_commands(prensa, run):
    out = run("print.orient", parts=["p_base"])
    assert out["p_base"]["options"][0]["overhang"] <= out["p_base"]["options"][-1]["overhang"] + 1e9
    plate = run("print.layout", parts=["p_base", "p_moving"])
    for pid, pose in plate["poses"].items():
        part = prensa.project.document.parts[pid]
        pts = prensa.project.geometry.mesh(part.geometry, "draft").positions @ rotation(pose["quat"]).T + pose["position"]
        assert abs(pts[:, 2].min()) < 1e-3, "apoya en la cama"
    run("project.undo")
    assert "print" not in prensa.project.document.ext


def test_check_job(prensa, run):
    job = prensa.bus.execute("print.check", {}).job
    done = prensa.jobs.wait(job.id, 60)
    assert done.status == "done", done.error
    assert len(done.result["parts"]) == len(prensa.project.document.parts) and done.result["parts"]["p_base"]["material_assumed"]


def test_without_slicer(prensa, monkeypatch, tmp_path):
    monkeypatch.setenv("AGENT3D_ORCA", str(tmp_path / "nada.exe"))
    r = prensa.bus.execute("print.profiles", {})
    assert r.error["code"] == "slicer_missing"
    assert prensa.bus.execute("print.slicer", {}).result["download"]["bytes"] > 0
    assert not prensa.bus.execute("print.install_slicer", {}, actor="agent").ok, "descargar exige permiso"


@pytest.mark.parametrize("raw", [b"", b"ZCRO", b"ZCRO" + bytes(16), b"ZCRO" + struct.pack("<IQI", 2, 4, 0) + b"abcd", b"PK" + bytes(40)])
def test_packed_profiles_reject_garbage(tmp_path, raw):
    (tmp_path / "x.opc").write_bytes(raw)
    with pytest.raises(ValueError):
        opc.read(tmp_path / "x.opc")


def test_slice_with_a_stand_in(prensa, monkeypatch, tmp_path):
    """Un programa falso con la misma línea de comandos: comprueba perfiles, herencia y lectura, no la calidad del laminado."""
    root = tmp_path / "resources" / "profiles"
    (root / "Acme").mkdir(parents=True)
    names = {"machine": ("base", "Acme One"), "process": ("pbase", "Fina"), "filament": ("fbase", "PLA Acme")}
    (root / "Acme.json").write_text(json.dumps({f"{k}_list": [{"name": n, "sub_path": f"{n}.json"} for n in v] for k, v in names.items()}))
    extra = {"machine": {"printable_area": ["0x0", "200x0", "200x180", "0x180"], "printable_height": "150", "default_print_profile": "Fina",
                         "default_filament_profile": ["PLA Acme"]},
             "process": {"compatible_printers": ["Acme One"], "wall_loops": "2"}, "filament": {"compatible_printers": ["Acme One"]}}
    for kind, (base, name) in names.items():
        (root / "Acme" / f"{base}.json").write_text(json.dumps({"name": base, **extra[kind]}))
        (root / "Acme" / f"{name}.json").write_text(json.dumps({"name": name, "inherits": base, "instantiation": "true"}))
    exe = tmp_path / "orca.exe"
    exe.write_text("")
    monkeypatch.setenv("AGENT3D_ORCA", str(exe))
    seen = {}

    def fake(self, args, *, cwd, on_line=None, **_):
        seen["process"] = json.loads(Path(args[2].split(";")[1]).read_text("utf-8"))
        seen["stl"] = [a for a in args if a.endswith(".stl")]
        with zipfile.ZipFile(cwd / "salida.gcode.3mf", "w") as z:
            z.writestr("Metadata/plate_1.gcode", GCODE)
        return 0, ""

    monkeypatch.setattr("agent3d.core.jobs.JobContext.run_process", fake)
    prof = prensa.bus.execute("print.profiles", {"printer": "Acme One"}).result
    assert prof["bed"] == [200, 180, 150] and prof["processes"] == ["Fina"] and prof["filaments"] == ["PLA Acme"]
    job = prensa.bus.execute("print.slice", {"printer": "Acme One", "parts": ["p_base"], "supports": True, "infill": 30}).job
    done = prensa.jobs.wait(job.id, 60)
    assert done.status == "done", done.error
    assert seen["process"]["enable_support"] == "1" and seen["process"]["sparse_infill_density"] == "30%" and seen["process"]["wall_loops"] == "2"
    assert len(seen["stl"]) == 1 and done.result["plates"][0]["layers"] == 2 and done.result["has_supports"] and Path(done.result["file"]).is_file()
    assert not list((prensa.home / "cache").glob("a3d-print-*")), "no deja restos"
    small = {"machine": {**extra["machine"], "printable_height": "5"}}
    (root / "Acme" / "base.json").write_text(json.dumps({"name": "base", **small["machine"]}))
    for cached in (orca._index, orca.flat):
        cached.cache_clear()
    done = prensa.jobs.wait(prensa.bus.execute("print.slice", {"printer": "Acme One", "parts": ["p_base"]}).job.id, 60)
    assert done.error["code"] == "too_big" and done.error["details"]["parts"][0]["part"] == "p_base"


@pytest.mark.skipif(sys.platform != "win32" or orca.find(Path.home() / "Agent3D") is None, reason="OrcaSlicer no está instalado")
def test_real_orca(prensa, monkeypatch):
    monkeypatch.setenv("AGENT3D_ORCA", str(orca.find(Path.home() / "Agent3D")))
    job = prensa.bus.execute("print.slice", {"printer": "Bambu Lab A1 0.4 nozzle", "parts": ["p_moving"]}).job
    done = prensa.jobs.wait(job.id, 120)
    assert done.status == "done", done.error
    assert done.result["plates"][0]["layers"] == 201 and done.result["time_s"] > 60 and done.result["filament_g"] > 1


@pytest.mark.skipif(sys.platform != "win32" or orca.find(Path.home() / "Agent3D") is None, reason="OrcaSlicer no está instalado")
def test_real_orca_heats_the_plate_the_printer_has(prensa, monkeypatch):
    """Sin decirle la cama, Orca supone «Cool Plate»: el PLA de una A1 salía a 35 °C en vez de 65, y el PETG no se podía laminar."""
    monkeypatch.setenv("AGENT3D_ORCA", str(orca.find(Path.home() / "Agent3D")))
    params = {"printer": "Bambu Lab A1 0.4 nozzle", "parts": ["p_moving"]}
    for filament, heat in (("Bambu PLA Basic @BBL A1", 65), ("Bambu PETG Basic @BBL A1", 70)):
        done = prensa.jobs.wait(prensa.bus.execute("print.slice", {**params, "filament": filament}).job.id, 120)
        assert done.status == "done", done.error
        assert (done.result["plate"], done.result["bed_temperature"]) == ("Textured PEI Plate", heat)
        with zipfile.ZipFile(done.result["file"]) as z:
            text = next(z.read(n).decode() for n in z.namelist() if n.endswith(".gcode"))
        assert f"M190 S{heat}" in text
    bad = prensa.jobs.wait(prensa.bus.execute("print.slice", {**params, "filament": "Bambu PETG Basic @BBL A1", "plate": "Cool Plate"}).job.id, 60)
    assert bad.error["code"] == "plate_unsupported" and "Textured PEI Plate" in bad.error["details"]["plates"]


@pytest.mark.skipif(orca.find(Path.home() / "Agent3D") is None, reason="OrcaSlicer no está instalado")
def test_every_packed_vendor_is_readable():
    root = orca.find(Path.home() / "Agent3D").parent / "resources" / "profiles"
    for path in root.glob("*.opc"):
        assert opc.read(path)["machine"] or path.stem == "OrcaFilamentLibrary", path.stem


def test_what_is_printed_is_shared(prensa, run):
    """La elección vive en el proyecto: la ven igual la persona y la IA, y lo comprado empieza fuera."""
    everything = set(prensa.project.document.parts)
    assert set(run("print.layout")["poses"]) == everything
    run("guide.assign", parts=["p_base"], supply="buy")
    assert set(run("print.layout")["poses"]) == everything - {"p_base"}
    row = next(r for r in run("print.parts")["parts"] if r["id"] == "p_base")
    assert not row["include"] and not row["chosen"] and row["supply"] == "buy"
    assert set(run("print.include", parts=["p_base"], how="add")["parts"]) == everything  # la elección manda
    assert run("print.include", parts=["p_moving"], how="only", actor="agent")["parts"] == ["p_moving"]
    assert run("print.include", how="remove")["parts"] == []
    assert prensa.bus.execute("print.layout", {}).error["code"] == "nothing_to_print"
    assert set(run("print.layout", parts=["p_base"])["poses"]) == {"p_base"}
    run("project.undo")
    assert set(run("print.layout")["poses"]) == {"p_moving"}
    run("parts.set_visible", parts=["p_moving"], visible=False)
    assert run("print.parts")["included"] == 0
    run("parts.show_all")
    run("print.orient", parts=["p_moving"])
    run("print.include", how="default")
    assert set(prensa.project.document.ext["print"]) == {"quat"} and set(run("print.layout")["poses"]) == everything - {"p_base"}


# --- Buscar la mejor impresión ------------------------------------------------------------------


@pytest.fixture
def acme(prensa, monkeypatch, tmp_path):
    """Un laminador falso que responde como uno de verdad: más paredes o relleno, más gramos y tiempo; capa más gruesa, menos tiempo."""
    root = tmp_path / "resources" / "profiles"
    (root / "Acme").mkdir(parents=True)
    data = {"machine": ("Acme One", {"printable_area": ["0x0", "250x0", "250x250", "0x250"], "printable_height": "250", "default_print_profile": "Normal", "max_layer_height": ["0.28"],
                                     "default_filament_profile": ["PLA Acme"], "nozzle_diameter": ["0.4"]}),
            "process": ("Normal", {"compatible_printers": ["Acme One"], "wall_loops": "2", "layer_height": "0.2", "sparse_infill_density": "15%", "support_type": "tree(auto)"}),
            "filament": ("PLA Acme", {"compatible_printers": ["Acme One"], "filament_density": ["1.24"]})}
    (root / "Acme.json").write_text(json.dumps({f"{k}_list": [{"name": n, "sub_path": f"{n}.json"}] for k, (n, _) in data.items()}))
    for name, own in data.values():
        (root / "Acme" / f"{name}.json").write_text(json.dumps({"name": name, **own, "instantiation": "true"}))
    exe = tmp_path / "orca.exe"
    exe.write_text("")
    monkeypatch.setenv("AGENT3D_ORCA", str(exe))
    prensa.calls = []

    def fake(self, args, *, cwd, on_line=None, **_):
        p = json.loads(Path(args[2].split(";")[1]).read_text("utf-8"))
        prensa.calls.append(p)
        walls, infill, layer = int(p["wall_loops"]), int(p["sparse_infill_density"].rstrip("%")), float(p["layer_height"])
        grams = 10 + 4 * walls + 0.6 * infill
        text = GCODE.replace("1h 2m 3s", f"{int(grams * 60 * 0.2 / layer)}s").replace("1.50, 0.25", str(grams))
        with zipfile.ZipFile(cwd / "salida.gcode.3mf", "w") as z:
            z.writestr("Metadata/plate_1.gcode", text)
        return 0, ""

    monkeypatch.setattr("agent3d.core.jobs.JobContext.run_process", fake)
    return prensa


def _job(rt, name, **params):
    r = rt.bus.execute(name, params)
    assert r.ok, r.error
    done = rt.jobs.wait(r.job.id, 90)
    assert done.status == "done", done.error
    return done.result


def test_explore_compares_and_choose_applies(acme, run):
    out = _job(acme, "print.explore", printer="Acme One", parts=["p_moving"])
    options = out["options"]
    assert len(options) == 3 and options[0]["recommended"] and out["within_limits"] and len(acme.calls) == len(out["tested"]) <= 10
    assert max(t["strength"] for t in out["tested"]) == 100
    for o in options[1:]:  # Quien se llama «más rápida» o «más resistente» lo es de verdad.
        if o["kind"] == "other":
            continue
        key, sign = {"fast": ("time_s", 1), "light": ("filament_g", 1), "strong": ("strength", -1)}[o["kind"]]
        assert sign * o[key] <= min(sign * t[key] for t in out["tested"]) + 0.03 * abs(o[key]) and sign * o[key] < sign * options[0][key]
    assert len(list((acme.home / "exportes").glob("*.3mf"))) == 3, "solo quedan los archivos que se enseñan"
    assert "print" not in acme.project.document.ext, "buscar no cambia el diseño"
    full = run("print.options")
    assert not full["stale"] and full["chosen"] is None and full["options"][0]["quats"]
    strong = next(o for o in options if o["kind"] == "strong")
    done = run("print.choose", option=strong["id"])
    assert done["recipe"]["walls"] == strong["walls"] and run("print.options")["chosen"] == strong["id"]
    acme.calls.clear()
    _job(acme, "print.slice", parts=["p_moving"])  # Sin decir nada usa la receta elegida.
    assert int(acme.calls[0]["wall_loops"]) == strong["walls"]
    run("project.undo")
    assert run("print.options")["chosen"] is None


def test_explore_respects_limits(acme):
    free = _job(acme, "print.explore", printer="Acme One", parts=["p_moving"], goal="strong")
    grams = sorted(t["filament_g"] for t in free["tested"])
    tight = _job(acme, "print.explore", parts=["p_moving"], goal="strong", max_grams=grams[1] + 0.1)
    assert tight["within_limits"] and all(o["filament_g"] <= grams[1] + 0.1 and not o["over"] for o in tight["options"])
    none = _job(acme, "print.explore", parts=["p_moving"], goal="strong", max_grams=1)
    assert not none["within_limits"] and none["options"][0]["over"] == ["material"] and none["options"][0]["filament_g"] <= grams[0] * 1.1
    assert "No cumple el tope" in none["options"][0]["why"]


def test_pull_direction_turns_the_layers(acme):
    """Tirando a lo largo de la palanca, la postura resistente no puede apilar las capas en esa dirección."""
    out = _job(acme, "print.explore", printer="Acme One", parts=["p_rod"], pull={"p_rod": [0, 1, 0]}, goal="strong")
    assert out["load"] == {"p_rod": "told"} and out["strength_basis"] == "told"
    bad = acme.bus.execute("print.explore", {"parts": ["p_rod"], "pull": {"p_rod": [0, 0, 0]}})
    assert acme.jobs.wait(bad.job.id, 30).error["code"] == "direction_zero"


def test_layers_factor():
    along, across = explore.Work("told", np.array([1.0, 0, 0])), np.eye(3)
    assert along.layers(across[0]) == pytest.approx(explore.BOND) and along.layers(across[2]) == 1
    pulled = explore.Work("study", stress=np.array([np.diag([10.0, 0, 0])]))
    assert pulled.layers(across[0]) == pytest.approx(explore.BOND) and pulled.layers(across[1]) == 1
    assert explore.Work("unknown").layers(across[0]) == 1


def test_stale_and_missing_options(acme, run):
    assert run("print.options")["options"] == []
    assert acme.bus.execute("print.choose", {}).error["code"] == "no_options"
    _job(acme, "print.explore", printer="Acme One", parts=["p_rod"], tries=3)
    assert acme.bus.execute("print.choose", {"option": "nada"}).error["code"] == "option_not_found"
    run("parts.delete", parts=["p_rod"])
    assert run("print.options")["stale"] and acme.bus.execute("print.choose", {}).error["code"] == "options_stale"


def test_setup_is_shared_and_remembered(acme, run):
    missing = acme.jobs.wait(acme.bus.execute("print.slice", {"parts": ["p_rod"]}).job.id, 30)
    assert missing.error["code"] == "printer_missing"
    run("print.setup", printer="Acme One", infill=40)
    assert run("print.setup", walls=5)["recipe"] == {"printer": "Acme One", "infill": 40, "walls": 5}
    out = _job(acme, "print.slice", parts=["p_rod"])
    assert acme.calls[-1]["sparse_infill_density"] == "40%" and not out["printer_remembered"]
    assert run("print.setup", reset=True)["recipe"] == {"printer": "Acme One"}
    assert not acme.bus.execute("print.setup", {"printer": "No existe"}).ok
    acme.project.document.ext.pop("print")
    assert _job(acme, "print.slice", parts=["p_rod"])["printer_remembered"], "otro proyecto, misma impresora: se propone y se avisa"


def test_open_asks_first_and_never_guesses(acme, run, monkeypatch, tmp_path):
    exe, opened = tmp_path / "bambu-studio.exe", []
    exe.write_text("")
    monkeypatch.setattr(programs, "find", lambda home: [{"id": "bambu", "name": "Bambu Studio", "path": str(exe), "keeps_settings": True, "ours": False}])
    monkeypatch.setattr(programs, "launch", lambda e, f: opened.append((e, f)))
    assert acme.bus.execute("print.open", {"program": "bambu"}, actor="agent").error["code"] == "confirmation_required"
    assert acme.bus.execute("print.open", {"program": "cura"}).error["code"] == "program_missing"
    assert acme.bus.execute("print.open", {"program": "bambu"}).error["code"] == "slice_missing"
    assert acme.bus.execute("print.open", {"program": "bambu", "slice": "../../x"}).error["code"] == "slice_missing"
    _job(acme, "print.explore", printer="Acme One", parts=["p_rod"], tries=3)
    run("print.choose")
    assert run("print.open", program="bambu")["settings_included"] and not opened[0][1].name.endswith(".gcode.3mf") and opened[0][1].is_file()


def test_old_bench_name_still_opens(prensa, run):
    run("view.set", mode="print")
    assert prensa.project.session.mode == "produce"
