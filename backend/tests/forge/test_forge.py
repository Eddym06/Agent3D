"""ForgeDown: lectura, unidades, nombres de caras que aguantan un cambio de medidas, y la pieza viva dentro del proyecto.

`test_every_example_runs` y `test_samples_hold_their_ranges` cubren solas cualquier operación o ejemplo nuevo.
"""

from __future__ import annotations

import math
import pathlib

import pytest
from build123d import Box, Cylinder, Pos

from agent3d.core.errors import A3DError
from agent3d.core.models import Part
from agent3d.plugins.forge import engine, helping, syntax, with_params
from agent3d.plugins.forge.registry import FUNCS, KINDS, OPS, SHAPES, Entry
from agent3d.plugins.forge.units import Q

ROOT = pathlib.Path(__file__).parents[3]
SAMPLES = sorted((ROOT / "examples/forgedown").glob("*.forge"))
PI = math.pi


def make(body: str, params=None, **more):
    return engine.make(f'forgedown 1\npart "Prueba" {{\n{body}\n}}', params, **more)


def volume(body: str, **more) -> float:
    return make(body, **more).body.volume


def fails(body: str, **more) -> A3DError:
    with pytest.raises(A3DError) as e:
        make(body, **more)
    return e.value


BLOCK = "b = add box [40, 30, 10] mm at [0, 0, 0]\n"


# --- Lo que se comprueba solo al ampliar ------------------------------------------------------------


@pytest.mark.parametrize("entry", [e for t in (OPS, SHAPES) for e in t.values() if e.name != "import"], ids=lambda e: e.name)
def test_every_example_runs(entry: Entry):
    out = make(entry.example)
    assert out.body.volume > 0
    assert all(any(f in r.faces for r in out.body.roots) for f in out.body.shape.faces()), "hay caras sin nombre"


@pytest.mark.parametrize("name", FUNCS)
def test_every_function_example_runs(name):
    make(BLOCK + "let a = 60 mm\nlet b2 = 50 mm\nlet alto = 60 mm\nlet fondo = 30 mm\nlet ancho = 40 mm\nlet largo = 63 mm\nlet paso = 8 mm\nlet d = 40 mm\nlet puntos = [1, 2]\nlet x = " + FUNCS[name].example.replace("a - b", "a - b2"))


def test_help_and_reference_cover_everything():
    text, page = helping.overview(), helping.reference()
    for e in [*OPS.values(), *SHAPES.values()]:
        named = f"{e.name}" in text and f"add {e.name} " in helping.topic("bought") if e.name in ("screw", "nut", "washer", "insert") else f"  {e.name}: " in text
        assert named and f"### `{e.name}`" in page and e.name in helping.topic(e.name)
        assert all(f.kind in KINDS and f.doc for f in e.fields)
    assert len(text) < 10_000, "la ayuda tiene que caber en una lectura"
    assert (ROOT / "docs/forgedown/referencia.md").read_text(encoding="utf-8") == page, "pasa «python -m agent3d.cli skill»"


@pytest.mark.parametrize("path", SAMPLES, ids=lambda p: p.stem)
def test_samples_hold_their_ranges(path):
    """Cada muestra, con cada medida al mínimo y al máximo: o sale con todas las caras planas en su plano, o lo dice."""
    source = path.read_text(encoding="utf-8")
    first = engine.make(source, density=lambda _: 1270)
    for x in first.params:
        for v in x.get("options") or (x["min"], x["max"]):
            out = engine.make(with_params(source, {x["name"]: v}), density=lambda _: 1270)
            if {s["op"] for s in out.steps} & {"push", "draft"}:
                continue
            for r in out.body.roots:
                for f in r.faces:
                    if f.geom_type.name == "PLANE" and not any("|new" in n for n in r.names):
                        n, p = f.normal_at(), f.position_at(0.5, 0.5)
                        assert abs(sum(a * (b - c) for a, b, c in zip(n, r.center, p, strict=True))) < 1e-3, sorted(r.names)[0]


# --- Lectura y unidades -----------------------------------------------------------------------------


def test_errors_say_the_line_and_come_together():
    e = fails("a box [1, 2]\nb = add box [1,\nc = 3")
    assert e.code == "forge_syntax" and "Línea 3" in e.message
    assert [x["line"] for x in fails("mm2 5\nx = 3").details["lines"]] == [3, 4]
    assert "forgedown 1" in pytest.raises(A3DError, syntax.parse, 'part "a" { }').value.message
    assert "versión 9" in pytest.raises(A3DError, syntax.parse, 'forgedown 9\npart "a" { }').value.message
    with pytest.raises(A3DError):
        syntax.parse("forgedown 1\n" + "(" * 5000)


def test_units_are_never_guessed():
    assert volume("b = add box [4 cm, 1 inch, 10 mm] at [0, 0, 0]") == pytest.approx(40 * 25.4 * 10)
    assert "le falta la unidad" in fails("b = add cylinder d 40 h 10 mm at [0, 0, 0]").message
    assert "sumar" in fails(BLOCK + "let a = 5 mm + 3").message
    assert "quítasela al divisor" in fails("b = add cylinder d 5 mm h 20 mm / 2 mm at [0, 0, 0]").hint
    assert "un ángulo" in fails(BLOCK + "c = cut box [5, 5, 5] mm on b.top turn 30 mm").message
    assert "cero" in fails("let a = 5 mm / (2 - 2)").message


def test_formulas_keep_their_parentheses_when_shown():
    for text in ("a - (b - c)", "(a + b) * c", "a / (b * c)", "-(a + b)", "a & b + c & d", "a - b - c"):
        node = syntax.parse(f'forgedown 1\npart "x" {{\nlet z = {text}\n}}').part.body[0].value
        assert syntax.show(node) == text


def test_a_negative_value_starts_a_new_term():
    assert make(BLOCK + "p = push b.top by -2 mm").body.volume == pytest.approx(40 * 30 * 8)


def test_wrong_words_get_a_suggestion():
    assert "¿Querías decir «cylinder»" in fails("a = add cilinder d 5 mm h 5 mm at [0, 0, 0]").message
    assert "¿Querías decir «depth»" in fails(BLOCK + "h = hole M4 on b.top deph 5 mm").message
    e = fails(BLOCK + "h = hole M4 on b.techo")
    assert "b.techo" in e.message and "top" in e.hint
    assert "nada" in fails(BLOCK + "x = add box [1, 1, 1] mm on nada.top").message


def test_opening_a_design_runs_no_code():
    for text in ("__import__(1)", "open(1)", "b.__class__", "exec(1)"):
        assert fails(BLOCK + f"let x = {text}").code in ("forge_failed", "forge_syntax")
    assert "2000" in fails(BLOCK + "let x = grid([2000, 2000], [1 mm, 1 mm])").message
    assert "metidos" in pytest.raises(A3DError, engine.make, 'forgedown 1\ncomponent a(d: 1 mm) {\n x = a at [0, 0, 0]\n}\npart "p" {\n y = a at [0, 0, 0]\n}').value.message


# --- Caras y aristas --------------------------------------------------------------------------------


def test_a_name_survives_a_change_of_size_and_a_split_face():
    text = "param t = 5 mm in 2..20\npie = add box [40 mm, 60 mm, t] at [0, -30 mm, 0]\npared = add box [40 mm, t, 50 mm] at [0, -t/2, 0]\n{}r = round 1 mm edges pie.top & pared.front"
    fillet = (1 - PI / 4) * 40
    for t in (2, 5, 13):
        whole = 40 * 60 * t + 40 * t * (50 - t)
        assert volume(text.format(""), params={"t": t}) == pytest.approx(whole + fillet, rel=1e-6)
        groove = "g = cut box [8 mm, 100 mm, t/2] on pie.top at [0, 0]\n"  # Parte la arista en dos
        assert make(text.format(groove), {"t": t}).steps[-1]["text"].endswith("2 aristas")


def test_a_lost_face_is_an_error_not_a_guess():
    e = fails(BLOCK + "c = cut box [60, 60, 5] mm on b.top\nh = hole 3 mm on b.top")
    assert "ya no está" in e.message and "bottom" in e.hint
    assert "no se tocan" in fails(BLOCK + "r = round 1 mm edges b.top & b.bottom").message


def test_places_on_a_face_count_from_its_first_center():
    """Un corte a un lado no mueve el origen de la cara."""
    text = BLOCK + "{}h = hole 4 mm on b.top at [-10, 0] mm"
    a, b = make(text.format("")), make(text.format("c = cut box [10, 30, 2] mm on b.top at [15, 0] mm\n"))
    x = [next(f for r in o.body.find("h", "side") for f in r.faces).bounding_box().center().X for o in (a, b)]
    assert x == pytest.approx([-10, -10])


def test_edges_by_pairs_and_by_shape():
    assert make(BLOCK + "r = round 2 mm edges b.left & b.front + b.right & b.back").steps[-1]["text"].endswith("2 aristas")
    assert make(BLOCK + "r = round 2 mm edges b.sides & b.sides").steps[-1]["text"].endswith("4 aristas")
    assert make(BLOCK + "r = round 1 mm edges all").steps[-1]["text"].endswith("12 aristas")
    assert make(BLOCK + "r = round 1 mm all").steps[-1]["text"].endswith("12 aristas")
    assert make(BLOCK + "r = round 1 mm edges [b.left & b.front, b.right & b.back]").steps[-1]["text"].endswith("2 aristas")
    ell = BLOCK + "a = add box [10, 30, 10] mm on b.top\n"
    assert make(ell + "r = round 1 mm edges a.sides & b.top concave").steps[-1]["text"].endswith("2 aristas")
    assert "concave" in fails(ell + "r = round 1 mm edges a.top concave").message


def test_hollow_draft_and_push_keep_the_names():
    a = make(BLOCK + "h = hollow 2 mm open b.top\nr = round 0.5 mm edges b.top")
    assert a.body.volume < 40 * 30 * 10 - 36 * 26 * 8
    make(BLOCK + "d = draft 5 deg faces b.sides from b.bottom\nr = round 1 mm edges b.left & b.front")
    c = make(BLOCK + "p = push b.top by 5 mm\nx = add box [5, 5, 5] mm on b.top")
    assert c.body.volume == pytest.approx(40 * 30 * 15 + 125) and c.body.shape.bounding_box().max.Z == pytest.approx(20)


# --- Operaciones contra cuentas a mano --------------------------------------------------------------


def test_holes_by_hand():
    clear, block = PI * 2.25**2 * 10, 12000
    assert volume(BLOCK + "h = hole M4 on b.top") == pytest.approx(block - clear)
    assert volume(BLOCK + "h = hole M4 tap on b.top") == pytest.approx(block - PI * 1.65**2 * 10)
    assert volume(BLOCK + "h = hole 6 mm on b.top depth 4 mm") == pytest.approx(block - PI * 9 * 4)
    assert "roscar" not in " ".join(make(BLOCK + "h = hole M4 on b.top").notes)
    assert any("tap" in n for n in make(BLOCK + "h = hole M4 on b.top depth 5 mm").notes), "ciego y holgado: el tornillo no agarra"
    walls = BLOCK + "c = cut box [40, 24, 8] mm on b.top\nh = hole 4 mm on b.front at [0, 1] mm {}"
    one, both = volume(walls.format("")), volume(walls.format("all"))
    assert one - both == pytest.approx(PI * 4 * 3)
    assert "no hay material" in fails(BLOCK + "h = hole M4 on b.top at [0, 40] mm").message


def test_copies_by_hand():
    pin = "p = add cylinder d 4 mm h 5 mm on b.top at [-15, 0] mm\n"
    one = PI * 4 * 5
    assert volume(BLOCK + pin + "m = repeat p by [10, 0, 0] mm count 4") == pytest.approx(12000 + 4 * one)
    assert volume(BLOCK + pin + "m = mirror p across yz") == pytest.approx(12000 + 2 * one)
    assert volume(BLOCK + pin + "m = spin p count 2") == pytest.approx(12000 + 2 * one)
    out = make(BLOCK + pin + "m = repeat p by [10, 0, 0] mm count 4\nh = hole 1 mm on m[2].top depth 2 mm")
    assert out.body.find("h", "side")[0].faces[0].bounding_box().center().X == pytest.approx(5)
    assert volume("a = add box [20, 10, 5] mm at [15, 0, 0] mm\nm = mirror all across yz\nu = add box [20, 4, 5] mm at [0, 0, 0]") == pytest.approx(2 * 1000 + 10 * 4 * 5)
    assert "no se puede copiar" in fails(BLOCK + "r = round 1 mm edges b.top\nm = mirror r across yz").message


def test_tubes_sweeps_and_coils_by_hand():
    """Sección × largo del eje, al 0,1 %, también en las curvas."""
    axis = 2 * (60 - 12) + PI / 2 * 12
    assert volume("t = add tube [[0, 0, 0], [0, 0, 60]] mm d 8 mm at [0, 0, 0]") == pytest.approx(PI * 16 * 60, rel=1e-3)
    bent = "t = add tube [[0, 0, 0], [0, 0, 60], [60, 0, 60]] mm d 8 mm bend 12 mm at [0, 0, 0]"
    assert volume(bent) == pytest.approx(PI * 16 * axis, rel=1e-3)
    hollow = "t = add tube [[0, 0, 0], [0, 0, 60], [60, 0, 60]] mm d 10 mm hole 6 mm bend 12 mm at [0, 0, 0]"
    assert volume(hollow) == pytest.approx(PI * (25 - 9) * axis, rel=1e-3)
    bar = "b = add sweep [[-4, -2], [4, -2], [4, 2], [-4, 2]] mm path [[0, 0, 0], [0, 0, 60], [60, 0, 60]] mm bend 12 mm at [0, 0, 0]"
    assert volume(bar) == pytest.approx(32 * axis, rel=1e-3)
    spring = volume("m = add coil 20 mm pitch 4 mm turns 6.5 wire 2 mm at [0, 0, 0]")
    assert spring == pytest.approx(PI * 6.5 * math.hypot(PI * 18, 4), rel=1e-3)


def test_recorridos_use_add_cut_keep_and_keep_the_names():
    """Un tubo vale para sumar, quitar y dejar solo; sus caras y las de antes siguen valiendo."""
    tubo = "t = add tube [[0, 0, 0], [0, 0, 20], [20, 0, 20]] mm d 8 mm bend 10 mm on b.top\n"
    out = make(BLOCK + tubo + "h = hole M4 on b.top at [-15, 0] mm")
    axle = 2 * (20 - 10) + PI / 2 * 10
    assert out.body.volume == pytest.approx(12000 + PI * 16 * axle - PI * 2.25**2 * 10)
    assert sorted({n for r in out.body.roots for n in r.names if n.startswith("t|")}) == [
        "t|bottom", "t|end", "t|right", "t|side[0]", "t|side[1]", "t|side[2]", "t|sides", "t|start"]
    cap = make(BLOCK + tubo + "p = add cylinder d 4 mm h 5 mm on t.end")
    assert cap.body.shape.bounding_box().max.X == pytest.approx(25), "el tubo acaba en x=20 y el vástago sigue hacia +x"
    groove = "g = cut tube [[-15, 0, 0], [15, 0, 0]] mm d 6 mm on b.top at [0, 0] mm"
    assert volume(BLOCK + groove) == pytest.approx(12000 - PI * 9 * 15)
    assert volume(BLOCK + "k = keep tube [[-15, 0, 0], [15, 0, 0]] mm d 6 mm at [0, 0, 5] mm") == pytest.approx(PI * 9 * 30)
    hueco = make(BLOCK + "t = add tube [[0, 0, 0], [0, 0, 20]] mm d 10 mm hole 6 mm at [0, 0, 4] mm")
    assert sorted(hueco.body.labels("t")) == ["bore", "end", "side", "side[0]", "sides", "top"], "el hueco tiene su propio nombre"
    assert hueco.body.find("t", "bore")[0].faces[0].geom_type.name == "CYLINDER"
    muelle = make(BLOCK + "k = keep coil 16 mm pitch 4 mm turns 1.5 wire 2 mm at [0, 0, 1.5] mm")
    assert muelle.body.volume == pytest.approx(PI * 1.5 * math.hypot(PI * 14, 4), rel=1e-3), "el muelle cabe entero en la caja"
    assert sorted({n for r in muelle.body.roots for n in r.names if n.startswith("k|")}) == [
        "k|end", "k|front", "k|side", "k|side[0]", "k|sides", "k|start"], "el muelle deja sus caras con nombre"
    assert make(BLOCK + "m = add coil 16 mm pitch 4 mm turns 4 wire 2 mm at [0, 0, 4] mm").body.find("m", "sides"), "el muelle se suma a la caja"


def test_recorridos_refuse_what_cannot_be_built():
    e = fails("t = add tube [[0, 0, 0], [0, 0, 20], [40, 0, 20]] mm d 8 mm bend 24 mm at [0, 0, 0]")
    assert "no cabe en el tramo 1" in e.message and "bend" in e.hint
    assert "se cruza consigo mismo" in fails("t = add tube [[0, 0, 0], [30, 0, 0], [30, 0, 40], [10, 0, 40], [10, 0, -20]] mm d 6 mm bend 5 mm at [0, 0, 0]").message
    assert "se tocaría" in fails("t = add tube [[0, 0, 0], [40, 0, 0], [40, 0, 40], [5, 0, 40], [5, 0, 6], [40, 0, 6]] mm d 8 mm bend 5 mm at [0, 0, 0]").message
    assert "no deja sitio" in fails("t = add tube [[0, 0, 0], [0, 0, 20], [20, 0, 20]] mm d 12 mm bend 5 mm at [0, 0, 0]").message
    assert "no tiene radio de doblado" in fails("t = add tube [[0, 0, 0], [0, 0, 20], [20, 0, 20]] mm d 8 mm bend 0 mm at [0, 0, 0]").message
    assert "vuelve sobre sí mismo" in fails("t = add tube [[0, 0, 0], [0, 0, 20], [0, 0, 5]] mm d 8 mm at [0, 0, 0]").message
    assert "hueco" in fails("t = add tube [[0, 0, 0], [0, 0, 20]] mm d 8 mm hole 8 mm at [0, 0, 0]").message
    e = fails("m = add coil 20 mm pitch 2 mm turns 5 wire 2 mm at [0, 0, 0]")
    assert "las espiras se tocan" in e.message and "pitch" in e.hint
    assert "no cabe en una hélice" in fails("m = add coil 3 mm pitch 4 mm turns 5 wire 3 mm at [0, 0, 0]").message
    assert "se atravesaría" in fails("m = add coil 4 mm pitch 3.2 mm turns 5 wire 3 mm at [0, 0, 0]").message
    assert "se tocan" in fails("m = add coil 6.2 mm pitch 3.05 mm turns 4 wire 3 mm at [0, 0, 0]").message, "de través quedan menos de 3 mm"
    aside = "b = add sweep [[0, 0], [10, 0], [10, 2], [0, 2]] mm path [[0, 0, 0], [0, 0, 40], [40, 0, 40]] mm bend 12 mm at [0, 0, 0]"
    assert any(volume(aside) == pytest.approx(20 * (2 * 28 + PI / 2 * (12 + s)), rel=1e-3) for s in (1, -1, 5, -5)), "un contorno apartado del recorrido vale"
    assert "vueltas" in fails("m = add coil 20 mm pitch 4 mm turns 0 wire 2 mm at [0, 0, 0]").message


def test_components_have_their_own_axes_and_names():
    source = 'forgedown 1\ncomponent pata(d: 6 mm, h: 10 mm) {{\n  c = add cylinder d d h h at [0, 0, 0]\n  t = hole M3 tap on c.end depth 5 mm\n}}\npart "x" {{\n{}\n}}'
    out = engine.make(source.format(BLOCK + "p = pata h 20 mm on b.bottom at [5, 5] mm\ns = chamfer 0.5 mm edges p.c.end & p.c.side"))
    assert out.body.shape.bounding_box().min.Z == pytest.approx(-20)
    assert [s["name"] for s in out.steps] == ["b", "p.c", "p.t", "s"]
    e = pytest.raises(A3DError, engine.make, source.format(BLOCK + "p = pata h 20 deg on b.bottom")).value
    assert "una longitud" in e.message


def test_conditions_and_rules():
    text = BLOCK + "param a = 5 mm in 1..20\nx = add box [a, a, a] on b.top when a > 4 mm\nmust size.z <= 12 mm \"cabe\"\nmust volume > 1 mm3"
    big, small = make(text), make(text, {"a": 2})
    assert small.skipped == ["x"] and small.body.volume == pytest.approx(12000)
    assert [c["ok"] for c in big.checks] == [False, True] and small.checks[0]["ok"] and big.checks[0]["why"] == "cabe"
    assert "when" in fails(text + "\ny = hole 1 mm on x.top", params={"a": 2}).message
    assert "material" in fails(BLOCK + "must mass < 5 g").hint
    dense = engine.make('forgedown 1\npart "x" {\nmaterial pla\n' + BLOCK + "must mass == 12 g\n}", density=lambda _: 1000)
    assert dense.checks[0]["ok"], "12 000 mm³ a 1000 kg/m³ son 12 g"


def test_loose_pieces_are_refused():
    assert fails(BLOCK + "x = add box [5, 5, 5] mm at [100, 0, 0] mm").code == "broken_apart"


def test_only_what_changes_is_rebuilt():
    cache = engine.Cache()
    text = BLOCK + "param a = 5 mm in 1..20\nh = hole 4 mm on b.top\nx = cut box [a, a, a/5] on b.top at [12, 0] mm\n"
    assert make(text, cache=cache).reused == 0
    assert make(text, {"a": 6}, cache=cache).reused == 2 and make(text, cache=cache).reused == 3


# --- La pieza viva ----------------------------------------------------------------------------------


@pytest.fixture
def code(rt):
    def _code(command, **params):
        res = rt.bus.execute(command, params)
        assert not res.ok, res.result
        return res.error["code"]
    return _code


def test_create_edit_undo_save_and_open(rt, run, tmp_path):
    pid = run("forge.create", source=helping.EXAMPLE)["part"]
    part = lambda: rt.project.document.parts[pid]  # noqa: E731
    first = part().geometry
    assert part().name == "Escuadra" and part().material == "petg"
    assert run("forge.edit", part=pid, params={"ancho": 60}, preview=True)["size"][0] == 60 and part().geometry == first
    out = run("forge.edit", part=pid, params={"ancho": 60, "grueso": 4})
    assert out["size"] == [60, 60, 50] and out["checks_ok"]
    source = run("forge.read", part=pid)["source"]
    assert "param ancho  = 60 mm in 24..80 \"Ancho\"" in source and "// el rincón" in source, "solo cambia el valor"
    run("project.undo")
    assert part().geometry == first and "ancho  = 40 mm" in run("forge.read", part=pid)["source"]
    path = tmp_path / "home" / "x.a3d"
    rt.project.save(path)
    run("project.open", path=str(path), discard=True)
    assert run("forge.edit", part=pid, params={"ancho": 50})["size"][0] == 50


def test_what_pointed_at_a_face_follows_it(rt, run):
    pid = run("forge.create", source=helping.EXAMPLE)["part"]
    top = run("forge.read", part=pid, faces=True)["face_ids"]["pie.top"]
    assert len(top) == 1
    note = run("annotations.add", text="aquí", anchor={"part": pid, "face": top[0], "point": [0, -30, 5]})
    run("forge.edit", part=pid, params={"ancho": 44})
    now = run("forge.read", part=pid, faces=True)["face_ids"]["pie.top"]
    kept = next(iter(rt.project.document.annotations.values()))
    assert note and now != top and kept.anchor.face == now[0]


def test_the_ai_gets_the_manual_and_not_the_tool_help(rt):
    """`help` está reservado en todas las herramientas: con ese nombre la IA no llegaba a leer el lenguaje."""
    from agent3d.plugins.agent.tools import call_tool

    assert "ÓRDENES" in call_tool(rt, "forge", {"do": "learn"})["result"]["text"]
    assert "counterbore" in call_tool(rt, "forge", {"do": "learn", "topic": "hole"})["result"]["text"]


def test_edits_must_be_exact(run, code):
    pid = run("forge.create", source=helping.EXAMPLE)["part"]
    assert code("forge.edit", part=pid, edits=[{"old": "no está", "new": "x"}]) == "edit_not_found"
    assert code("forge.edit", part=pid, edits=[{"old": "mm", "new": "cm"}]) == "edit_ambiguous"
    assert code("forge.edit", part=pid, params={"alton": 3}) == "param_unknown"
    assert code("forge.edit", part=pid, params={"ancho": 500}) == "forge_failed"
    assert code("forge.edit", part=pid) == "nothing_changes"
    assert "3 mm" in run("forge.read", part=pid)["source"]


def test_an_imported_part_can_be_followed_and_updated(rt, run, code, tmp_path):
    def put(shape, name="Base"):
        g = rt.project.geometry.add(shape, name)
        rt.edit("x", lambda d: (d.geometries.__setitem__(g.id, g), d.parts.__setitem__("p", d.parts["p"].model_copy(update={"geometry": g.id}) if "p" in d.parts else Part(id="p", name=name, geometry=g.id))))

    put(Box(60, 40, 20) - Pos(20, 0, 0) * Cylinder(4, 30))
    assert code("forge.edit", part="p", params={"a": 1}) == "not_forged"
    run("forge.adopt", part="p")
    hole = next(f.id for f in rt.project.document.geometries[rt.project.document.parts["p"].geometry].faces if f.kind == "cylinder")
    out = run("forge.edit", part="p", edits=[{"old": "  base = import original\n", "new": f"  base = import original\n  t = hole M4 on base.top at [-10, 0] mm\n  g = resize base.{hole} d 10 mm\n"}])
    assert out["volume_mm3"] == pytest.approx(48000 - PI * 25 * 20 - PI * 2.25**2 * 20, abs=0.1)
    path = tmp_path / "home" / "x.a3d"
    rt.project.save(path)
    run("project.open", path=str(path), discard=True)
    assert run("forge.read", part="p")["in_sync"], "la forma de partida se guarda con el proyecto"
    put(Box(70, 40, 20) - Pos(20, 0, 0) * Cylinder(4, 30))  # Llega otra versión del STEP
    assert not run("forge.read", part="p")["in_sync"] and code("forge.edit", part="p", edits=[{"old": "M4", "new": "M5"}]) == "design_drifted"
    out = run("forge.edit", part="p", edits=[{"old": "M4", "new": "M5"}], drift="rebase")
    assert out["size"][0] == 70 and out["volume_mm3"] == pytest.approx(56000 - PI * 25 * 20 - PI * 2.75**2 * 20, abs=0.1)


def test_try_finds_the_range_that_breaks(run, code):
    good = 'forgedown 1\npart "x" {\n param a = 10 mm in 8..30\n b = add box [a, a, a] at [0, 0, 0]\n r = round 2 mm edges b.top\n}'
    assert run("forge.try", source=good, count=10)["ok"]
    out = run("forge.try", source=good.replace("in 8..30", "in 3..30"), count=10)
    assert not out["ok"] and out["failed"][0]["params"]["a"] < 5
    assert code("forge.try", source=good.replace(" in 8..30", "")) == "no_ranges"


def test_numbers_are_written_in_the_unit_of_the_text():
    source = 'forgedown 1\npart "x" {\n param a = 2 cm in 1..5 cm\n param t = M4 of [M4, M5]\n param n = 3\n param f = a / 2\n}'
    out = with_params(source, {"a": 3, "t": "M5", "n": 4})
    assert "a = 3 cm in" in out and "t = M5 of" in out and "n = 4\n" in out
    assert pytest.raises(A3DError, with_params, source, {"f": 3}).value.code == "param_formula"
    assert str(Q(25.4, (1, 0, 0, 0))) == "25.4 mm"


# --- El editor de medidas ---------------------------------------------------------------------------


def test_params_are_told_in_the_unit_of_the_text():
    source = 'forgedown 1\npart "x" {\nparam ancho = 4 cm in 2..8 "Ancho"\nparam giro = 90 deg\nb = add box [ancho, 10 mm, 10 mm] at [0, 0, 0]\n}'
    assert engine.make(source).params[0] | {"line": 0} == {"name": "ancho", "label": "Ancho", "value": 4, "unit": "cm", "min": 2, "max": 8, "line": 0}
    assert "ancho = 5 cm in 2..8" in with_params(source, {"ancho": 5, "giro": 45}) and "giro = 45 deg" in with_params(source, {"giro": 45})


def test_glimpse_shows_without_changing_anything(rt, run):
    import base64

    from agent3d.core.geometry import MeshData

    source = 'forgedown 1\npart "x" {\nmaterial pla\nparam ancho = 40 mm in 20..80\nb = add box [ancho, 10 mm, 10 mm] at [0, 0, 0]\nmust size.x < 50 mm\n}'
    pid = run("forge.create", source=source)["part"]
    revision, stored = rt.project.revision, len(rt.project.geometry.ids())
    out = run("forge.glimpse", part=pid, params={"ancho": 60})
    mesh = MeshData.decode(base64.b64decode(out["mesh"]))
    assert float(mesh.positions[:, 0].max() - mesh.positions[:, 0].min()) == pytest.approx(60) and out["size"] == [60, 10, 10] and out["volume_mm3"] == 6000
    assert out["checks"][0]["ok"] is False
    assert rt.project.revision == revision and len(rt.project.geometry.ids()) == stored and "ancho = 40 mm" in run("forge.read", part=pid)["source"]
    assert rt.bus.execute("forge.glimpse", {"part": pid, "params": {"ancho": 90}}).error["code"] == "forge_failed"
    assert "forge_glimpse" not in str([s["name"] for s in __import__("agent3d.plugins.agent.tools", fromlist=["definitions"]).definitions("mcp")])


def test_what_a_new_ai_stumbled_on():
    """Lo que falló cuando otra IA diseñó cuatro piezas sin conocer el lenguaje (24-12-2026)."""
    # Una U: las dos bocas están en el mismo plano y cada una tiene su nombre
    handle = "asa = add tube [[-64, 0, 0], [-64, 0, 29], [64, 0, 29], [64, 0, 0]] mm d 12 mm bend 12 mm at [0, 0, 0]\n"
    out = make(handle + "izq = hole M4 insert depth 8 mm on asa.start\nder = hole M4 insert depth 8 mm on asa.end")
    assert [round(out.body.find("asa", n)[0].center[0]) for n in ("start", "end")] == [-64, 64]
    # Sin cara, [x, y] es sobre la mesa
    assert volume(BLOCK + "h = cut cylinder d 6 mm h 10 mm at [5, 0] mm") == pytest.approx(12000 - PI * 9 * 10)
    # Un número suelto con unidad tras una medida: dice qué sobra
    e = fails("param g = 12 mm\nc = add cylinder d g mm h 5 mm at [0, 0, 0]")
    assert "sobra «mm»" in e.message and "número" in e.hint
    # Asomar por fuera no es un error; casi no tocar, sí
    edge = make(BLOCK + "n = cut cylinder d 6 mm h 10 mm at [20, 0, 0] mm")
    assert not [n for n in edge.notes if "cae dentro" in n]
    for word in ("param", "must", "let"):
        assert "param nombre" in helping.topic(word) and "must mass" in helping.topic(word)


def test_a_side_hole_can_be_threaded_and_listed():
    """Un taladro lateral hecho con cut deja un cilindro recortado: listar agujeros y roscarlo fallaba por dentro."""
    knob = ("cubo = add cylinder d 14 mm h 12 mm at [0, 0, 0]\neje = cut cylinder d 6 mm h 14 mm at [0, 0, -1] mm\n"
            "lado = cut cylinder d 2.5 mm h 8 mm at [8, 0, 6] mm dir [-1, 0, 0]\n")
    from agent3d.core.geometry import GeometryStore
    from agent3d.plugins.retouch import solid as kernel

    shape = make(knob).body.shape
    store = GeometryStore()
    assert len(kernel.holes(shape, store.add(shape))) == 2
    assert "tallar esa rosca" in fails(knob + "rosca = thread lado.side screw M3").message, "llega al otro agujero: se niega con un mensaje, no con un fallo interno"
    plain = "b = add box [20, 20, 12] mm at [0, 0, 0]\nlado = cut cylinder d 2.5 mm h 8 mm at [11, 0, 6] mm dir [-1, 0, 0]\n"
    assert volume(plain + "rosca = thread lado.side screw M3") < volume(plain)


def test_a_round_that_does_not_fit_names_the_edge_and_fitting_does_the_rest():
    text = """forgedown 1
part "T" {
  base = add box [40, 40, 10] mm at [0, 0, 0]
  labio = add box [40, 40, 0.6] mm at [0, 0, 10] mm
  poste = add cylinder d 10 mm h 20 mm at [0, 0, 5] mm
  suave = round 3 mm edges poste.end & poste.side + poste.side & labio.top @@
}"""
    with pytest.raises(A3DError) as e:
        engine.make(text.replace("3 mm edges", "6 mm edges").replace("@@", ""))
    assert "poste" in e.value.message + str(e.value.hint) and "fitting" in str(e.value.hint) + e.value.message
    assert engine.make(text.replace("@@", "fitting")).body.shape.is_valid


def test_a_tube_that_changes_width():
    """Volumen contra la cuenta: con el centro de cada sección en el eje, es la integral de su área, también en las curvas."""
    cone = lambda a, b, long: math.pi * long / 3 * (a * a + a * b + b * b)  # noqa: E731
    made = lambda body: engine.make(f'forgedown 1\npart "P" {{\n{body}\n}}').body  # noqa: E731
    assert made("a = add tube [[0, 0, 0], [0, 0, 40]] mm d [8, 12] mm at [0, 0, 0]").volume == pytest.approx(cone(4, 6, 40), rel=1e-6)
    waist = made("a = add tube [[0, 0, 0], [0, 0, 20], [0, 0, 50]] mm d [10, 20, 10] mm at [0, 0, 0]")
    assert waist.volume == pytest.approx(cone(5, 10, 20) + cone(5, 10, 30), rel=1e-6)
    path = "[[0, 0, 0], [0, 0, 40], [40, 0, 40]] mm"
    half = 25 + 15 * math.pi / 4
    bent = made(f"a = add tube {path} d [8, 12, 8] mm bend 15 mm at [0, 0, 0]")
    assert bent.volume == pytest.approx(2 * cone(4, 6, half), rel=4e-3)
    pipe = made(f"a = add tube {path} d [8, 12, 8] mm hole [6, 9, 6] mm bend 15 mm at [0, 0, 0]")
    assert pipe.volume == pytest.approx(2 * (cone(4, 6, half) - cone(3, 4.5, half)), rel=8e-3)
    assert pipe.find("a", "bore") and pipe.find("a", "start") and pipe.find("a", "end")


@pytest.mark.parametrize("body, says", [("d [8, 12, 8, 9] mm", "4 diámetros"), ("d [20, 8] mm hole 10 mm", "no cabe")])
def test_a_tube_that_cannot_change_like_that(body, says):
    with pytest.raises(A3DError) as caught:
        engine.make(f'forgedown 1\npart "P" {{\na = add tube [[0, 0, 0], [0, 0, 40], [40, 0, 40]] mm {body} at [0, 0, 0]\n}}')
    assert says in caught.value.message
