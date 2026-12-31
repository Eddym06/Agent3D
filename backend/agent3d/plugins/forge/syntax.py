"""Lector de ForgeDown: de texto a árbol. Aquí no se sabe qué operaciones existen; eso lo dice `registry.py`.

Regla que lo hace ampliable: una operación es una palabra seguida de términos sueltos (`round 3 mm edges a.top`). El lector solo los separa.
Qué término es un campo y cuál un valor lo decide después `bind.py` con lo que la operación declaró. Una operación nueva no toca este archivo.
"""

from __future__ import annotations

import re
from collections import OrderedDict
from dataclasses import dataclass, field, fields, is_dataclass, replace
from functools import lru_cache
from typing import Any

from ...core.errors import A3DError
from .units import UNITS

VERSION = 1
MAX_SOURCE, MAX_LINES, MAX_DEPTH = 400_000, 12_000, 40  # Unas 2000 piezas sencillas


# --- Árbol ------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Num:
    value: float
    unit: str | None = None


@dataclass(frozen=True)
class Text:
    value: str


@dataclass(frozen=True)
class Name:
    id: str


@dataclass(frozen=True)
class Attr:
    of: Any
    name: str


@dataclass(frozen=True)
class Index:
    of: Any
    at: Any


@dataclass(frozen=True)
class List:
    items: tuple[Any, ...]
    unit: str | None = None  # `[0, 5, 2] mm`: va a los números que no la llevan


@dataclass(frozen=True)
class Call:
    name: str
    args: tuple[Any, ...]


@dataclass(frozen=True)
class Bin:
    op: str
    a: Any
    b: Any


@dataclass(frozen=True)
class Neg:
    a: Any


@dataclass
class Stmt:
    """Una línea. `kind`: param, let, must, set (material, color…) o step."""

    kind: str
    line: int
    name: str = ""
    word: str = ""  # Operación, o qué se ajusta en `set`
    terms: list[Any] = field(default_factory=list)
    value: Any = None
    low: Any = None
    high: Any = None
    options: Any = None
    label: str = ""
    when: Any = None
    span: tuple[int, int] = (0, 0)  # Dónde está `value` en el texto: así un deslizador cambia solo ese trozo
    library: bool = False  # El `use` toma un subconjunto de la biblioteca por su nombre


@dataclass
class Block:
    kind: str  # part | component | assembly | piece
    name: str
    line: int
    body: list[Stmt] = field(default_factory=list)
    params: list[Stmt] = field(default_factory=list)  # Solo en component
    pieces: list[Block] = field(default_factory=list)  # Solo en assembly
    label: str = ""  # Texto visible de una pieza o un conjunto
    reusable: bool = False  # Un assembly con nombre, fuera del principal
    library: str = ""  # Nombre con el que se pide esta entrada de la biblioteca
    text: str = ""  # Cómo estaba escrita, si es una pieza: dos textos iguales dan la misma
    mirror: tuple[str, str, Any] | None = None  # Una pieza en espejo: de cuál, en qué plano y cuánto se mueve ese plano


@dataclass
class Program:
    version: int
    part: Block  # La part, o el assembly. Así with_params encuentra sus medidas comunes.
    components: dict[str, Block]
    assembly: Block | None = None
    subassemblies: dict[str, Block] = field(default_factory=dict)
    library: dict[str, Block] = field(default_factory=dict)  # Subconjuntos pedidos a la biblioteca, por su nombre


# --- Piezas del texto -------------------------------------------------------------------------------

_TOKEN = re.compile(r"""
  (?P<skip>[ \t\r]+|//[^\n]*)
 |(?P<nl>\n)
 |(?P<num>\d+(?:\.\d+)?(?:[eE][-+]?\d+)?(?![\w]) | \d+(?:\.\d+)?(?=[^\W\d]))
 |(?P<str>"(?:[^"\\]|\\.)*")
 |(?P<id>M\d+\.\d+ | [^\W\d]\w*)
 |(?P<op>\.\.|<=|>=|==|!=|[-+*/()\[\]{},=<>&.:|])
""", re.X)


def unquote(text: str) -> str:
    """El texto entre comillas, con \\n, \\" y \\\\ ya resueltos. Cualquier otra barra queda tal cual."""
    body, out, i = text[1:-1].replace("\r\n", "\n").replace("\r", "\n"), [], 0
    while i < len(body):
        if body[i] == "\\" and i + 1 < len(body) and body[i + 1] in 'n"\\':
            out.append({"n": "\n", '"': '"', "\\": "\\"}[body[i + 1]])
            i += 2
        else:
            out.append(body[i])
            i += 1
    return "".join(out)


@dataclass(frozen=True)
class Token:
    kind: str
    text: str
    line: int
    start: int
    end: int
    before: bool  # Lleva espacio delante
    after: bool


class Problem(Exception):
    def __init__(self, line: int, message: str, hint: str | None = None) -> None:
        super().__init__(message)
        self.line, self.message, self.hint = line, message, hint


def fail(problems: list[Problem], code: str = "forge_syntax") -> A3DError:
    """Varios fallos en un solo error: así se corrigen de una vez."""
    said = [f"Línea {p.line}: {p.message}" for p in problems[:8]]
    more = f" Y {len(problems) - 8} más." if len(problems) > 8 else ""
    hints = list(dict.fromkeys((p.line, p.hint) for p in problems[:8] if p.hint))
    each = [f"Línea {n}: {h}" for n, h in hints] if len(problems) > 1 and len(hints) > 1 else [h for _, h in hints]  # Con varios, cada arreglo dice de cuál es
    out = A3DError(code, " ".join(said) + more, status=422, hint=" ".join([*each, "No se ha cambiado nada."]), details={"lines": [{"line": p.line, "message": p.message} for p in problems[:20]]})
    out.problems = problems  # type: ignore[attr-defined]  # Para juntarlos con los de otras piezas
    return out


def names(node: Any) -> set[str]:
    """Todo lo que nombra una línea: medidas, pasos y piezas."""
    if isinstance(node, Name):
        return {node.id}
    if isinstance(node, (list, tuple)):
        return set().union(*map(names, node)) if node else set()
    if is_dataclass(node) and not isinstance(node, type):
        return set().union(*(names(getattr(node, f.name)) for f in fields(node)))
    return set()


def tokens(source: str) -> list[Token]:
    if len(source) > MAX_SOURCE:
        raise A3DError("forge_big", f"El diseño pasa de {MAX_SOURCE} caracteres o {MAX_LINES} líneas.", status=422)
    out: list[Token] = []
    at, line, depth, design = 0, 1, 0, 1
    while at < len(source):
        m = _TOKEN.match(source, at)
        if m is None:
            raise fail([Problem(line, f"no se entiende «{source[at]}».", "Los textos van entre comillas dobles y los comentarios empiezan por //.")])
        kind, text = str(m.lastgroup), m.group()
        if kind == "nl":
            design += 1
            if design > MAX_LINES:
                raise A3DError("forge_big", f"El diseño pasa de {MAX_SOURCE} caracteres o {MAX_LINES} líneas.", status=422)
        if kind == "op" and text in "([":
            depth += 1
        elif kind == "op" and text in ")]":
            depth = max(0, depth - 1)
        if kind != "skip" and not (kind == "nl" and depth):
            after = m.end() >= len(source) or source[m.end()] in " \t\r\n"
            out.append(Token(kind, text, line, at, m.end(), at == 0 or source[at - 1] in " \t\r\n", after))
        line += 1 if kind == "nl" else text.count("\n") if kind == "str" else 0
        at = m.end()
    out.append(Token("nl", "\n", line, at, at, True, True))
    out.append(Token("end", "", line, at, at, True, True))
    return out


# --- Lector -----------------------------------------------------------------------------------------

SETTINGS = ("material", "color", "supply", "weighs")  # `finish` también, pero sin reservar la palabra: hay diseños con un paso que se llama así
RESERVED = {"forgedown", "part", "component", "assembly", "param", "let", "must", "when", "in", "of", "true", "false", "all", *SETTINGS}
ASSEMBLY_WORDS = {"piece", "place", "joint", "fit", "fixed", "revolute", "slider", "ball", "cylindrical", "on", "at", "dir", "turn", "lift", "flip", "axis", "limits",
                  "slide", "motor", "torque", "force", "speed", "to", "in", "kind", "clearance", "couple", "coupling", "mesh", "with"}


MAX_KEPT = 2000
_PIECES: OrderedDict[str, tuple[Block, int]] = OrderedDict()  # Piezas ya leídas, por su texto, y dónde empezaban


class Parser:
    def __init__(self, source: str) -> None:
        self.source = source
        self.t, self.i, self.problems, self.depth = tokens(source), 0, [], 0
        self.problems: list[Problem] = []

    @property
    def now(self) -> Token:
        return self.t[self.i]

    def take(self) -> Token:
        t = self.now
        self.i += t.kind != "end"
        return t

    def sees(self, *text: str) -> bool:
        return self.now.kind in ("op", "id") and self.now.text in text

    def need(self, text: str, why: str = "") -> Token:
        if not self.sees(text):
            raise Problem(self.now.line, f"falta «{text}»{why} antes de «{self._shown()}».")
        return self.take()

    def _shown(self) -> str:
        return {"nl": "fin de línea", "end": "fin del texto"}.get(self.now.kind, self.now.text)

    def ident(self, what: str) -> Token:
        if self.now.kind != "id":
            raise Problem(self.now.line, f"aquí va {what}, no «{self._shown()}».")
        return self.take()

    def blank(self) -> None:
        while self.now.kind == "nl":
            self.take()

    def program(self) -> Program:
        self.blank()
        try:
            head = self.now
            if not self.sees("forgedown"):
                raise Problem(head.line, "la primera línea tiene que ser «forgedown 1».")
            self.take()
            if self.now.kind != "num" or "." in self.now.text:
                raise Problem(head.line, "falta el número de versión: «forgedown 1».")
            version = int(self.take().text)
            if version != VERSION:
                raise Problem(head.line, f"este diseño es de la versión {version} y aquí se lee la {VERSION}.", "Actualiza Agent3D: el texto se conserva tal cual.")
        except Problem as p:
            raise fail([p]) from None
        parts: list[Block] = []
        assemblies: list[Block] = []
        components: dict[str, Block] = {}
        subassemblies: dict[str, Block] = {}
        while True:
            self.blank()
            if self.now.kind == "end":
                break
            try:
                block = self.block()
                if block.kind == "part":
                    parts.append(block)
                elif block.kind == "assembly" and block.reusable:
                    if block.name in subassemblies or block.name in components:
                        self.problems.append(Problem(block.line, f"el conjunto «{block.name}» ya existe."))
                    else:
                        subassemblies[block.name] = block
                elif block.kind == "assembly":
                    assemblies.append(block)
                elif block.name in components or block.name in subassemblies:
                    self.problems.append(Problem(block.line, f"el componente «{block.name}» ya existe."))
                else:
                    components[block.name] = block
            except Problem as p:
                self.problems.append(p)
                break
        if self.problems:
            raise fail(self.problems)
        mains = parts + assemblies
        if not mains:
            raise fail([Problem(1, "un diseño lleva una «part \"Nombre\" { … }» o un «assembly \"Nombre\" { … }».")])
        if len(mains) != 1:
            raise fail([Problem(mains[1].line, "un diseño lleva una sola part o un solo assembly, no dos.")])
        main = mains[0]
        return Program(version, main, components, main if main.kind == "assembly" else None, subassemblies)

    def block(self) -> Block:
        head = self.take()
        if head.text == "part":
            if self.now.kind != "str":
                raise Problem(head.line, "el nombre de la pieza va entre comillas: part \"Soporte\" { … }.")
            out = Block("part", unquote(self.take().text).strip() or "Pieza", head.line)
        elif head.text == "component":
            out = Block("component", self.fresh(self.ident("el nombre del componente")), head.line)
            self.need("(", " con sus medidas")
            while not self.sees(")"):
                t = self.ident("el nombre de una medida")
                s = Stmt("param", t.line, name=self.fresh(t))
                self.need(":", " y el valor por defecto")
                s.value = self.expr()
                out.params.append(s)
                if not self.sees(")"):
                    self.need(",")
            self.take()
        elif head.text == "assembly":
            if self.now.kind == "str":
                out = Block("assembly", unquote(self.take().text).strip() or "Conjunto", head.line)
                return self.assembly(out)
            if self.now.kind == "id":
                ident = self.fresh(self.ident("el nombre del subconjunto"))
                label = ident
                if self.now.kind == "str":
                    label = unquote(self.take().text).strip() or ident
                out = Block("assembly", ident, head.line, label=label, reusable=True)
                return self.assembly(out)
            raise Problem(head.line, "el nombre del conjunto va entre comillas: assembly \"Bisagra\" { … }, o un nombre para un subconjunto: assembly pinza \"Pinza\" { … }.")
        else:
            raise Problem(head.line, f"aquí va «part», «component» o «assembly», no «{head.text}».", "Todas las líneas del diseño van dentro de part \"Nombre\" { … } o assembly \"Nombre\" { … }.")
        self.body(out, head)
        return out

    def body(self, out: Block, head: Token) -> None:
        self.need("{")
        while True:
            self.blank()
            if self.sees("}"):
                self.take()
                return
            if self.now.kind == "end":
                raise Problem(head.line, f"falta cerrar «{out.name}» con «}}».")
            start = self.i
            try:
                st = self.statement()
                if st.kind in ("place", "joint", "fit", "couple", "coupling", "mesh", "use", "clear", "reach"):
                    raise Problem(st.line, f"«{st.kind}» solo vale dentro de un bloque assembly.")
                out.body.append(st)
                if self.now.kind not in ("nl", "end") and not self.sees("}"):
                    raise Problem(self.now.line, f"sobra «{self._shown()}».", "Cada línea lleva una sola orden.")
            except Problem as p:
                self.problems.append(p)
                self.depth = 0
                self.i = max(self.i, start + 1)
                while self.now.kind not in ("nl", "end"):
                    self.take()

    def assembly(self, out: Block) -> Block:
        """Bloque de conjunto: medidas comunes, piezas y después dónde va cada una, sus uniones y encajes."""
        self.need("{")
        seen_piece, taken = False, set()
        while True:
            self.blank()
            if self.sees("}"):
                self.take()
                return out
            if self.now.kind == "end":
                raise Problem(out.line, f"falta cerrar «{out.name}» con «}}».")
            start = self.i
            try:
                if self.sees("piece") and self.t[self.i + 1].kind == "id":
                    piece = self.piece_block()
                    if piece.name in taken:
                        raise Problem(piece.line, f"la pieza «{piece.name}» ya existe en el conjunto.")
                    out.pieces.append(piece)
                    taken.add(piece.name)
                    seen_piece = True
                elif self.sees("use") and self.i + 2 < len(self.t) and self.t[self.i + 1].kind == "id" and self.t[self.i + 2].text == "=":
                    use = self.use_block()
                    if use.name in taken:
                        raise Problem(use.line, f"la copia «{use.name}» ya existe en el conjunto.")
                    out.body.append(use)
                    taken.add(use.name)
                    seen_piece = True
                else:
                    st = self.statement()
                    if st.kind in ("param", "let", "must", "set"):
                        if seen_piece and st.kind != "must":
                            raise Problem(st.line, "las medidas comunes van arriba, antes de las piezas.")
                        out.body.append(st)
                    elif st.kind in ("place", "joint", "fit", "couple", "coupling", "mesh", "clear", "reach"):
                        if not seen_piece:
                            raise Problem(st.line, f"«{st.kind}» va después de las piezas.")
                        out.body.append(st)
                    else:
                        raise Problem(st.line, f"dentro de un conjunto no va «{st.kind}»: usa param, let, must, material, piece, use, place, joint, fit, couple, mesh, clear o reach.")
                if self.now.kind not in ("nl", "end") and not self.sees("}"):
                    raise Problem(self.now.line, f"sobra «{self._shown()}».", "Cada línea lleva una sola orden.")
            except Problem as p:
                self.problems.append(p)
                self.depth = 0
                self.i = max(self.i, start + 1)
                while self.now.kind not in ("nl", "end"):
                    self.take()

    def piece_block(self) -> Block:
        """Una pieza. Al cambiar una medida casi todas llegan con el mismo texto: esas se toman de la última lectura, corriendo sus líneas."""
        if self.t[self.i + 3 if self.t[self.i + 2].kind == "str" else self.i + 2].text == "mirror":
            head = self.now
            out = self._piece()
            out.text = self.source[head.start:self.t[self.i - 1].end]
            return out
        first, last = self.i, self._closing()
        if last is None or self.problems:
            return self._piece()
        head = self.t[first]
        text = self.source[head.start:self.t[last].end]
        if (kept := _PIECES.get(text)) is not None:
            _PIECES.move_to_end(text)
            self.i = last + 1
            block, at = kept
            down, along = head.line - block.line, head.start - at
            if not down and not along:
                return block
            return replace(block, line=head.line, body=[replace(x, line=x.line + down, span=(x.span[0] + along, x.span[1] + along)) for x in block.body])
        out = self._piece()
        out.text = text
        if not self.problems and self.i == last + 1:
            _PIECES[text] = out, head.start
            while len(_PIECES) > MAX_KEPT:
                _PIECES.popitem(last=False)
        return out

    def _closing(self) -> int | None:
        """La llave que cierra la pieza que empieza aquí."""
        deep = 0
        for i in range(self.i, len(self.t)):
            text = self.t[i].text
            if text == "{":
                deep += 1
            elif text == "}":
                deep -= 1
                if deep <= 0:
                    return i if deep == 0 else None
        return None

    def _piece(self) -> Block:
        head = self.take()
        if self.now.kind != "id":
            raise Problem(head.line, "la pieza lleva un nombre: piece hoja \"Hoja\" { … }.")
        name = self.fresh(self.take())
        if name in ASSEMBLY_WORDS:
            raise Problem(head.line, f"«{name}» es una palabra del conjunto y no puede ser el nombre de una pieza.")
        label = name
        if self.now.kind == "str":
            label = unquote(self.take().text).strip() or name
        out = Block("piece", name, head.line, label=label)
        if self.sees("mirror"):
            self._mirrored(out)
        else:
            self.body(out, head)
        return out

    def _mirrored(self, out: Block) -> None:
        """`piece derecha "Derecha" mirror izquierda across yz shift 10 mm`: sin llaves, porque no tiene pasos propios."""
        usual = 'Se escribe piece derecha "Derecha" mirror izquierda across yz, y shift 10 mm si el plano no pasa por el origen.'
        self.take()
        of = self.ident("la pieza que se refleja").text
        if not self.sees("across"):
            raise Problem(out.line, f"a «{out.name}» le falta el plano del espejo.", usual)
        self.take()
        plane = self.ident("el plano: xy, xz o yz").text
        if plane not in ("xy", "xz", "yz"):
            raise Problem(out.line, f"«{plane}» no es un plano: usa xy, xz o yz.", usual)
        shift = None
        if self.sees("shift"):
            self.take()
            shift = self.expr()
        if self.sees("{"):
            raise Problem(out.line, f"«{out.name}» es un espejo y no lleva pasos propios.", "Lo que sea distinto en este lado, ponlo en otra pieza o quita el espejo.")
        out.mirror = (of, plane, shift)

    def use_block(self) -> Stmt:
        """`use copia = conjunto medida valor …`: una copia de un subconjunto dentro de otro.
        `use copia = biblioteca.nombre …` toma un componente de la biblioteca por su nombre."""
        head = self.take()
        name = self.fresh(self.ident("el nombre de la copia"))
        self.need("=", " y el conjunto que se usa")
        sub = self.ident("el nombre del subconjunto")
        if self.sees("."):
            self.take()
            if sub.text != "biblioteca":
                raise Problem(head.line, f"«{sub.text}.» no vale en un uso: la biblioteca se escribe «biblioteca.nombre».", "Ejemplo: use copia = biblioteca.soporte_servo_l")
            component = self.ident("el nombre del componente de la biblioteca")
            out = Stmt("use", head.line, name=name, word=component.text, library=True)
        else:
            out = Stmt("use", head.line, name=name, word=sub.text)
        self.terms(out)
        return out

    def fresh(self, t: Token) -> str:
        if t.text in RESERVED:
            raise Problem(t.line, f"«{t.text}» es una palabra del lenguaje y no puede ser un nombre.")
        return t.text

    def statement(self) -> Stmt:
        t = self.ident("un nombre u orden")
        if t.text == "param":
            s = Stmt("param", t.line, name=self.fresh(self.ident("el nombre de la medida")))
            self.need("=")
            begin = self.now.start
            s.value = self.expr()
            s.span = (begin, self.t[self.i - 1].end)
            if self.sees("in"):
                self.take()
                s.low = self.expr()
                self.need("..", " entre el mínimo y el máximo")
                s.high = self.expr()
            elif self.sees("of"):
                self.take()
                s.options = self.expr()
            if self.now.kind == "str":
                s.label = unquote(self.take().text)
            return s
        if t.text == "let":
            s = Stmt("let", t.line, name=self.fresh(self.ident("el nombre del valor")))
            self.need("=")
            s.value = self.expr(compare=True)
            return s
        if t.text == "must":
            begin = self.now.start
            s = Stmt("must", t.line, value=self.expr(compare=True))
            s.span = (begin, self.t[self.i - 1].end)
            if self.now.kind == "str":
                s.label = unquote(self.take().text)
            return s
        if t.text in SETTINGS or t.text == "finish" and not self.sees("="):
            return Stmt("set", t.line, word=t.text, value=self.expr())
        if t.text in ("place", "joint", "fit", "couple", "coupling", "mesh", "clear", "reach") and self._action(t):
            return self.action(t)
        if t.text == "use" and self.now.kind == "id" and self.i + 1 < len(self.t) and self.t[self.i + 1].text == "=":
            return self.use_block()
        s = Stmt("step", t.line, name=self.fresh(t))
        if not self.sees("="):
            raise Problem(t.line, f"a «{t.text}» le falta «=»: cada paso se escribe «nombre = operación …».", "Órdenes sin «=»: param, let, must, material, color, finish, supply.")
        self.take()
        s.word = self.ident("una operación").text
        self.terms(s)
        return s

    def _action(self, t: Token) -> bool:
        """Distingue una orden de conjunto de un paso que se llame place, joint, fit, couple o mesh."""
        if t.text == "place":
            return not self.sees("=")
        return self.now.kind == "id" and self.i + 1 < len(self.t) and self.t[self.i + 1].text == "="

    def action(self, t: Token) -> Stmt:
        s = Stmt(t.text, t.line, word=t.text)
        s.name = self.fresh(self.ident("la pieza o la orden"))
        if t.text != "place":
            self.need("=")
        self.terms(s)
        return s

    def terms(self, s: Stmt) -> None:
        while self.now.kind not in ("nl", "end") and not self.sees("}"):
            if self.sees("when"):
                self.take()
                s.when = self.expr(compare=True)
                break
            s.terms.append(self.expr(loose=True))

    # Fórmulas. `loose`: se están leyendo términos separados por espacios, y « -2 mm» empieza uno nuevo.
    def expr(self, loose: bool = False, compare: bool = False) -> Any:
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise Problem(self.now.line, "hay demasiados paréntesis anidados.")
        a = self.sum(loose)
        if compare and self.sees("<", ">", "<=", ">=", "==", "!="):
            a = Bin(self.take().text, a, self.sum(False))
        self.depth -= 1
        return a

    def _joins(self, loose: bool, *ops: str) -> bool:
        t = self.now
        return t.kind == "op" and t.text in ops and not (loose and t.text in "+-" and t.before and not t.after)

    def sum(self, loose: bool) -> Any:
        a = self.meet(loose)
        while self._joins(loose, "+", "-"):
            a = Bin(self.take().text, a, self.meet(loose))
        return a

    def meet(self, loose: bool) -> Any:
        """«a & b + c & d» son dos parejas de caras: & une más fuerte que +."""
        a = self.product(loose)
        while self._joins(loose, "&"):
            a = Bin(self.take().text, a, self.product(loose))
        return a

    def product(self, loose: bool) -> Any:
        a = self.unary(loose)
        while self._joins(loose, "*", "/"):
            a = Bin(self.take().text, a, self.unary(loose))
        return a

    def unary(self, loose: bool) -> Any:
        if self.sees("-"):
            self.take()
            return Neg(self.unary(loose))
        return self.atom()

    def unit(self) -> str | None:
        if self.now.kind != "id" or self.now.text not in UNITS:
            return None
        out = self.take().text
        while self.sees("/") and self.t[self.i + 1].kind == "id" and self.t[self.i + 1].text in UNITS and not self.now.before:
            self.take()
            out += "/" + self.take().text
        return out

    def atom(self) -> Any:
        t = self.now
        if t.kind == "num":
            self.take()
            return Num(float(t.text), self.unit())
        if t.kind == "str":
            return Text(unquote(self.take().text))
        if self.sees("("):
            self.take()
            a = self.expr(compare=True)
            self.need(")")
            return a
        if self.sees("["):
            return self.items()
        if t.kind != "id":
            raise Problem(t.line, f"aquí falta un valor, no «{self._shown()}».")
        a: Any = Name(self.take().text)
        if self.sees("(") and not self.now.before:
            self.take()
            args = []
            while not self.sees(")"):
                args.append(self.expr(compare=True))
                if not self.sees(")"):
                    self.need(",")
            self.take()
            a = Call(t.text, tuple(args))
        while not self.now.before and self.sees(".", "["):
            if self.take().text == ".":
                a = Attr(a, self.ident("el nombre de una cara o paso").text)
            else:
                a = Index(a, self.expr())
                self.need("]")
        return a

    def items(self) -> List:
        self.take()
        out = []
        while not self.sees("]"):
            out.append(self.expr())
            if not self.sees("]"):
                self.need(",", " entre los valores de la lista")
        self.take()
        return List(tuple(out), self.unit())


@lru_cache(maxsize=8)
def parse(source: str) -> Program:
    """El árbol del texto. Se guardan los últimos, porque crear, cambiar y leer un diseño piden el mismo varias veces: quien lo use no lo toca."""
    return Parser(source).program()


def show(node: Any) -> str:
    """El árbol otra vez en texto, para los mensajes."""
    match node:
        case Num(v, u):
            return f"{v:g}" + (f" {u}" if u else "")
        case Text(v):
            safe = v.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
            return f'"{safe}"'
        case Name(v):
            return v
        case Attr(a, n):
            return f"{show(a)}.{n}"
        case Index(a, i):
            return f"{show(a)}[{show(i)}]"
        case List(items, u):
            return "[" + ", ".join(map(show, items)) + "]" + (f" {u}" if u else "")
        case Call(n, args):
            return f"{n}({', '.join(map(show, args))})"
        case Bin(op, a, b):
            rank = lambda n: {"*": 3, "/": 3, "&": 2, "+": 1, "-": 1}.get(n.op, 0) if isinstance(n, Bin) else 4  # noqa: E731
            own = {"*": 3, "/": 3, "&": 2, "+": 1, "-": 1}.get(op, 0)
            left, right = (f"({show(x)})" if rank(x) < own + extra else show(x) for x, extra in ((a, 0), (b, 1)))
            return f"{left} {op} {right}"
        case Neg(a):
            return f"-({show(a)})" if isinstance(a, Bin) else f"-{show(a)}"
    return str(node)
