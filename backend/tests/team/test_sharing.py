"""Los fallos que se midieron con dos IA a la vez, uno por uno, y que no vuelvan."""

from __future__ import annotations

import random
import threading
import time

from agent3d.core.project import clone_document, diff_document
from agent3d.core.sharing import apply, clashes, leaves
from agent3d.plugins.agent.tools import call_tool


def test_undo_takes_back_only_your_own(rt, pair, box):
    mine, other = box("a", "De A"), box("b", "De B", 50)
    assert pair("a", "project_history", do="undo")["undone"] == "Diseñar «De A»"
    assert mine not in rt.project.document.parts and other in rt.project.document.parts
    assert other in rt.project.document.ext["forge"]["parts"]
    assert pair("a", "project_history", do="redo")["redone"]
    assert {mine, other} <= set(rt.project.document.parts)
    assert mine in rt.project.document.ext["forge"]["parts"]
    pair("a", "project_history", do="undo")
    assert pair("a", "project_history", ok=False, do="undo")["code"] == "nothing_to_undo"
    assert other in rt.project.document.parts


def test_undo_stops_if_someone_built_on_it(rt, pair, box):
    mine, other = box("a", "De A"), box("b", "De B", 50)
    pair("b", "joints", do="create", name="unión", type="fixed", parent=mine, child=other, origin=[0, 0, 0])
    error = pair("a", "project_history", ok=False, do="undo")
    assert error["code"] == "built_on_top" and "«b»" in error["message"]
    assert mine in rt.project.document.parts and rt.project.document.joints


def test_an_old_text_does_not_bury_a_newer_change(rt, pair, box):
    pid = box("a", "Base", 60)
    old = pair("a", "forge", do="read", part=pid)["source"]
    pair("b", "forge", do="read", part=pid)
    pair("b", "forge", do="edit", part=pid, params={"ancho": 77})
    for _ in range(2):  # Repetir a ciegas tampoco vale: un diseño hay que volver a leerlo.
        error = pair("a", "forge", ok=False, do="edit", part=pid, source=old.replace("30 mm", "35 mm"))
        assert error["code"] == "changed_meanwhile" and "«b»" in error["message"]
    assert "77 mm" in rt.project.document.ext["forge"]["parts"][pid]["source"]
    fresh = pair("a", "forge", do="read", part=pid)["source"]
    pair("a", "forge", do="edit", part=pid, source=fresh.replace("30 mm", "35 mm"))
    now = rt.project.document.ext["forge"]["parts"][pid]["source"]
    assert "77 mm" in now and "35 mm" in now


def test_a_light_change_is_told_once_and_then_goes(rt, pair, run, box):
    pid = box("a", "Base")
    run("parts.set_color", parts=[pid], color="#112233")
    error = pair("a", "parts_edit", ok=False, do="color", parts=[pid], color="#445566")
    told = error["details"]["changed"][0]
    assert (told["what"], told["by"], told["now"]) == ("el color de «Base»", "persona", "#112233")
    pair("a", "parts_edit", do="rename", part=pid, name="Otra")  # Otro campo no se ve afectado
    pair("a", "parts_edit", do="color", parts=[pid], color="#445566")
    assert rt.project.document.parts[pid].color == "#445566"


def test_the_person_is_never_refused(rt, pair, run, box):
    pid = box("a", "Base")
    pair("b", "parts_edit", do="color", parts=[pid], color="#445566")
    run("parts.set_color", parts=[pid], color="#112233")
    run("forge.edit", part=pid, source=box.source.format(name="Base", w=33))
    assert rt.project.document.parts[pid].color == "#112233"


def slow(monkeypatch, seconds=1.2):
    """Alarga el cálculo de A, después de leer y antes de guardar."""
    from agent3d.plugins import forge

    real, begun = forge._make, threading.Event()

    def make(ctx, *args, **kw):
        out = real(ctx, *args, **kw)
        if ctx.by == "a":
            begun.set()
            time.sleep(seconds)
        return out

    monkeypatch.setattr(forge, "_make", make)
    return begun


def test_a_long_calculation_stops_nobody(rt, pair, monkeypatch, box):
    first, second = box("a", "Uno"), box("b", "Dos", 50)
    begun = slow(monkeypatch)
    out = {}
    worker = threading.Thread(target=lambda: out.update(call_tool(rt, "forge", {"as": "a", "do": "edit", "part": first, "params": {"ancho": 70}})))
    worker.start()
    assert begun.wait(10)
    start = time.perf_counter()
    pair("b", "parts_edit", do="rename", part=second, name="Renombrada")
    pair("b", "parts_edit", do="rename", part=first, name="También esta")
    third = box("b", "Tres", 45)
    took = time.perf_counter() - start
    worker.join(20)
    assert out["ok"], out
    doc = rt.project.document
    assert took < 0.8
    assert doc.parts[second].name == "Renombrada" and doc.parts[first].name == "También esta"
    assert "70 mm" in doc.ext["forge"]["parts"][first]["source"] and third in doc.ext["forge"]["parts"]
    assert set(doc.ext["forge"]["parts"]) == {first, second, third}


def test_a_long_calculation_on_something_changed_is_refused(rt, pair, run, monkeypatch, box):
    pid = box("a", "Uno")
    begun = slow(monkeypatch, 0.6)
    out = {}
    worker = threading.Thread(target=lambda: out.update(call_tool(rt, "forge", {"as": "a", "do": "edit", "part": pid, "params": {"alto": 12}})))
    worker.start()
    assert begun.wait(10)
    run("forge.edit", part=pid, params={"ancho": 77})
    worker.join(20)
    assert not out["ok"] and out["error"]["code"] == "changed_meanwhile"
    assert "ancho = 77 mm" in rt.project.document.ext["forge"]["parts"][pid]["source"]


def test_without_a_name_a_slow_change_lands_after_the_quick_one(rt, run, monkeypatch, box):
    """Una sola IA sin nombre: lo de siempre, pero sin hacer esperar a la persona."""
    pid = run("forge.create", actor="agent", source=box.source.format(name="Uno", w=40))["part"]
    from agent3d.plugins import forge

    real, begun = forge._make, threading.Event()
    monkeypatch.setattr(forge, "_make", lambda ctx, *a, **k: (real(ctx, *a, **k), begun.set(), time.sleep(0.6 if ctx.actor == "agent" else 0))[0])
    out = {}
    worker = threading.Thread(target=lambda: out.update(call_tool(rt, "forge", {"do": "edit", "part": pid, "params": {"alto": 12}})))
    worker.start()
    assert begun.wait(10)
    run("forge.edit", part=pid, params={"ancho": 77})
    worker.join(20)
    source = rt.project.document.ext["forge"]["parts"][pid]["source"]
    assert out["ok"] and "77 mm" in source and "12 mm" in source


def test_nobody_closes_the_work_of_all(rt, pair, box):
    pair("a", "team", do="join", name="a", director=True, back=True)
    box("a", "Base")
    before = rt.project
    for tool, args in [("project_file", {"do": "new", "discard": True}), ("project_file", {"do": "open", "path": "x.a3d", "discard": True}), ("project_history", {"do": "restore", "name": "x"}),
                       ("import_file", {"do": "step", "path": "x.step", "discard": True}), ("motion_live", {"do": "start"})]:
        for who in ("b", None) if tool != "motion_live" else (None,):  # Una ayudante enciende en su banco: test_own_bench.py
            assert pair(who, tool, ok=False, **args)["code"] == "reserved", tool
    assert rt.project is before
    pair("a", "project_file", do="new", discard=True)
    assert rt.project is not before and rt.project.shared


def test_each_has_its_own_selection(rt, pair, run, box):
    seen = box("a", "Base")
    run("view.select", parts=[seen])
    other = box("b", "Otra", 50)
    pair("a", "view", do="select", parts=[])
    assert rt.project.session.selection.parts == [seen]
    assert rt.session_of("b").selection.parts == [other] and rt.session_of("a").selection.parts == []
    pair("b", "view", do="look", view="top")
    assert rt.session_of("b").camera != rt.project.session.camera


def test_alone_and_unnamed_nothing_changes(rt, ia, run, box):
    pid = box(None, "Base")
    assert rt.project.session.selection.parts == [pid]
    run("parts.set_color", parts=[pid], color="#112233")
    ia(None, "project_history", do="undo")  # Deshace lo último, sea de quien sea: como siempre
    assert rt.project.document.parts[pid].color is None
    ia("nadie", "project_get_state", ok=False)


def test_the_person_undoes_her_own_and_can_pick_an_ai(rt, pair, run, box):
    pid = box("a", "Base")
    run("parts.set_color", parts=[pid], color="#112233")
    other = box("b", "Otra", 50)
    assert rt.project.history.can_undo  # Su cambio de color, aunque después viniera otro
    run("project.undo")
    assert rt.project.document.parts[pid].color is None and other in rt.project.document.parts
    assert not rt.project.history.can_undo and rt.project.history.can_redo
    run("project.redo")
    assert rt.project.document.parts[pid].color == "#112233"
    run("project.undo", of="b")
    assert other not in rt.project.document.parts and pid in rt.project.document.parts
    for name in ("a", "b"):
        pair(name, "team", do="leave")
    run("project.undo")  # Sin equipo vuelve a ser lineal: deshace lo último, que fue quitar «Otra»
    assert other in rt.project.document.parts


def test_who_did_it_is_signed(rt, pair, run, box):
    events = []
    rt.hub.listen(events.append)
    pid = box("b", "Base")
    run("parts.set_color", parts=[pid], color="#112233")
    patches = [(e.actor, e.by) for e in events if e.type == "document.patch"]
    assert patches == [("agent", "b"), ("human", None)]
    pair("b", "parts_check_collisions")
    assert {e.by for e in events if e.type == "job.updated"} == {"b"}


def test_two_changes_to_different_parts_of_the_same_ext(rt, pair, run, box):
    a, b = box("a", "Uno"), box("b", "Dos", 50)
    base = rt.project.document
    one, two = clone_document(base), clone_document(base)
    one.ext["forge"]["parts"][a]["source"] += "// a\n"
    two.ext["forge"]["parts"][b]["source"] += "// b\n"
    two.ext["checks"] = {"chk_1": {"name": "x"}}
    assert not clashes(leaves(base, one), leaves(base, two))
    apply(two, leaves(base, one))
    assert two.ext["forge"]["parts"][a]["source"].endswith("// a\n") and two.ext["forge"]["parts"][b]["source"].endswith("// b\n") and two.ext["checks"]
    three = clone_document(base)
    three.ext["forge"]["parts"][a]["source"] += "// c\n"
    assert clashes(leaves(base, one), leaves(base, three)) == [("ext", "forge", "parts", a)]


def test_going_back_and_forth_leaves_the_document_as_it_was(prensa, run):
    """Las hojas bastan para rehacer cualquier cambio, y al revés."""
    before = clone_document(prensa.project.document)
    run("parts.delete", parts=["p_moving"])
    run("project.rename", name="Otro")
    after = prensa.project.document
    changes = leaves(before, after)
    there, back = clone_document(before), clone_document(after)
    apply(there, changes)
    apply(back, changes, back=True)
    assert not {k: v for k, v in diff_document(there, after).items() if k != "geometries"}
    assert not {k: v for k, v in diff_document(back, before).items() if k not in ("geometries", "couplings", "steps")}


def test_stress(rt, ia, run, box):
    """Tres IA y la persona, sin orden, con errores a propósito. Lo que se aceptó está; lo que se rechazó, se dijo."""
    names = ["uno", "dos", "tres"]
    for n in names:
        ia(None, "team", do="join", name=n)
    shared = box("uno", "Común", 60)
    expected: dict[str, dict] = {n: {} for n in names}
    counts = {"changed_meanwhile": 0, "built_on_top": 0, "ok": 0}
    guard, errors = threading.Lock(), []

    def work(who, seed):
        rng = random.Random(seed)
        mine = expected[who]
        try:
            for i in range(14):
                time.sleep(rng.random() * 0.01)
                roll = rng.random()
                if roll < 0.35 or not mine:
                    out = call_tool(rt, "forge", {"as": who, "do": "create", "source": box.source.format(name=f"{who} {i}", w=10 + rng.randrange(60))})
                    assert out["ok"], out
                    mine[out["result"]["part"]] = {"name": f"{who} {i}"}
                elif roll < 0.6:
                    pid = rng.choice(list(mine))
                    out = call_tool(rt, "parts_edit", {"as": who, "do": "rename", "part": pid, "name": f"{who} r{i}"})
                    assert out["ok"], out
                    mine[pid]["name"] = f"{who} r{i}"
                elif roll < 0.75:
                    pid, w = rng.choice(list(mine)), 10 + rng.randrange(60)
                    out = call_tool(rt, "forge", {"as": who, "do": "edit", "part": pid, "params": {"ancho": w}})
                    assert out["ok"], out
                    mine[pid]["w"] = w
                    mine[pid]["name"] = rt.project.document.parts[pid].name
                elif roll < 0.85:
                    out = call_tool(rt, "parts_edit", {"as": who, "do": "rename", "part": "p_no_existe", "name": "x"})
                    assert not out["ok"]
                else:
                    out = call_tool(rt, "parts_edit", {"as": who, "do": "color", "parts": [shared], "color": f"#{rng.randrange(1 << 24):06x}"})
                    with guard:
                        counts["ok" if out["ok"] else out["error"]["code"]] += 1
        except BaseException as exc:  # noqa: BLE001 - se enseña fuera del hilo
            errors.append(exc)

    def person():
        rng = random.Random(99)
        for _ in range(12):
            time.sleep(rng.random() * 0.03)
            run("parts.set_visible", parts=[shared], visible=rng.random() < 0.5)

    threads = [threading.Thread(target=work, args=(n, i)) for i, n in enumerate(names)] + [threading.Thread(target=person)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(120)
    assert not errors, errors[0]
    doc = rt.project.document
    lost = [(who, pid) for who, table in expected.items() for pid, want in table.items()
            if pid not in doc.parts or doc.parts[pid].name != want["name"] or ("w" in want and f"ancho = {want['w']} mm" not in doc.ext["forge"]["parts"][pid]["source"])]
    assert not lost
    assert len(doc.parts) == 1 + sum(map(len, expected.values()))
    for i, who in enumerate(names):  # Cada una deshace lo suyo hasta donde puede, y lo de las demás sigue entero
        while call_tool(rt, "project_history", {"as": who, "do": "undo"})["ok"]:
            pass
        assert {p for n in names[i + 1:] for p in expected[n]} <= set(rt.project.document.parts)
