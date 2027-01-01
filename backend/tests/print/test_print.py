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
from agent3d.core.models import Part
from agent3d.plugins.print import cabin, explore, gcode, motion, opc, orca, programs
from agent3d.plugins.print.check import Solid, best_orientations, check, rotation, thickness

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


def _one_by_one(s, samples, seed=1):
    """El grosor como en los libros, rayo a rayo (Möller-Trumbore), con las mismas muestras."""
    t, n = len(s.tri), int(min(samples, max(200, 5e7 / len(s.tri))))
    rng = np.random.default_rng(seed)
    each = np.array([start // 3 + rng.integers(count // 3) for _, start, count in s.faces if count >= 3][:n], int)
    pick = np.concatenate([each, rng.choice(t, n, p=s.area / s.area.sum())])
    a, b = np.sqrt(rng.random(len(pick))), rng.random(len(pick))
    p, out = s.tri[pick], []
    for q, u, v, d in zip(p, a, b, -s.normal[pick], strict=True):
        o, e1, e2 = (1 - u) * q[0] + u * (1 - v) * q[1] + u * v * q[2], s.tri[:, 1] - s.tri[:, 0], s.tri[:, 2] - s.tri[:, 0]
        h, to = np.cross(d, e2), o - s.tri[:, 0]
        with np.errstate(divide="ignore", invalid="ignore"):
            det = (e1 * h).sum(1)
            x, y, far = (to * h).sum(1) / det, np.cross(to, e1) @ d / det, (e2 * np.cross(to, e1)).sum(1) / det
            ok = (np.abs(det) > 1e-12) & (x >= 0) & (y >= 0) & (x + y <= 1) & (far > 1e-3) & (s.normal @ d > 0.7)
        out.append(np.where(ok, far, np.inf).min())
    return s.face_of[pick], np.array(out)


def test_the_thickness_is_the_same_as_ray_by_ray():
    s = solid(Pos(40, -90, 200) * (Box(30, 30, 3) + Pos(0, 0, 11.5) * Box(30, 0.6, 20) - Cylinder(5, 40)))
    (face, got), (same, want) = thickness(s, 300), _one_by_one(s, 300)
    assert (face == same).all() and (np.isfinite(got) == np.isfinite(want)).all()
    assert got[np.isfinite(got)] == pytest.approx(want[np.isfinite(want)], abs=1e-9)


def test_an_unchanged_part_is_not_checked_twice(rt, run, monkeypatch):
    from agent3d.plugins import print as plugin

    part = run("forge.create", source='forgedown 1\npart "P" {\n  param alto = 8 mm in 4..12 "Alto"\n  b = add box [30 mm, 20 mm, alto] at [0, 0, 0]\n}')["part"]
    count, real = [], plugin.reviewed
    monkeypatch.setattr(plugin, "reviewed", lambda *a, **k: count.append(1) or real(*a, **k))
    look = lambda **k: rt.jobs.wait(run("print.check", **k).id, 60).result["parts"]  # noqa: E731
    first = look()
    assert look() == first and len(count) == 1
    look(nozzle=0.6)
    assert len(count) == 2, "otra boquilla, otra cuenta"
    run("forge.edit", part=part, params={"alto": 9})
    assert next(iter(look().values()))["size"][2] == 9 and len(count) == 3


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
    job = prensa.bus.execute("print.check", {"parts": list(prensa.project.document.parts)}).job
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
    assert done.result["plates"][0]["layers"] == 200 and done.result["time_s"] > 60 and done.result["filament_g"] > 1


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
    run("parts.set_material", parts=list(everything), material="pla")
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


# --- La impresora siguiendo el archivo --------------------------------------------------------------

HEAD = """; printer_structure = i3
; printable_area = 0x0,200x0,200x200,0x200
; printable_height = 180
; machine_max_speed_x = 100,50
; machine_max_speed_y = 100,50
; machine_max_speed_z = 10
; machine_max_acceleration_x = 1000
; machine_max_acceleration_y = 1000
; machine_max_acceleration_z = 100
; machine_max_jerk_x = 10
; machine_max_jerk_y = 10
; machine_max_jerk_z = 1
; extruder_clearance_radius = 20
; extruder_clearance_height_to_rod = 25
; extruder_clearance_dist_to_rod = 30
; nozzle_height = 4
; filament_max_volumetric_speed = 10
G90
M83
G1 X-40 Y-9 Z5 F6000
G1 X-10 E9
M204 S1000
"""


def tower(x: float, y: float, z0: float, z1: float, step: float = 0.2) -> str:
    """Un cuadrado de 10 mm, relleno, capa a capa."""
    out = []
    for k in range(round((z1 - z0) / step)):
        out.append(f";LAYER_CHANGE\n;HEIGHT:{step}\n;TYPE:Outer wall\nG1 X{x} Y{y} F6000\nG1 Z{z0 + step * (k + 1):.3f} F600")
        out += [f"G1 X{x + (10 if i % 2 == 0 else 0)} Y{y + i * 0.4:.1f} E.3 F3000\nG1 Y{y + (i + 1) * 0.4:.1f} E.01" for i in range(25)]
    return "\n".join(out) + "\n"


def simulated(body: str):
    m, moving, out = motion.follow(HEAD + body, lambda *_: None)
    return m, moving, out, {w["code"]: w for w in out["warnings"]}


def test_motion_timing_matches_hand_calculation():
    """100 mm a 100 mm/s con 1000 mm/s² y salida a 5: acelera y frena 0,095 s y 4,9875 mm por lado."""
    m, moving, out, _ = simulated(";LAYER_CHANGE\nG1 X50 Y50 Z0.2 F6000\nG4 P500\n;TYPE:Outer wall\nG1 X150 Y50 E1 F12000\n")
    assert (m.structure, m.height, m.radius) == ("i3", 180, 20) and moving.layers[0][0] == 0.2
    assert moving.end[-1] - moving.end[-2] == pytest.approx(2 * 0.095 + (100 - 2 * 4.9875) / 100, abs=1e-6), "el límite de la máquina manda sobre lo pedido"
    middle = moving.at(float(moving.end[-2] + moving.end[-1]) / 2)
    assert middle["position"][0] == pytest.approx(100, abs=0.1) and middle["doing"] == "outer_wall" and out["time_by"]["travel"] > 0
    again = motion.Motion.decode(moving.encode())
    assert np.allclose(again.end, moving.end) and np.allclose(again.points, moving.points) and again.layers == [tuple(x) for x in moving.layers]


def test_arcs_do_not_brake_at_every_piece():
    """Media vuelta de radio 20 a 50 mm/s: 62,8 mm sin pararse. Troceada en esquinas tardaría bastante más."""
    _, moving, _, _ = simulated(";LAYER_CHANGE\nG1 X100 Y100 Z.2 F6000\nG4 P100\n;TYPE:Outer wall\nG3 X60 Y100 I-20 J0 E2 F3000\n")
    arc = moving.end[-1] - moving.end[moving.kinds == motion.TRAVEL][-1]
    assert arc == pytest.approx(np.pi * 20 / 50 + 2 * 45 / 1000 / 2 * 0.9, rel=0.01)


def test_structure_comes_from_the_profile_or_the_model():
    kinds = [motion.Machine.read(f"; printer_model = {n}\n" + x).structure for n, x in
             (("Creality K1C", ""), ("Prusa MK4S", ""), ("Otra", "; printer_structure = corexy\n"))]
    assert kinds == ["corexy", "i3", "corexy"]


def test_clean_print_has_no_warnings():
    _, moving, out, codes_ = simulated(tower(50, 50, 0, 6))
    assert codes_ == {} and out["layers"] == 30
    assert [a[2] for a in moving.layers[:-1]] == [b[1] for b in moving.layers[1:]], "las capas cubren todo el tiempo sin huecos"


def test_sees_each_failure():
    assert simulated(tower(195, 50, 0, 1))[3]["out_of_bed"]["layer"] == 1
    # Dos torres, una entera y luego la otra al lado: el cabezal da con la primera.
    beside = simulated(tower(50, 50, 0, 10) + tower(70, 50, 0, 1))[3]
    assert "head_hits" in beside and "nozzle_hits" not in beside and beside["head_hits"]["layer"] == 51
    # A la misma altura en Y pero lejos en X, el cabezal libra; la barra no, si la torre es alta.
    assert set(simulated(tower(10, 50, 0, 10) + tower(150, 50, 0, 1))[3]) == set()
    assert set(simulated(tower(10, 50, 0, 40) + tower(150, 50, 0, 1))[3]) == {"rod_hits"}
    assert "nozzle_hits" in simulated(tower(50, 50, 0, 3) + ";LAYER_CHANGE\nG1 Z1 F600\nG1 X40 Y55 F6000\n;TYPE:Outer wall\nG1 X70 Y55 E1\n")[3]
    air = simulated(tower(50, 50, 0, 3) + tower(100, 100, 3, 4))[3]["in_air"]
    assert air["layer"] == 16 and air["at"][0] >= 100
    fast = simulated(";LAYER_CHANGE\n;TYPE:Outer wall\nG1 X50 Y50 Z.2 F6000\nG1 X150 E40 F6000\n")[3]
    assert fast["flow"]["level"] == "medium"


def slab(x0: float, x1: float, y0: float, y1: float, z: float) -> str:
    """Una capa maciza con su borde y líneas a lo ancho (eje Y)."""
    out = [f";LAYER_CHANGE\n;Z:{z:.2f}\nG1 Z{z:.2f} F600\nG1 X{x0} Y{y0} F6000\n;TYPE:Outer wall"]
    out += [f"G1 X{x} Y{y} E1 F3000" for x, y in ((x1, y0), (x1, y1), (x0, y1), (x0, y0))]
    out.append(";TYPE:Internal solid infill")
    for i in range(round((x1 - x0) / 0.4)):
        out += [f"G1 X{x0 + 0.4 * i:.2f} Y{y0} F6000", f"G1 Y{y1} E.5 F3000"]
    return "\n".join(out) + "\n"


def test_sees_what_hangs_without_support():
    foot = "".join(slab(80, 100, 60, 80, 0.2 * k) for k in range(1, 6))
    arms = simulated(foot + slab(40, 140, 60, 80, 1.2))[3]
    assert set(arms) == {"sagging"} and arms["sagging"]["level"] == "high" and arms["sagging"]["layer"] == 6
    assert "hasta 40 mm" in arms["sagging"]["message"]
    # Un puente de 30 mm entre dos muros lo hace cualquiera; uno de 60, no.
    walls = lambda gap: "".join(slab(60, 80, 40, 50, 0.2 * k) + slab(60, 80, 50 + gap, 60 + gap, 0.2 * k) for k in range(1, 6))  # noqa: E731
    assert set(simulated(walls(30) + slab(60, 80, 40, 90, 1.2))[3]) == set()
    assert set(simulated(walls(60) + slab(60, 80, 40, 120, 1.2))[3]) == {"sagging"}
    # Una pared inclinada 45° se apoya en la capa anterior.
    assert set(simulated("".join(slab(60 + 0.2 * k, 80 + 0.2 * k, 60, 80, 0.2 * k) for k in range(1, 40)))[3]) == set()


def test_simulate_and_machine(acme, run):
    assert acme.jobs.wait(acme.bus.execute("print.simulate", {}).job.id, 30).error["code"] == "slice_missing"
    out = _job(acme, "print.slice", printer="Acme One", parts=["p_rod"])
    assert run("print.machine", slice=out["id"])["time_s"] == 0, "sirve sin haber simulado antes"
    sim = _job(acme, "print.simulate")
    assert sim["slice"] == out["id"], "sin decir cuál, el último que se laminó"
    assert sim["layers"] == 2 and "printer_structure" in sim["machine"]["assumed"] and "no asegura" in sim["note"]
    now = run("print.machine", slice=out["id"], layer=2)
    assert now["layer"] == 2 and 0 < now["time_s"] < sim["time_s"]
    assert acme.bus.execute("print.machine", {"slice": out["id"], "layer": 9}).error["code"] == "layer_missing"
    assert acme.jobs.wait(acme.bus.execute("print.simulate", {"slice": out["id"], "plate": 3}).job.id, 30).error["code"] == "plate_missing"


def test_misspelt_default_profile_falls_back_to_the_closest(monkeypatch):
    def entry(**own):
        return {"own": own, "inherits": "", "includes": [], "instantiation": True}

    fits = {"compatible_printers": ["M"]}
    index = {"V": {"machine": {"M": entry()}, "filament": {},
                   "process": {"0.12mm Fine @X Ender-3": entry(**fits), "0.20mm Standard @X Ender-3": entry(**fits), "0.20mm Standard @X Ender3 Pro": entry()}}}
    monkeypatch.setattr(orca, "_index", lambda exe: index)
    orca.flat.cache_clear()
    assert orca.default_profile("x", "process", "M", "0.20mm Standard @X Ender3") == "0.20mm Standard @X Ender-3"
    assert orca.default_profile("x", "process", "M", "0.12mm Fine @X Ender-3;otro") == "0.12mm Fine @X Ender-3"
    assert orca.default_profile("x", "filament", "M", "PLA") == "PLA"
    orca.flat.cache_clear()


def test_metal_and_screws_start_off_the_bed(prensa, run):
    """La prensa es de metal: la cama empieza vacía y se dice por qué. Lo elegido o hecho de plástico sí entra."""
    out = run("print.parts")
    assert out["included"] == 0 and "p_base" in {p["id"] for p in out["not_printable_material"]}
    assert prensa.bus.execute("print.layout", {}).error["code"] == "nothing_to_print"
    run("parts.set_material", parts=["p_moving"], material="petg")
    run("guide.assign", parts=["p_base"], supply="print")
    run("parts.set_material", parts=["p_screw_1"], material=None)
    assert {r["id"] for r in run("print.parts")["parts"] if r["include"]} == {"p_moving", "p_base"}
    assert "p_screw_1" in run("print.include", parts=["p_screw_1"], how="add")["parts"], "la elección manda"


def test_strings_only_where_the_nozzle_crosses_air():
    """Dos torres de 10 mm a 20 una de otra: el viaje entre ellas cruza 10 mm de aire. Uno dentro de la misma torre no cuenta."""
    def tower(x):
        return f"G1 X{x} Y0 F3000\nG1 X{x + 10} Y0 E1\nG1 X{x + 10} Y10 E1\nG1 X{x} Y10 E1\nG1 X{x} Y0 E1\n"

    head = "M83\n;LAYER_CHANGE\n;TYPE:Outer wall\nG1 Z0.2\n"
    loose = gcode.parse(head + tower(0) + "G1 X5 Y5\n" + tower(20) + "G1 X21 Y1\nG1 X29 Y9\n").info["strings"]
    assert loose["count"] == loose["loose"] == 1 and loose["worst"][0]["air_mm"] == pytest.approx(10, abs=2.5)
    pulled = gcode.parse(head + tower(0) + "G1 X5 Y5\nG1 E-0.8\nG1 X20 Y0\nG1 E0.8\n" + tower(20)).info["strings"]
    assert pulled["count"] == 1 and pulled["loose"] == 0
    away = gcode.parse(head + tower(0) + "G1 X-30 Y5\nG1 X5 Y5\n").info["strings"]  # A limpiarse y volver
    assert away["count"] == 0


@pytest.mark.skipif(sys.platform != "win32" or orca.find(Path.home() / "Agent3D") is None, reason="OrcaSlicer no está instalado")
def test_real_orca_slices_the_bent_shape(prensa, monkeypatch):
    """La barra doblada al revés se lamina de verdad: con soportes bajo la base, y con la base plana sin ellos."""
    monkeypatch.setenv("AGENT3D_ORCA", str(orca.find(Path.home() / "Agent3D")))
    geo = prensa.project.geometry.add(Box(100, 20, 4), "barra")

    def put(doc):
        doc.geometries[geo.id] = geo
        doc.parts["p_barra"] = Part(id="p_barra", name="Barra", geometry=geo.id, material="abs")

    prensa.edit("Barra", put)

    def job(name, **params):
        done = prensa.jobs.wait(prensa.bus.execute(name, params).job.id, 120)
        assert done.status == "done", done.error
        return done.result

    plain = job("print.slice", printer="Bambu Lab A1 0.4 nozzle", parts=["p_barra"])
    made = {}
    for base in ("supported", "flat"):
        moved = job("fea.warp", part="p_barra", quality="draft", compensate=base)["compensation"]["moved_mm"]
        made[base] = job("print.slice", printer="Bambu Lab A1 0.4 nozzle", parts=["p_barra"], supports=base == "supported")
        assert made[base]["compensated"] == ["p_barra"] and made[base]["plates"][0]["layers"] > plain["plates"][0]["layers"] and moved > 0.2
        print(base, moved, made[base]["plates"], made[base]["has_supports"])
    print(plain["plates"])
    assert plain["plates"][0]["strings"]["count"] <= 5  # Una barra maciza no tiene por dónde hacer hilos
    assert "compensated" not in plain and not made["flat"]["has_supports"]


@pytest.mark.parametrize(("printer", "box"), [("Bambu Lab P1S", "closed"), ("Bambu Lab X1E 0.4 nozzle", "heated"), ("Bambu Lab H2D", "heated"), ("Bambu Lab X1 Carbon", "closed"),
                                              ("Bambu Lab A1 0.4 nozzle", "open"), ("Prusa CORE One", "closed"), ("Creality Ender-3 V3 SE", "open"), ("Qidi Q1 Pro", "heated"), ("Bambu Lab P1P", "open")])
def test_box_of_a_printer(tmp_path, printer, box):
    assert cabin.box_of(tmp_path, printer) == box


def test_cabin_air_says_where_it_comes_from(tmp_path):
    air = lambda *a: (lambda v, w: (v, w["from"]))(*cabin.air_for(tmp_path, *a))  # noqa: E731
    assert air("asa", None, "Bambu Lab X1E") == (60, "heated") and air("asa", None, "Bambu Lab P1S") == (55, "closed")
    assert air("abs", 48, "Bambu Lab X1E") == (48, "given") and air("abs", None, "Bambu Lab A1") == (25, "open")
    assert air("pla", None, "Bambu Lab X1E") == (25, "open") and air("abs", None, "") == (25, "unknown")


def test_fan_in_a_file():
    text = "M106 S255\n;LAYER_CHANGE\n;TYPE:Outer wall\nM106 S51\nG1 X1 E1\nM106 P2 S255\n;TYPE:Bridge\nM106 S204\nG1 X2 E1\n;TYPE:Inner wall\nM107\nG1 X3 E1\n"
    assert cabin.fan_in(text) == {"normal": 20, "bridges": 80}
    asa = {"filament_type": ["ASA"], "chamber_temperature": ["0"]}
    seen = cabin.cooling(Path("."), "Bambu Lab P1S", "Generic ASA", asa, [text])
    assert seen["fan_percent"] == 20 and "20 %" in seen["warnings"][0]
    assert not cabin.cooling(Path("."), "Bambu Lab P1S", "Generic PLA", {"filament_type": ["PLA"]}, [text])["warnings"]


@pytest.mark.skipif(sys.platform != "win32" or orca.find(Path.home() / "Agent3D") is None, reason="OrcaSlicer no está instalado")
def test_real_orca_obeys_the_fan(prensa, monkeypatch):
    monkeypatch.setenv("AGENT3D_ORCA", str(orca.find(Path.home() / "Agent3D")))
    params = {"printer": "Bambu Lab P1S 0.4 nozzle", "parts": ["p_moving"], "filament": "Generic ASA"}
    ask = lambda **more: prensa.jobs.wait(prensa.bus.execute("print.slice", {**params, **more}).job.id, 120)  # noqa: E731
    before, off, some = ask(), ask(fan=0), ask(fan=30, fan_bridges=60)
    assert before.status == off.status == some.status == "done", (before.error, off.error, some.error)
    assert before.result["cooling"]["fan_percent"] > 0 and "ASA" in before.result["cooling"]["warnings"][0]
    assert off.result["cooling"]["fan_percent"] == off.result["cooling"]["fan_bridges_percent"] == 0 and not off.result["cooling"]["warnings"]
    assert some.result["cooling"]["fan_percent"] == 30
    assert ask(chamber=60).error["code"] == "chamber_unsupported"


def test_the_roof_of_a_small_lying_hole_needs_no_support(rt, run):
    def needs(d: float) -> dict:
        text = f'forgedown 1\npart "P" {{\n  material petg\n  b = add box [30, 30, 20] at [0, 0, 0]\n  a = cut cylinder d {d} mm h 40 mm at [0, -20, 10] dir [0, 1, 0]\n}}'
        pid = run("forge.create", source=text)["part"]
        return rt.jobs.wait(run("print.check", parts=[pid], material="petg").id, 30).result["parts"][pid]

    small, big = needs(5), needs(14)
    assert not small["needs_supports"] and small["small_holes_mm2"] == pytest.approx(5 * 0.7071 * 30, rel=0.05)
    assert big["needs_supports"] and big["overhang_mm2"] == pytest.approx(14 * 0.7071 * 30, rel=0.05)
    # Una losa en el aire no es un agujero, aunque sea estrecha
    text = 'forgedown 1\npart "P" {\n  material petg\n  b = add box [30, 30, 20] at [0, 0, 0]\n  c = add box [10, 5, 3] at [19, 0, 17]\n}'
    pid = run("forge.create", source=text)["part"]
    assert rt.jobs.wait(run("print.check", parts=[pid], material="petg").id, 30).result["parts"][pid]["needs_supports"]


def test_a_thin_wall_seen_only_by_a_coarse_mesh_is_measured_again(rt, run):
    """Un aro de 0,5 mm: con la malla gruesa parece de menos de 0,3, más fino que la boquilla."""
    geo = rt.project.geometry.add(Cylinder(40, 30) - Cylinder(39.5, 30), "aro")

    def put(doc):
        doc.geometries[geo.id] = geo
        doc.parts["p_aro"] = Part(id="p_aro", name="Aro", geometry=geo.id, material="pla")

    rt.edit("Añadir", put)
    coarse = check(Solid(rt.project.geometry.mesh(geo.id, "draft")), UP, **ARGS)
    assert coarse["min_thickness_mm"] < 0.38, "si la malla gruesa ya acierta, esta prueba no prueba nada"
    seen = rt.jobs.wait(run("print.check").id, 60).result["parts"]["p_aro"]
    assert 0.45 < seen["min_thickness_mm"] < 0.55
    assert [w["level"] for w in seen["warnings"] if w["code"] == "thin_wall"] == ["medium"]
