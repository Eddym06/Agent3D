"""La ayuda sale del registro: una operación nueva aparece aquí, en la referencia y en los errores sin escribir nada más."""

from __future__ import annotations

from ...core.errors import A3DError
from . import ops  # noqa: F401
from .evaluate import close
from .registry import DRAWS, FUNCS, KINDS, OPS, PLACE, SHAPES, Entry, Field

EXAMPLE = '''forgedown 1
part "Escuadra" {
  material petg
  param ancho  = 40 mm in 24..80 "Ancho"
  param fondo  = 60 mm in 40..120 "Fondo"
  param alto   = 50 mm in 40..100 "Alto"
  param grueso = 5 mm in 3..8 "Grueso"

  pie       = add box [ancho, fondo, grueso] at [0, -fondo/2, 0]
  pared     = add box [ancho, grueso, alto] at [0, -grueso/2, 0]
  tornillos = hole M4 on pie.top at row([-ancho/4, -fondo/5], [ancho/4, -fondo/5], 2)
  refuerzo  = round 3 mm edges pie.top & pared.front   // el rincón
  cantos    = round 1 mm edges pie.sides & pie.top convex

  must mass < 60 g "que no pese"
}'''

RULES = """ForgeDown describe una pieza en texto. Se lee de arriba abajo, una orden por línea. mm, Z arriba, X a la derecha, −Y hacia quien mira.

ÓRDENES
  param nombre = 40 mm in 20..80 "Etiqueta"   medida cambiable; también param talla = M4 of [M3, M4, M5]
  let nombre = fórmula o lista                valor calculado
  nombre = operación valores campo valor …    un paso; al final, «when alto > 50 mm»
  must mass < 60 g "motivo"                   se comprueba: volume, area, mass (con material), size.x|y|z o tus medidas
  material pla · color "#3366cc" · supply print|buy|cut|make
  // comentario

UNIDADES. Longitud y ángulo la llevan: 5 mm, 30 deg; en lista, al final: [0, 10, 5] mm. Número suelto: cantidad o proporción (2*grueso; grueso + 2 no).
SITIO. at [x, y, z] es el centro de la base; on cara apoya en ella (add sale, cut y hole entran) y at [x, y] desde su centro (de frente: x derecha, y arriba; horizontal: X e Y). on xy|xz|yz (+Z, −Y, +X). center: mitad a cada lado.
RECORRIDOS. tube, sweep y coil siguen puntos [x, y, z] en sus ejes, que coloca at. Quiebros con bend (sin él: diámetro en tube, doble del punto más lejano en sweep); un corte los recorre hacia dentro; repetir el primero cierra. Caras: start, end, sides, side[0], bore.
CARAS. paso.cara sigue a la cara aunque cambien las medidas: top bottom left right front back, start, end, sides, side[0]. En un corte, bottom es el fondo. Varias: a.top + b.top.
ARISTAS. a.top & b.front = donde se tocan; a & b + c & d; a.top = todas las suyas; all; convex o concave filtran.
ORDEN. Formas y cortes, copias, hollow y al final round y chamfer. Lo que el vaciado siga va antes de hollow (o con r en box). Lo redondeado no se copia. Con «round … all convex», taladra después.
COMPONENTES. Fuera de part: component pata(d: 8 mm, h: 20 mm) { cuerpo = add cylinder d d h h at [0, 0, 0] }; se usa pata h 30 mm on pie.bottom at [10, 10] mm; caras: p1.cuerpo.end."""
CHAPA = "CHAPA. sheet: base; bend: pestaña (largo≥radio+2·grosor); relief: alivio antes de doblar; unfold: desplegado (K 0.4, borrador)."

ORDERS = {"param", "let", "must", "when", "material", "color", "supply", "unidades", "units"}  # Se explican juntas

DRAWN = """DIBUJOS PLANOS (z=0, no cambian la pieza). Con at [x, y] (lista: copias) y turn:
  rect [x, y] r? · circle d · polygon sides across · capsule length width · trace [[x, y]…] (3.er valor: radio de esquina) · svg "M …" · dxf texto
  join a b · minus a b · common a b · fillet dibujo r [concave] · offset dibujo by 2 mm
Se usan en add, cut, keep (con h; sin él atraviesan), revolve (x radio) y sweep. Cada tramo da una cara: paso.side[i], corner[i] en arcos. Ej.: r = rect [80, 50] mm r 4 mm · placa = add r h 5 mm at [0, 0, 0]"""


def _field(f: Field) -> str:
    name = f.name if not f.bare else f"({f.name})"
    return name + ("" if f.required or f.kind == "flag" else "?")


def _line(e: Entry) -> str:
    return f"  {e.name}: {e.doc}. {' '.join(_field(f) for f in e.fields if f not in PLACE)}".rstrip()


def overview() -> str:
    last = lambda x: x.example.splitlines()[-1]  # noqa: E731
    return "\n".join([RULES, CHAPA, "", "FORMAS para add, cut y keep. Sin nombre: entre paréntesis; opcional: ?. Además: on at dir turn lift center.", *(f"{_line(x)}   Ej.: {last(x)}" for x in SHAPES.values()),
                      "", "OPERACIONES", *(f"{_line(x)}   Ej.: {last(x)}" for x in OPS.values()), "", DRAWN,
                      "", "FUNCIONES: " + " · ".join(x.example for x in FUNCS.values()), "", "EJEMPLO", EXAMPLE])


def describe(e: Entry) -> str:
    out = [f"{e.name}: {e.doc}.", ""]
    for f in e.fields:
        marks = [KINDS[f.kind] if f.kind != "word" else " | ".join(f.words), *(["obligatorio"] if f.required else []), *(["puede ir sin su nombre"] if f.bare else []), *([f"por defecto {f.default}"] if f.default not in (None, "") else [])]
        out.append(f"- {f.name} ({', '.join(marks)}): {f.doc}")
    if e.faces:
        out += ["", ("Tramos: " if e.group == "draw" else "Caras: ") + "; ".join(f"{k}, {v}" for k, v in e.faces.items())]
    return "\n".join([*out, "", "Ejemplo:", *("  " + x for x in e.example.splitlines())])


def topic(name: str) -> str:
    table = {**OPS, **SHAPES, **DRAWS, **FUNCS}
    if name in ORDERS:
        return RULES.split("SITIO.")[0].split("\n\n", 1)[1].rstrip()
    if name in {f.name for f in PLACE}:
        return "Dónde se pone una forma:\n" + "\n".join(f"- {f.name} ({KINDS[f.kind]}): {f.doc}" for f in PLACE)
    if name == "all":
        return "\n\n".join(describe(e) for e in table.values())
    if name not in table:
        raise A3DError("topic_unknown", f"No hay ayuda de «{name}».{close(name, table)}", status=404, hint=f"Operaciones: {', '.join(OPS)}. Formas: {', '.join(SHAPES)}. Dibujos: {', '.join(DRAWS)}. Funciones: {', '.join(FUNCS)}.")
    return describe(table[name])


def reference() -> str:
    """`docs/forgedown/referencia.md`, entera."""
    out = ["# Referencia de ForgeDown 1", "", "La escribe `python -m agent3d.cli skill` a partir del registro (`backend/agent3d/plugins/forge/`). No la edites a mano.", ""]
    for title, table in (("Operaciones", OPS), ("Formas", SHAPES), ("Dibujos", DRAWS), ("Funciones", FUNCS)):
        out += [f"## {title}", ""]
        for e in table.values():
            out += [f"### `{e.name}`", f"{e.doc}.", ""]
            if e.fields:
                out += ["| Campo | Qué es | |", "|---|---|---|"]
                for f in e.fields:
                    kind = KINDS[f.kind] if f.kind != "word" else " o ".join(f"`{w}`" for w in f.words)
                    flags = "; ".join([*(["obligatorio"] if f.required else []), *(["sin nombre"] if f.bare else []),
                                       *([f"por defecto {f.default}"] if f.kind != "flag" and f.default not in (None, "") else [])])
                    out.append(f"| `{f.name}` | {f.doc}. {kind[0].upper() + kind[1:]} | {flags} |")
                out.append("")
            if e.faces:
                out += [("Tramos: " if e.group == "draw" else "Caras: ") + "; ".join(f"`{k}`, {v}" for k, v in e.faces.items()) + ".", ""]
            out += ["```", e.example, "```", ""]
    return "\n".join(out).rstrip() + "\n"
