"""Lector de ForgeDown: de texto a árbol. Aquí no se sabe qué operaciones existen; eso lo dice `registry.py`.

Regla que lo hace ampliable: una operación es una palabra seguida de términos sueltos (`round 3 mm edges a.top`). El lector solo los separa.
Qué término es un campo y cuál un valor lo decide después `bind.py` con lo que la operación declaró. Una operación nueva no toca este archivo.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from ...core.errors import A3DError
from .units import UNITS

VERSION = 1
MAX_SOURCE, MAX_LINES, MAX_DEPTH = 60_000, 1_500, 40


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


@dataclass
class Block:
    kind: str  # part | component
    name: str
    line: int
    body: list[Stmt] = field(default_factory=list)
    params: list[Stmt] = field(default_factory=list)  # Solo en component


@dataclass
class Program:
    version: int
    part: Block
    components: dict[str, Block]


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
    hints = list(dict.fromkeys(p.hint for p in problems[:8] if p.hint))
    return A3DError(code, " ".join(said) + more, status=422, hint=" ".join([*hints[:3], "No se ha cambiado nada."]), details={"lines": [{"line": p.line, "message": p.message} for p in problems[:20]]})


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

SETTINGS = ("material", "color", "supply")
RESERVED = {"forgedown", "part", "component", "assembly", "param", "let", "must", "when", "in", "of", "true", "false", "all", *SETTINGS}


class Parser:
    def __init__(self, source: str) -> None:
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
        components: dict[str, Block] = {}
        while True:
            self.blank()
            if self.now.kind == "end":
                break
            try:
                block = self.block()
                if block.kind == "part":
                    parts.append(block)
                elif block.name in components:
                    self.problems.append(Problem(block.line, f"el componente «{block.name}» ya existe."))
                components[block.name] = block if block.kind == "component" else components.get(block.name)  # type: ignore[assignment]
            except Problem as p:
                self.problems.append(p)
                break
        if self.problems:
            raise fail(self.problems)
        if len(parts) != 1:
            raise fail([Problem(parts[1].line if parts else 1, "un diseño lleva una sola «part \"Nombre\" { … }».", "Los conjuntos de varias piezas (assembly) aún no existen: crea un diseño por pieza.")])
        return Program(version, parts[0], {k: v for k, v in components.items() if v is not None})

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
        else:
            raise Problem(head.line, f"aquí va «part» o «component», no «{head.text}».", "Todas las líneas del diseño van dentro de part \"Nombre\" { … }.")
        self.need("{")
        while True:
            self.blank()
            if self.sees("}"):
                self.take()
                return out
            if self.now.kind == "end":
                raise Problem(head.line, f"falta cerrar «{out.name}» con «}}».")
            start = self.i
            try:
                out.body.append(self.statement())
                if self.now.kind not in ("nl", "end") and not self.sees("}"):
                    raise Problem(self.now.line, f"sobra «{self._shown()}».", "Cada línea lleva una sola orden.")
            except Problem as p:
                self.problems.append(p)
                self.depth = 0
                self.i = max(self.i, start + 1)
                while self.now.kind not in ("nl", "end"):
                    self.take()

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
        if t.text in SETTINGS:
            return Stmt("set", t.line, word=t.text, value=self.expr())
        s = Stmt("step", t.line, name=self.fresh(t))
        if not self.sees("="):
            raise Problem(t.line, f"a «{t.text}» le falta «=»: cada paso se escribe «nombre = operación …».", "Órdenes sin «=»: param, let, must, material, color, supply.")
        self.take()
        s.word = self.ident("una operación").text
        while self.now.kind not in ("nl", "end") and not self.sees("}"):
            if self.sees("when"):
                self.take()
                s.when = self.expr(compare=True)
                break
            s.terms.append(self.expr(loose=True))
        return s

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


def parse(source: str) -> Program:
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
