"""El caso que se midió: B esperaba 13 s mientras A calculaba una reductora entera."""

from __future__ import annotations

import threading
import time

import pytest

from agent3d.plugins.agent.tools import call_tool

SOURCE = 'forgedown 1\nassembly "Reductora" {\n  use c = biblioteca.reductora_planetaria\n  piece testigo "Testigo" { t = add box [1, 1, 1] mm at [0, 0, 0] }\n  place c at [0, 0, 0]\n  place testigo at [500, 500, 0] mm\n}\n'
SMALL = 'forgedown 1\npart "Tapa" {\n  cuerpo = add box [20, 20, 3] mm at [0, 0, 0]\n}\n'


@pytest.mark.parametrize("named", [True, False])
def test_a_rename_does_not_wait_for_a_gearbox(rt, run, named):
    who = {"as": "a"} if named else {}
    if named:
        for n in ("a", "b"):
            call_tool(rt, "team", {"do": "join", "name": n})
    pid = call_tool(rt, "forge", {"do": "create", "source": SMALL, **({"as": "b"} if named else {})})["result"]["part"]
    from agent3d.plugins.forge.engine import CACHE

    CACHE.data.clear()
    out, waits = {}, []
    worker = threading.Thread(target=lambda: out.update(call_tool(rt, "forge", {"do": "create", "source": SOURCE, **who})))
    begun = time.perf_counter()
    worker.start()
    time.sleep(0.3)
    n = 0
    while worker.is_alive():
        start = time.perf_counter()
        if named:
            assert call_tool(rt, "parts_edit", {"as": "b", "do": "rename", "part": pid, "name": f"Tapa {n}"})["ok"]
        else:
            run("parts.rename", part=pid, name=f"Tapa {n}")  # La persona, con una IA sola
        waits.append(time.perf_counter() - start)
        n += 1
        time.sleep(0.1)
    total = time.perf_counter() - begun
    assert out["ok"], out
    doc = rt.project.document
    assert doc.parts[pid].name == f"Tapa {n - 1}" and len(doc.parts) > 5
    print(f"\nnamed={named} cálculo {total:.1f} s; {n} cambios de nombre; espera media {sum(waits) / n * 1000:.0f} ms, máxima {max(waits) * 1000:.0f} ms")
    assert total > 1 and sorted(waits)[n // 2] < 0.5 and max(waits) < total / 2
