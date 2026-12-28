"""El banco de pruebas de cada ayudante: enciende y prueba sin parar a nadie."""

import json
import time
import urllib.request

from agent3d.plugins.team import team_of
from agent3d.plugins.team.bench import MOST


def test_a_helper_tries_in_its_own_bench(rt, crew, box):
    mine = box("ana", "Izquierda", translate=[0, 0, 40])
    benches = team_of(rt).benches
    assert crew("ana", "motion_live", ok=False, do="read")["code"] == "bench_off"
    try:
        out = crew("ana", "motion_live", do="start", draft=True)
        proc = benches.all["ana"].proc
        with urllib.request.urlopen(out["bench"]["url"] + "/api/state") as r:
            assert json.load(r)["document"]["name"].startswith("Banco de ana")
        assert not rt.project.document.name.startswith("Banco")
        ask = urllib.request.Request(out["bench"]["url"] + "/api/commands/project.recover", b'{"params": {}, "actor": "human"}', {"content-type": "application/json"})
        with urllib.request.urlopen(ask) as r:
            assert json.load(r)["result"] == {"copies": []}
        assert out["bench"]["url"] == benches.url("ana") == team_of(rt).public()["members"][1]["bench"]
        # Ni ocupa la física de todos ni toca el proyecto
        assert crew("jefa", "motion_live", ok=False, do="read")["code"] == "live_closed"
        before = rt.project.revision
        assert crew("ana", "motion_live", do="read", seconds=0.5)["time_s"] >= 0.5
        crew("berta", "groups", do="create", name="g")
        assert rt.project.revision == before + 1
        assert "outdated" not in crew("ana", "motion_live", do="read")
        crew("ana", "forge", do="edit", part=mine, params={"alto": 10})
        crew("ana", "motion_live", do="start", draft=True)
        assert benches.all["ana"].proc is proc  # El mismo programa, con la copia nueva
        # Lo que cambia el proyecto de todos sigue siendo de la directora
        assert crew("ana", "motion_live", ok=False, do="apply")["code"] == "reserved"
        crew("jefa", "motion_live", do="start", draft=True)
        assert crew("ana", "motion_live", do="read")["time_s"] is not None
        crew("ana", "team", do="leave")
        end = time.time() + 10
        while proc.poll() is None and time.time() < end:
            time.sleep(0.1)
        assert proc.poll() is not None and "ana" not in benches.all
    finally:
        crew("jefa", "motion_live", do="control", action="stop")
        benches.drop(wait=True)


def test_there_are_only_so_many(rt, crew):
    benches = team_of(rt).benches
    benches.all = {f"ia-{i}": object() for i in range(MOST)}
    try:
        assert crew("ana", "motion_live", ok=False, do="start")["code"] == "benches_full"
    finally:
        benches.all = {}
