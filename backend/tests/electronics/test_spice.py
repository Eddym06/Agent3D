"""ngspice contra cuentas hechas a mano, el proceso aparte con uno de mentira y el comando del bus."""

from __future__ import annotations

import io
import json
import math
import os
import subprocess

import pytest

from agent3d.core.errors import A3DError
from agent3d.plugins.electronics import spice


@pytest.fixture(scope="session")
def ngspice():
    if not os.environ.get("AGENT3D_NGSPICE"):
        pytest.skip("Falta AGENT3D_NGSPICE: no se prueba ngspice")
    try:
        return spice.find()
    except A3DError as exc:
        pytest.skip(f"No hay biblioteca de ngspice: {exc.message}")


def curve_at(curve, x):
    xs, ys = curve["x"], curve["y"]
    for x0, y0, x1, y1 in zip(xs, ys, xs[1:], ys[1:], strict=False):
        if x0 <= x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return ys[-1]


DIVIDER = "divisor\nV1 in 0 DC 10\nR1 in out 1k\nR2 out 0 1k\n.op\n.end"


# --- Dónde está la biblioteca -------------------------------------------------------------------

def test_find_uses_the_variable_and_says_when_it_is_missing(monkeypatch, tmp_path):
    library = tmp_path / "ngspice.dll"
    library.write_bytes(b"x")
    monkeypatch.setenv("AGENT3D_NGSPICE", str(library))
    assert spice.find() == library
    monkeypatch.setenv("AGENT3D_NGSPICE", str(tmp_path))
    assert spice.find() == library
    monkeypatch.setattr(spice, "_known_places", lambda: [])
    monkeypatch.setenv("AGENT3D_NGSPICE", str(tmp_path / "no_existe.dll"))
    error = pytest.raises(A3DError, spice.find).value
    assert error.code == "ngspice_missing" and error.status == 409 and "AGENT3D_NGSPICE" in (error.hint or "")
    monkeypatch.setattr(spice, "_known_places", lambda: [library])
    assert spice.find() == library  # Si la variable no vale, sigue buscando en KiCad.
    monkeypatch.delenv("AGENT3D_NGSPICE")
    monkeypatch.setattr(spice, "_known_places", lambda: [])
    error = pytest.raises(A3DError, spice.find).value
    assert error.code == "ngspice_missing" and "KiCad" in (error.hint or "")


def test_kicad_places_follow_each_system(monkeypatch, tmp_path):
    monkeypatch.delenv("AGENT3D_NGSPICE", raising=False)
    monkeypatch.setattr(spice.platform, "system", lambda: "Darwin")
    mac = [str(p) for p in spice._known_places()]
    assert any("KiCad.app" in p and p.endswith(".dylib") for p in mac)
    monkeypatch.setattr(spice.platform, "system", lambda: "Linux")
    linux = [str(p) for p in spice._known_places()]
    assert any(p.endswith("libngspice.so") or p.endswith("libngspice.so.0") for p in linux)
    monkeypatch.setattr(spice.platform, "system", lambda: "Windows")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    library = tmp_path / "Programs/KiCad/10.0/bin/ngspice.dll"
    library.parent.mkdir(parents=True)
    library.write_bytes(b"x")
    assert spice.find() == library


# --- Cuentas a mano -----------------------------------------------------------------------------

def test_divider_by_hand(ngspice):
    out = spice.run(DIVIDER, ["v(out)", "i(v1)"], timeout=5)
    assert out["engine"].startswith("ngspice-") and out["warnings"] == []
    assert "no una certificación" in out["note"]
    analysis = out["analyses"][0]
    assert analysis["analysis"] == "op"
    assert analysis["curves"]["v(out)"] == {"unit": "V", "value": pytest.approx(5.0, abs=1e-9)}
    assert analysis["curves"]["i(v1)"]["unit"] == "A"
    assert analysis["curves"]["i(v1)"]["value"] == pytest.approx(-5e-3, abs=1e-9)
    assert out["curves"]["v(out)"] == analysis["curves"]["v(out)"]
    # Sin sondas salen todos los nudos y las corrientes de las fuentes.
    everything = spice.run(DIVIDER, [], timeout=5)["analyses"][0]["curves"]
    assert set(everything) == {"v(in)", "v(out)", "i(v1)"}
    numeric = spice.run("nada\nV1 1 0 DC 5\n.op\n.end", ["v(1)"], timeout=5)
    assert numeric["curves"]["v(1)"]["value"] == pytest.approx(5.0)


def test_capacitor_charge_reaches_tau(ngspice):
    net = "carga\nV1 in 0 PULSE(0 5 0 1n 1n 10 20m)\nR1 in out 1k\nC1 out 0 1u\n.tran 0.05m 5m\n.end"
    curve = spice.run(net, ["v(out)"], timeout=5)["analyses"][0]["curves"]["v(out)"]
    assert curve["unit"] == "V" and curve["x_unit"] == "s" and not curve["reduced"]
    assert curve_at(curve, 0.001) == pytest.approx(5 * (1 - math.exp(-1)), abs=0.02)
    assert curve_at(curve, 0.005) == pytest.approx(5 * (1 - math.exp(-5)), abs=0.01)


def test_rlc_rings_at_its_frequency_and_damps(ngspice):
    """R = 10 Ω, L = 10 mH, C = 1 µF: ω0 = 10 000 rad/s, α = 500 rad/s y ωd = √(ω0² − α²)."""
    net = "rlc\nV1 in 0 PULSE(0 5 0 1n 1n 10 20m)\nR1 in a 10\nL1 a out 10m\nC1 out 0 1u\n.tran 2u 1.4m\n.end"
    curve = spice.run(net, ["v(out)"], timeout=5)["analyses"][0]["curves"]["v(out)"]
    x, y = curve["x"], curve["y"]
    peaks = [(x[i], y[i]) for i in range(1, len(y) - 1) if y[i] > y[i - 1] and y[i] >= y[i + 1]]
    assert len(peaks) >= 2
    omega0, alpha = 1 / math.sqrt(0.01 * 1e-6), 10 / (2 * 0.01)
    omega = math.sqrt(omega0**2 - alpha**2)
    first = 5 * (1 + math.exp(-alpha * math.pi / omega))
    second = 5 * (1 + math.exp(-alpha * 3 * math.pi / omega))
    assert peaks[0][1] == pytest.approx(first, rel=0.005) and peaks[0][0] == pytest.approx(math.pi / omega, abs=1e-5)
    assert peaks[1][1] == pytest.approx(second, rel=0.01)
    measured_hz = 1 / (peaks[1][0] - peaks[0][0])
    assert measured_hz == pytest.approx(omega / (2 * math.pi), rel=0.02)
    damping = (peaks[1][1] - 5) / (peaks[0][1] - 5)
    assert damping == pytest.approx(math.exp(-alpha * 2 * math.pi / omega), rel=0.03)


def test_diode_follows_shockley(ngspice):
    net = "diodo\nV1 in 0 DC 5\nR1 in a 1k\nD1 a 0 DMOD\n.model DMOD D(IS=1e-14 N=1)\n.op\n.end"
    curves = spice.run(net, ["v(a)", "i(v1)"], timeout=5)["analyses"][0]["curves"]
    volts = curves["v(a)"]["value"]
    current = -curves["i(v1)"]["value"]
    vt = 1.380649e-23 * 300.15 / 1.602176634e-19
    low, high = 0.0, 1.0
    for _ in range(100):
        middle = (low + high) / 2
        if middle + 1000 * 1e-14 * (math.exp(middle / vt) - 1) < 5:
            low = middle
        else:
            high = middle
    expected = (low + high) / 2
    assert volts == pytest.approx(expected, abs=0.005)
    assert current == pytest.approx((5 - volts) / 1000, abs=1e-5)
    assert current == pytest.approx(1e-14 * (math.exp(volts / vt) - 1), rel=0.01)
    assert curves["i(v1)"]["unit"] == "A"


def test_ac_filter_magnitude_and_phase(ngspice):
    net = "filtro\nV1 in 0 AC 1\nR1 in out 1k\nC1 out 0 159.155n\n.ac dec 20 10 100k\n.end"
    analysis = spice.run(net, ["v(out)"], timeout=5)["analyses"][0]
    assert analysis["analysis"] == "ac"
    curve = analysis["curves"]["v(out)"]
    assert curve["unit"] == "V" and curve["x_unit"] == "Hz" and len(curve["phase_deg"]) == len(curve["y"])
    for hz, magnitude, phase in ((10, 1 / math.sqrt(1 + 0.01**2), -math.degrees(math.atan(0.01))),
                                 (1000, 1 / math.sqrt(2), -45.0),
                                 (10000, 1 / math.sqrt(1 + 10**2), -math.degrees(math.atan(10)))):
        index = min(range(len(curve["x"])), key=lambda i: abs(curve["x"][i] - hz))
        assert curve["x"][index] == pytest.approx(hz, rel=1e-9)
        assert curve["y"][index] == pytest.approx(magnitude, rel=1e-4)
        assert curve["phase_deg"][index] == pytest.approx(phase, abs=0.01)


def test_dc_sweep_and_saved_resistor_current(ngspice):
    net = "barrido\nV1 in 0 DC 0\nR1 in out 1k\nR2 out 0 1k\n.dc V1 0 10 2\n.end"
    curve = spice.run(net, ["v(out)"], timeout=5)["analyses"][0]
    assert curve["analysis"] == "dc" and curve["curves"]["v(out)"]["x_unit"] == "V"
    values = curve["curves"]["v(out)"]
    assert values["x"] == [pytest.approx(x) for x in (0, 2, 4, 6, 8, 10)]
    assert values["y"] == [pytest.approx(x / 2) for x in (0, 2, 4, 6, 8, 10)]
    net = "corriente\nV1 in 0 DC 10\nR1 in out 1k\nR2 out 0 1k\n.save all @r1[i]\n.op\n.end"
    resistor = spice.run(net, ["@r1[i]"], timeout=5)["analyses"][0]["curves"]["@r1[i]"]
    assert resistor == {"unit": "A", "value": pytest.approx(5e-3, abs=1e-9)}


def test_more_points_are_reduced_without_losing_the_peak(ngspice):
    data = [0.0] * 3000
    data[111], data[2222] = 7.0, -3.0
    index = spice._reduce_indices(data)
    assert len(index) <= spice.MAX_POINTS and index[0] == 0 and index[-1] == 2999
    assert 111 in index and 2222 in index
    net = "rlc_largo\nV1 in 0 PULSE(0 5 0 1n 1n 10 20m)\nR1 in a 10\nL1 a out 10m\nC1 out 0 1u\n.tran 0.5u 1.2m\n.end"
    curve = spice.run(net, ["v(out)"], timeout=5)["analyses"][0]["curves"]["v(out)"]
    assert curve["reduced"] and len(curve["y"]) <= spice.MAX_POINTS
    assert curve["points"] > spice.MAX_POINTS and "max_error" in curve
    first_peak = max(value for time, value in zip(curve["x"], curve["y"], strict=True) if 0.00025 < time < 0.00045)
    assert first_peak == pytest.approx(9.272, rel=0.01)


# --- Lo prohibido y lo que falla ----------------------------------------------------------------

@pytest.mark.parametrize("bad", [
    "malo\nV1 in 0 DC 5\n.include /etc/passwd\n.op\n.end",
    "malo\nV1 in 0 DC 5\n.lib modelos.lib\n.op\n.end",
    "malo\nV1 in 0 DC 5\n.control\nshell rm -rf /\n.endc\n.op\n.end",
    "malo\nV1 in 0 DC 5\n  .CONTROL\n.end",
    "malo\nV1 in 0 DC 5\nshell echo hola\n.op\n.end",
    *(f"malo\nV1 in 0 DC 5\n{line}\n.op\n.end" for line in (
        "*#set x=1", "  *# set x=1", "*ng_script", ".controlx", ".CONTROLES", ".includex otro.cir", ".inc otro.cir", ".libreria x", ".meas tran a max v(in)",
        ".op2", "A1 [in] [out] m1", ".model m1 filesource(amploffset=[0])", "V2 a 0 pwl file=datos.txt", "B1 a 0 V=\"x\"", "R1 a 0 `x`", "R1 a\\b 0 1k",
        "N1 a 0 mod", ".options ngdebug", ".options sourcepath=x", "alter r1 = 2", "!x", "R1 a 0 1k\x0b.controlx", "*c\n.control", ".inc\n+ lude otro.cir")),
    "malo\n*#set x=1\nV1 in 0 DC 5\n.op\n.end",
])
def test_forbidden_directives_are_refused_before_ngspice(bad):
    error = pytest.raises(A3DError, spice.run, bad, ["v(out)"]).value
    assert error.code == "spice_forbidden" and error.status == 422 and error.hint


def test_only_the_checked_text_reaches_ngspice():
    """El título, los comentarios y lo que va tras .end no se envían; las continuaciones llegan ya unidas."""
    lines, kinds, notes = spice._prepare(
        "un título: con \"lo que sea\"\n* comentario\nV1 in 0 DC 5 ; cinco\nR1 in 0\n* en medio\n+ 1k $ mil\n.print all\n.param p='2*3'\n"
        ".options reltol = 1e-4 method=gear savecurrents\n.if (p > 5)\nR2 in 0 {p}\n.endif\n.op\n.end\n.controlx")
    assert lines == ["circuito", "V1 in 0 DC 5", "R1 in 0 1k", ".param p='2*3'", ".options reltol = 1e-4 method=gear savecurrents", ".if (p > 5)",
                     "R2 in 0 {p}", ".endif", ".op", ".end"]
    assert kinds == ["op"] and len(notes) == 1 and ".print" in notes[0]


def test_bad_text_and_too_many_points_are_refused_without_ngspice():
    assert pytest.raises(A3DError, spice.run, "", []).value.code == "params_invalid"
    assert pytest.raises(A3DError, spice.run, "vacio\n.op\n.end", []).value.code == "spice_empty"
    assert pytest.raises(A3DError, spice.run, "t\nV1 1 0 5\nR1 1 0 1k\n.end", []).value.code == "spice_no_analysis"
    net = "t\nV1 1 0 5\nR1 1 0 1k\n.tran 1u 100\n.end"
    error = pytest.raises(A3DError, spice.run, net, []).value
    assert error.code == "spice_too_many" and error.status == 422
    assert pytest.raises(A3DError, spice.run, DIVIDER, [""]).value.code == "params_invalid"


def test_failures_come_from_ngspice_and_recover(ngspice):
    short = "corto\nV1 1 0 DC 5\nV2 1 0 DC 10\nR1 1 0 1k\n.op\n.end"
    error = pytest.raises(A3DError, spice.run, short, ["v(1)"]).value
    assert error.code == "spice_error" and error.status == 422
    assert "singular matrix" in error.message or "could not be simulated" in error.message
    assert spice.run(DIVIDER, ["v(out)"], timeout=5)["analyses"][0]["curves"]["v(out)"]["value"] == pytest.approx(5)
    malformed = "malo\nV1 in 0 DC 5\nR1 in out 1k\nC1 out\n.op\n.end"
    error = pytest.raises(A3DError, spice.run, malformed, ["v(out)"]).value
    assert "not a valid" in error.message or "ignored" in error.message
    assert spice.run(DIVIDER, ["v(out)"], timeout=5)["analyses"][0]["curves"]["v(out)"]["value"] == pytest.approx(5)
    unknown = "malo\nV1 in 0 DC 5\nR1 in out 1k\nX1 out 0 NOEXISTE\n.op\n.end"
    error = pytest.raises(A3DError, spice.run, unknown, ["v(out)"]).value
    assert "noexiste" in error.message.lower()
    assert spice.run(DIVIDER, ["v(out)"], timeout=5)["analyses"][0]["curves"]["v(out)"]["value"] == pytest.approx(5)
    assert pytest.raises(A3DError, spice.run, DIVIDER, ["v(nada)"]).value.code == "spice_probe"


def test_timeout_stops_ngspice_and_recovery(ngspice):
    net = "lento\nV1 in 0 PULSE(0 5 0 1n 1n 2u 4u)\nR1 in out 1k\nC1 out 0 1n\n.tran 1u 0.15\n.end"
    error = pytest.raises(A3DError, spice.run, net, ["v(out)"], 1e-6).value
    assert error.code == "spice_timeout" and error.hint
    assert spice.run(DIVIDER, ["v(out)"], timeout=5)["analyses"][0]["curves"]["v(out)"]["value"] == pytest.approx(5)


def test_missing_end_is_added_and_said(ngspice):
    out = spice.run("sin_fin\nV1 in 0 DC 10\nR1 out 0 1k\n.op", ["v(out)"], timeout=5)
    assert any(".end" in warning for warning in out["warnings"])
    comments = "comentado\nV1 in 0 DC 10\n* .include /etc/passwd\nR1 in out 1k ; .lib nada\nR2 out 0 1k\n.op\n.end"
    assert spice.run(comments, ["v(out)"], timeout=5)["curves"]["v(out)"]["value"] == pytest.approx(5.0)


# --- El proceso aparte, con uno de mentira -------------------------------------------------------

def fake_process(monkeypatch, outputs, code=0):
    """`outputs`: lista de (bytes, bytes) que devuelve communicate en cada llamada; una TimeoutExpired si es None."""
    state: dict[str, object] = {"calls": [], "killed": False}

    class Fake:
        def __init__(self, args, **kwargs):
            state["args"], state["kwargs"] = args, kwargs
            self.returncode = code
            self.calls = 0

        def communicate(self, payload=None, timeout=None):
            state["calls"].append((payload, timeout))  # type: ignore[union-attr]
            item = outputs[min(self.calls, len(outputs) - 1)]
            self.calls += 1
            if item is None:
                raise subprocess.TimeoutExpired("ngspice", timeout)
            return item

        def kill(self):
            state["killed"] = True

    monkeypatch.setattr(spice, "_Popen", Fake)
    return state


def test_isolated_process_success_and_payload(monkeypatch):
    body = json.dumps({"result": {"analyses": [{"analysis": "op", "curves": {}}]}}).encode()
    state = fake_process(monkeypatch, [(body, b"")])
    out = spice.run_isolated(DIVIDER, ["v(out)"], 3.0)
    assert out["analyses"][0]["analysis"] == "op"
    args = state["args"]
    assert isinstance(args, list) and "agent3d.plugins.electronics.spice" in args and args[0].endswith(("python", "python.exe"))
    calls = state["calls"]
    assert isinstance(calls, list)
    payload, timeout = calls[0]
    assert json.loads(payload.decode()) == {"netlist": DIVIDER, "probes": ["v(out)"], "timeout": 3.0}
    assert timeout == 3.0 + spice.PROCESS_MARGIN


def test_isolated_process_returns_remote_error(monkeypatch):
    error = {"error": {"code": "spice_forbidden", "message": "no vale", "hint": "quítalo", "details": None, "status": 422}}
    fake_process(monkeypatch, [(json.dumps(error).encode(), b"")], code=1)
    found = pytest.raises(A3DError, spice.run_isolated, DIVIDER, [], 3.0).value
    assert found.code == "spice_forbidden" and found.status == 422 and found.hint == "quítalo"


def test_isolated_process_kills_on_timeout(monkeypatch):
    state = fake_process(monkeypatch, [None, (b"", b"")])
    found = pytest.raises(A3DError, spice.run_isolated, DIVIDER, [], 2.0).value
    assert found.code == "spice_timeout" and state["killed"] is True
    calls = state["calls"]
    assert isinstance(calls, list) and calls[0][1] == 2.0 + spice.PROCESS_MARGIN


def test_isolated_process_caps_the_answer_and_reports_a_crash(monkeypatch):
    state = fake_process(monkeypatch, [(b"x" * 500, b"")]
    )
    monkeypatch.setattr(spice, "MAX_OUTPUT", 100)
    found = pytest.raises(A3DError, spice.run_isolated, DIVIDER, [], 2.0).value
    assert found.code == "spice_too_large" and found.status == 422
    assert state["args"]
    fake_process(monkeypatch, [(b"", b"access violation")], code=1)
    found = pytest.raises(A3DError, spice.run_isolated, DIVIDER, [], 2.0).value
    assert found.code == "spice_failed" and "access violation" in (found.details or "")


def test_child_entry_reads_and_writes_json_without_a_process(monkeypatch):
    class Input:
        def __init__(self, raw):
            self.buffer = io.BytesIO(raw)

    class Output:
        def __init__(self):
            self.text = ""

        def write(self, text):
            self.text += text

        def flush(self):
            pass

    out = Output()
    monkeypatch.setattr(spice.sys, "stdin", Input(json.dumps({"netlist": DIVIDER, "probes": ["v(out)"], "timeout": 4}).encode()))
    monkeypatch.setattr(spice.sys, "stdout", out)
    monkeypatch.setattr(spice, "run", lambda netlist, probes, timeout: {"analyses": [], "seen": [netlist, probes, timeout]})
    assert spice.main() == 0
    assert json.loads(out.text)["result"]["seen"] == [DIVIDER, ["v(out)"], 4.0]
    out.text = ""

    def refuse(*_args):
        raise A3DError("spice_forbidden", "no", status=422, hint="quita")

    monkeypatch.setattr(spice, "run", refuse)
    monkeypatch.setattr(spice.sys, "stdin", Input(json.dumps({"netlist": DIVIDER}).encode()))
    assert spice.main() == 1
    assert json.loads(out.text)["error"] == {"code": "spice_forbidden", "message": "no", "hint": "quita", "details": None, "status": 422}


# --- El comando del bus -------------------------------------------------------------------------

def test_command_runs_as_a_job_and_returns_curves(ngspice, job, fail, monkeypatch):
    monkeypatch.setattr(spice, "run_isolated", lambda netlist, probes, timeout: spice.run(netlist, probes, timeout))
    out = job("electronics.spice", netlist=DIVIDER, probes=["v(out)"], timeout=5)
    assert out["analyses"][0]["curves"]["v(out)"]["value"] == pytest.approx(5.0)
    bad = "malo\nV1 in 0 DC 5\n.control\nshell echo hola\n.end"
    error = fail("electronics.spice", netlist=bad, probes=[], timeout=5)
    assert error["code"] == "spice_forbidden"
