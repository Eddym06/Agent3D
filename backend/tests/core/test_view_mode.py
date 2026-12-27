from __future__ import annotations

from agent3d.core.runtime import REPO
from agent3d.plugins.view import BENCHES


def test_unknown_bench_is_refused(rt):
    bad = rt.bus.execute("view.set", {"mode": "live"}, actor="agent")
    assert not bad.ok and "electronics" in bad.error["hint"]
    for mode in BENCHES:
        assert rt.bus.execute("view.set", {"mode": mode}, actor="agent").ok


def test_benches_match_the_interface():
    found = set()
    for file in (REPO / "frontend" / "src" / "plugins").rglob("index.ts*"):
        for piece in file.read_text("utf-8").split("modes: () => [{ id: \"")[1:]:
            found.add(piece.split('"')[0])
    assert found == set(BENCHES)
