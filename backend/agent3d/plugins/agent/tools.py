"""Una sola fuente para MCP, OpenAI, Anthropic y Gemini: el registro de comandos."""

from __future__ import annotations

import base64
import difflib
import io
import json
import re
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from ...core.bus import CommandSpec, registry
from ...core.errors import A3DError
from ...core.sharing import WHO
from . import presence
from .shorten import START, shorten, weight
from .toolset import ALIASES, GROUPS, LIGHT

if TYPE_CHECKING:
    from ...core.runtime import Runtime

Format = Literal["openai", "openai-responses", "anthropic", "gemini", "mcp"]
MAX_PNG = 600_000  # En base64 ocupa un tercio más
_CONFIRM = {
    "type": "boolean",
    "description": "true solo si el usuario ya aprobó esta acción concreta. Nunca lo decidas por tu cuenta.",
}
_LOOK = {"type": "boolean", "description": "true = con una imagen"}
_AS = {"type": "string"}  # Quién llama, si trabajan varias IA. Se explica una vez, en `team`: aquí se repetiría en cada herramienta
_KIND = {"query": "consulta", "edit": "cambia el proyecto", "session": "cambia la vista", "control": "acción"}
MAX_STEPS = 20
MAX_FIELD = 1200  # Una forma anidada más larga se resume; do="help" la da entera
_REF = re.compile(r"\$(\d+)((?:\.\w+)+)")
BATCH = "batch"
BATCH_TEXT = (
    "Varias herramientas en una sola llamada, en orden; se detiene en el primer error. Un argumento \"$1.id\" toma el campo `id` del resultado "
    "del paso 1 (vale \"$2.parts.0\"). Úsalo siempre que ya sepas los pasos, por ejemplo crear un estudio, sujetar, cargar y calcular. "
    f"Máximo {MAX_STEPS}. Las acciones que piden permiso no entran: llámalas solas. Ejemplo: "
    '{"steps": [{"tool": "fea_study", "args": {"do": "create", "part": "p_1a2b3c4d"}}, '
    '{"tool": "fea_study", "args": {"do": "set_fixture", "study": "$1.id", "faces": ["f_9c8b7a6d"]}}, {"tool": "fea_solve", "args": {"study": "$1.id"}}]}'
)


def portable_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """JSON Schema que entienden todos los proveedores: sin $ref, sin títulos y sin prefixItems."""
    defs = schema.get("$defs", {})

    def walk(node: Any, props: bool = False) -> Any:
        if isinstance(node, list):
            return [walk(n) for n in node]
        if not isinstance(node, dict):
            return node
        if not props and "$ref" in node:
            target = walk(defs[node["$ref"].split("/")[-1]])
            return {**target, **{k: walk(v) for k, v in node.items() if k != "$ref"}}
        out = {}
        for k, v in node.items():
            if not props and k in ("$defs", "title", "discriminator"):
                continue
            if not props and k == "prefixItems":
                kinds = {json.dumps(walk(i), sort_keys=True) for i in v}
                out["items"] = json.loads(kinds.pop()) if len(kinds) == 1 else {}
                continue
            if k in ("default", "const", "enum", "examples") and not props:
                out[k] = v
                continue
            out[k] = walk(v, props=(k == "properties" and not props))
        return out

    result = walk(schema)
    result.setdefault("properties", {})
    return result


def _gemini(node: Any, props: bool = False) -> Any:
    """Gemini no admite additionalProperties ni la unión con null: usa nullable."""
    if isinstance(node, list):
        return [_gemini(n) for n in node]
    if not isinstance(node, dict):
        return node
    if props:
        return {k: _gemini(v) for k, v in node.items()}
    node = {k: v for k, v in node.items() if k not in ("additionalProperties", "exclusiveMinimum", "exclusiveMaximum", "default")}
    options = node.get("anyOf")
    if options and any(o.get("type") == "null" for o in options):
        rest = [o for o in options if o.get("type") != "null"]
        base = {k: v for k, v in node.items() if k != "anyOf"}
        return {**_gemini(rest[0] if len(rest) == 1 else {"anyOf": rest}), **_gemini(base), "nullable": True}
    if "const" in node:
        node["enum"] = [node.pop("const")]
    return {k: _gemini(v, props=k == "properties") for k, v in node.items()}


def agent_specs() -> list[CommandSpec]:
    return [s for s in registry.all() if s.agent and not s.name.startswith("test.")]


_COMMAND = re.compile(r"(?<![\w.«\"/])[a-z]+\.[a-z_]+\b(?!\.\w)")


def tool_names(text: str) -> str:
    """Los textos citan comandos («parts.snap») y la IA llama a herramientas. Entre comillas se queda como está: ahí se pide el comando."""
    known = {s.name: called(s.name) for s in agent_specs()}
    return _COMMAND.sub(lambda m: known.get(m[0], m[0]), text)


def called(command: str) -> str:
    """Cómo pide la IA un comando: parts_place(do="move"), o su nombre si va suelto."""
    if command in ALIASES:
        tool, action = ALIASES[command]
        return f'{tool}(do="{action}")'
    return command.replace(".", "_")


def _translated(node: Any) -> Any:
    if isinstance(node, list):
        return [_translated(n) for n in node]
    if not isinstance(node, dict):
        return node
    return {k: tool_names(v) if k == "description" and isinstance(v, str) else _translated(v) for k, v in node.items()}


def describe(spec: CommandSpec) -> str:
    text = tool_names(spec.description)
    if spec.job:
        text += f"\nCálculo en segundo plano: si no termina a tiempo devuelve un trabajo; sigue con {called('jobs.wait')}."
    if spec.confirm:
        text += f"\nPide permiso al usuario antes de usarla: {spec.confirm}"
    if spec.examples:
        text += "\nEjemplos: " + "; ".join(json.dumps(e, ensure_ascii=False) for e in spec.examples[:3])
    return text


def tool_schema(spec: CommandSpec) -> dict[str, Any]:
    schema = _translated(portable_schema(spec.schema()))
    if spec.confirm:
        schema["properties"]["confirmed"] = _CONFIRM
    return schema


def _sentence(text: str) -> str:
    first = " ".join(text.split("\n\n")[0].split())
    return re.split(r"(?<=\.) (?=[A-ZÁÉÍÓÚ¿`])", first)[0]


def _variants(field: dict[str, Any]) -> list[str]:
    """Las clases de un campo que cambia según `kind`, en una línea cada una: {kind: "mass", max_kg*, parts}."""
    out = []
    for o in [x for y in [field, *field.get("anyOf", [])] for x in [*y.get("oneOf", []), *(y.get("anyOf", []) if y is not field else [])]]:
        props = o.get("properties", {})
        if "const" not in props.get("kind", {}):
            continue
        required = o.get("required", [])
        rest = "".join(f", {n}{'*' if n in required else ''}" for n in props if n != "kind")
        about = (o.get("description") or "").split("\n")[0].split(". ")[0].rstrip(".")
        out.append(f'{{kind: "{props["kind"]["const"]}"{rest}}}' + (f" = {about}" if about else ""))
    return out


def _lean(node: Any) -> Any:
    """Quita de los objetos anidados lo que no dice nada nuevo: el largo máximo de un texto, que se pueda dejar en nada, un `null` por defecto donde ya se admite null, y que no caben campos de más (el servidor los rechaza igual)."""
    if isinstance(node, list):
        return [_lean(x) for x in node]
    if not isinstance(node, dict):
        return node
    # «O nada» sobra en un dato opcional: basta con no enviarlo. Se deja donde su explicación le da un sentido propio.
    some = [o for o in node.get("anyOf", []) if o != {"type": "null"}] if isinstance(node.get("anyOf"), list) else []
    if some and len(some) < len(node["anyOf"]) and "null" not in str(node.get("description", "")):
        rest = {k: v for k, v in node.items() if k != "anyOf"}
        node = {**some[0], **rest} if len(some) == 1 else {**rest, "anyOf": some}
    return {k: _lean(v) for k, v in node.items() if not (k == "maxLength" and isinstance(v, int)) and not (k == "additionalProperties" and v is False) and not (k == "default" and v in (None, "") and not isinstance(v, dict))}


def _brief(field: dict[str, Any]) -> dict[str, Any]:
    """Los objetos muy anidados ocupan más que el resto de la herramienta junta: se anuncian y se explican al pedirlos."""
    field = _lean(field)
    if len(json.dumps(field, ensure_ascii=False)) <= MAX_FIELD:
        return field
    options = [o for o in field.get("anyOf", [field]) if o.get("type") != "null"]
    kind = options[0].get("type", "object")
    shapes = _variants(field)
    tail = f"Una de: {' | '.join(shapes)}" if shapes else 'Su forma exacta: do="help".'
    short = {"type": kind, "description": f"{field.get('description', '')} {tail}".strip()}
    if kind == "array":
        short["items"] = {"type": "object"}
    return short


def _bare(shape: dict[str, Any]) -> dict[str, Any]:
    """Solo de qué clase es un campo, para las herramientas que explican los suyos cuando se les pide."""
    if "enum" in shape:
        return {"type": "string", "enum": shape["enum"]} if all(isinstance(x, str) for x in shape["enum"]) else {"enum": shape["enum"]}
    options = [o.get("type") for o in shape.get("anyOf", [shape])]
    kinds = list(dict.fromkeys(k for k in options if isinstance(k, str) and k != "null"))
    if "array" in kinds:
        item = next((o.get("items") for o in shape.get("anyOf", [shape]) if o.get("type") == "array"), None) or {}
        return {"type": "array", "items": {"type": item["type"]} if isinstance(item.get("type"), str) and item["type"] != "array" else {}} if len(kinds) == 1 else {}
    return {"type": kinds[0]} if len(kinds) == 1 and len(kinds) == len(options) else {}


def _merged(tool: str, actions: dict[str, str]) -> tuple[str, dict[str, Any], list[CommandSpec]]:
    """Una herramienta para varios comandos: su texto, su esquema (la unión de los parámetros) y sus comandos."""
    title = GROUPS[tool][0]
    specs = [registry.get(c) for c in actions.values()]
    light = tool in LIGHT
    ask = 'antes de usar una opción por primera vez, do="help" con of="esa opción" explica sus campos.' if light else 'do="help" solo si falla.'
    lines, fields = [f"{title}. Elige `do` (* = obligatorio); {ask}"], {}
    for action, spec in zip(actions, specs, strict=True):
        schema = tool_schema(spec)
        required = set(schema.get("required", []))
        names = [n + ("*" if n in required else "") for n in schema["properties"] if n != "confirmed"]
        extra = [_KIND[spec.kind]] + (["pide permiso"] if spec.confirm else []) + (["cálculo largo"] if spec.job else [])
        lines.append(f"- {action} ({', '.join(extra)}): {_sentence(tool_names(spec.description))} {', '.join(names)}".rstrip())
        for name, field in schema["properties"].items():
            if name != "confirmed":
                fields.setdefault(name, []).append((action, _brief({k: v for k, v in field.items() if k != "default"})))
    shown = next(((a, s.examples[0]) for a, s in zip(actions, specs, strict=True) if s.examples and s.examples[0]), None)
    if shown:
        lines.append(f"Ejemplo: {json.dumps({'do': shown[0], **shown[1]}, ensure_ascii=False)}")
    properties: dict[str, Any] = {"do": {"type": "string", "enum": [*actions, "help"]},
                                  "of": {"type": "string", "description": "Con help: qué opción"}}
    for name, uses in fields.items():
        shapes: dict[str, dict[str, Any]] = {}
        texts: dict[str, list[str]] = {}
        for action, field in uses:
            shape = {k: v for k, v in field.items() if k != "description"}
            # «X» en una acción y «X o nada» en otra: se dejan las opciones sueltas, sin repetir ni anidar.
            for one in shape["anyOf"] if set(shape) == {"anyOf"} else [shape]:
                shapes.setdefault(json.dumps(one, sort_keys=True), one)
            if field.get("description"):
                texts.setdefault(field["description"], []).append(action)
        # Si una explicación ya está dentro de otra (la regla de add y la de update), no se repite.
        texts = {t: w for t, w in texts.items() if not any(t != o and o.endswith(t) for o in texts)}
        options = list(shapes.values())
        merged = dict(options[0]) if len(options) == 1 else {"anyOf": options}
        if light:
            merged = _bare(merged)
        elif texts:
            merged["description"] = next(iter(texts)) if len(texts) == 1 else " · ".join(f"{'/'.join(a)}: {t}" for t, a in texts.items())
        properties[name] = merged
    if any(s.confirm for s in specs):
        properties["confirmed"] = _CONFIRM
    return "\n".join(lines), {"type": "object", "properties": properties, "required": ["do"], "additionalProperties": False}, specs


def _batch_schema() -> dict[str, Any]:
    step = {"type": "object", "properties": {"tool": {"type": "string", "description": "Nombre de la herramienta."},
                                             "args": {"type": "object", "description": "Sus argumentos, con `do` si lo lleva."}},
            "required": ["tool"], "additionalProperties": False}
    return {"type": "object", "properties": {"steps": {"type": "array", "items": step, "minItems": 1, "maxItems": MAX_STEPS}, "look": _LOOK, "as": _AS},
            "required": ["steps"], "additionalProperties": False}


def toolset() -> list[dict[str, Any]]:
    """Las herramientas de la IA, antes de darles la forma de cada proveedor."""
    specs = {s.name: s for s in agent_specs()}
    out, grouped = [], set()
    for tool, (title, actions) in GROUPS.items():
        present = {a: c for a, c in actions.items() if c in specs}
        if not present:
            continue
        text, schema, used = _merged(tool, present)
        grouped.update(present.values())
        out.append({"name": tool, "title": title, "text": text, "schema": schema, "specs": used})
    for spec in specs.values():
        if spec.name not in grouped:
            out.append({"name": spec.tool_name, "title": spec.title, "text": describe(spec), "schema": tool_schema(spec), "specs": [spec]})
    for t in out:
        if any(s.kind in ("edit", "session") for s in t["specs"]):
            t["schema"]["properties"]["look"] = _LOOK
    for t in out:
        t["schema"]["properties"]["as"] = _AS
    out.append({"name": BATCH, "title": "Varios pasos en una llamada", "text": BATCH_TEXT, "schema": _batch_schema(), "specs": []})
    return sorted(out, key=lambda t: t["name"])


def definitions(fmt: Format) -> list[dict[str, Any]]:
    out = []
    for t in toolset():
        name, text, schema = t["name"], t["text"], t["schema"]
        if fmt == "openai":
            out.append({"type": "function", "function": {"name": name, "description": text, "parameters": schema}})
        elif fmt == "openai-responses":
            out.append({"type": "function", "name": name, "description": text, "parameters": schema, "strict": False})
        elif fmt == "anthropic":
            out.append({"name": name, "description": text, "input_schema": schema})
        elif fmt == "gemini":
            out.append({"name": name, "description": text, "parameters": _gemini(schema)})
        else:
            specs = t["specs"]
            out.append({
                "name": name, "title": t["title"], "description": text, "inputSchema": schema,
                "annotations": {"readOnlyHint": bool(specs) and all(s.kind == "query" for s in specs),
                                "destructiveHint": any(s.confirm for s in specs), "openWorldHint": False},
            })
    return out


def _fail(code: str, message: str, hint: str, **details: Any) -> dict[str, Any]:
    return {"ok": False, "error": {"code": code, "message": message, "hint": hint, "details": details or None}, "images": []}


# Verbos que otros programas usan para lo mismo.
SAME = {"add": "create", "new": "create", "make": "create", "remove": "delete", "erase": "delete", "change": "update", "modify": "update", "camera": "look", "play": "press", "solve": "run", "simulate": "start"}


def _meant(tool: str, action: str = "") -> str:
    """Lo más parecido a lo que se pidió, ya escrito como se llama. Vacío si nada se parece."""
    def close(word: str, names: set[str]) -> float:
        return max(difflib.SequenceMatcher(None, word, n).ratio() for n in names)

    words = [w for w in re.split(r"[^a-z0-9]+", tool.lower()) if w]
    verbs = [w for w in re.split(r"[^a-z0-9]+", action.lower()) if w]
    scores: dict[str, float] = {}
    for spec in agent_specs() if words or verbs else ():
        at, do = ALIASES.get(spec.name, ("", ""))
        names = {*re.split(r"[._]", spec.name), *filter(None, f"{at}_{do}".split("_"))}
        place = sum(max(close(w, names), close(SAME.get(w, w), names)) > 0.8 for w in words) / max(len(words), 1)
        verb = sum(max(close(w, names), 0.95 * close(SAME.get(w, w), names)) for w in verbs) / max(len(verbs), 1)
        if place >= 0.5 and (not verbs or verb > 0.75):  # Sin acertar el verbo, sugerir otra opción cualquiera solo despista
            scores[called(spec.name)] = place + verb + 0.1 * (at == tool) - 0.01 * len(names)
    best = sorted(scores, key=lambda way: (-scores[way], way))[:3]
    best = [way for way in best if scores[way] > scores[best[0]] - 0.15]
    return f"¿Querías {' o '.join(best)}? " if best else ""


def _dispatch(rt: Runtime, name: str, arguments: dict[str, Any], wait: float) -> dict[str, Any]:
    """Traduce una herramienta a su comando, lo ejecuta y, si se pidió, añade la imagen."""
    args = dict(arguments)
    if len(args) == 1 and isinstance(args.get("args"), dict):  # Copiado de la forma de `batch`.
        args = arguments = dict(args["args"])
    args.pop("as", None)  # Dentro de `batch` vale el de fuera
    look = args.pop("look", False) is True
    if name in GROUPS:
        actions = GROUPS[name][1]
        action = args.pop("do", None)
        if action is not None and not isinstance(action, str):
            return _fail("params_invalid", f"`do` es una sola opción de {name}, escrita como texto.", "Para hacer varias cosas en una llamada usa batch.", do=list(actions))
        if action == "help":
            wanted = args.get("of")
            chosen = {a: c for a, c in actions.items() if wanted in (None, a)}
            if not chosen:
                return _fail("params_invalid", f"{name} no tiene la opción «{wanted}».", "Elige una de details.do.", do=list(actions))
            texts = {a: describe(registry.get(c)) for a, c in chosen.items()}
            if wanted:
                texts = {a: {"text": t, "params": tool_schema(registry.get(chosen[a]))["properties"]} for a, t in texts.items()}
            return {"ok": True, "result": {"help": texts}, "images": []}
        if action not in actions:
            said = f"{name} no tiene la opción «{action}»." if action else f"{name} necesita `do` con una de sus opciones."
            return _fail("params_invalid", said, f"{_meant(name, action or '')}Sus opciones: {', '.join(actions)}.", do=list(actions))
        name = actions[action]
    elif args.get("do") == "help":  # Las que van sueltas no llevan `do`, pero pedir ayuda así tiene que funcionar.
        spec = next((s for s in agent_specs() if name in (s.name, s.tool_name)), None)
        if spec:
            return {"ok": True, "result": {"help": {"text": describe(spec), "params": tool_schema(spec)["properties"]}}, "images": []}
    out = _call(rt, name, args, wait)
    if not out["ok"] and out["error"]["code"] == "command_not_found":
        out["error"]["hint"] = f"{_meant(name, str(args.get('do') or ''))}Usa uno de los nombres de details.tools."
    if not out["ok"] and out["error"]["code"] == "params_invalid":
        # La IA no ve el esquema por HTTP: aquí van los campos que hay, y dónde se explican.
        spec = next((s for s in agent_specs() if name in (s.name, s.tool_name)), None)
        schema = tool_schema(spec) if spec else {}
        fields = ", ".join(n + ("*" if n in schema.get("required", []) else "") for n in schema.get("properties", {})) or "ninguno"
        hint = (out["error"].get("hint") or "").replace("Revisa el esquema del comando en /api/commands.", f"Campos que admite: {fields}.")
        ask = f'do="help", of="{arguments["do"]}"' if arguments.get("do") else 'do="help"'
        out["error"] = {**out["error"], "hint": f"{hint} La forma exacta: {ask}.".strip()}
    if look and out["ok"] and not out.get("job"):
        seen = _call(rt, "agent.look", {}, wait)
        out["images"] = out["images"] + seen["images"]
    return out


def _value(value: Any, done: list[Any]) -> Any:
    """Sustituye "$1.id" por lo que devolvió ese paso."""
    if isinstance(value, dict):
        return {k: _value(v, done) for k, v in value.items()}
    if isinstance(value, list):
        return [_value(v, done) for v in value]
    found = _REF.fullmatch(value) if isinstance(value, str) else None
    if not found:
        return value
    node = done[int(found[1]) - 1] if 0 < int(found[1]) <= len(done) else None
    for key in found[2][1:].split("."):
        try:
            node = node[int(key)] if isinstance(node, list) else node[key]
        except (KeyError, IndexError, TypeError, ValueError):
            raise A3DError("params_invalid", f"{value} no existe en los resultados anteriores.", hint="Mira qué devuelve ese paso.") from None
    return node


def _batch(rt: Runtime, arguments: dict[str, Any], wait: float) -> dict[str, Any]:
    steps = arguments.get("steps")
    if isinstance(steps, str):  # Algunos modelos mandan la lista escrita como texto.
        try:
            steps = json.loads(steps)
        except json.JSONDecodeError as exc:
            return _fail("params_invalid", f"`steps` llegó como texto y no es JSON válido: falla en el carácter {exc.pos}, cerca de «{steps[max(0, exc.pos - 25) : exc.pos + 10]}».", "Manda la lista tal cual, sin comillas, o revisa las llaves y corchetes.")
    if not isinstance(steps, list) or not 0 < len(steps) <= MAX_STEPS or not all(isinstance(s, dict) and s.get("tool") for s in steps):
        return _fail("params_invalid", f"`steps` es una lista de 1 a {MAX_STEPS} objetos con `tool` y `args`.", "Revisa la forma de `steps`.")
    done: list[Any] = []
    images: list[dict[str, str]] = []

    def stop(n: int, error: dict[str, Any]) -> dict[str, Any]:
        return {"ok": False, "images": images, "error": {**error, "message": f"Paso {n}: {error['message']}",
                                                         "details": {"step": n, "results": done, "error": error.get("details")}}}

    for n, step in enumerate(steps, 1):
        name, args = step["tool"], step.get("args") or {}
        if not isinstance(name, str) or not isinstance(args, dict):
            return stop(n, {"code": "params_invalid", "message": "`tool` es un texto y `args` un objeto.", "hint": "Revisa la forma de `steps`.", "details": None})
        args = dict(args)
        command = GROUPS[name][1].get(str(args.get("do", "")), "") if name in GROUPS else name
        spec = next((s for s in agent_specs() if command in (s.name, s.tool_name)), None)
        if name == BATCH or (spec and spec.confirm):
            return stop(n, {"code": "params_invalid", "message": f"{name} no puede ir dentro de {BATCH}.", "hint": "Llámala sola.", "details": None})
        try:
            out = _dispatch(rt, name, _value(args, done), wait)
        except A3DError as exc:
            return stop(n, exc.to_dict())
        images += out["images"]
        if not out["ok"]:
            return stop(n, out["error"])
        if out.get("job"):
            return {"ok": True, "images": images, "job": out["job"], "result": {"results": done, "pending_steps": len(steps) - n},
                    "note": f"El paso {n} sigue en curso. Espera con {called('jobs.wait')} y manda los que faltan."}
        done.append(out["result"])
    if arguments.get("look") is True:
        images += _call(rt, "agent.look", {}, wait)["images"]
    out = _fitting({"results": done})
    return {"ok": True, "images": images, **out}


def call_tool(rt: Runtime, name: str, arguments: dict[str, Any], wait: float = 45) -> dict[str, Any]:
    """Ejecuta una herramienta como la IA. Devuelve {ok, result | error, job?, images}. `as` dice cuál, si trabajan varias."""
    from ..team import team_of
    from ..team.plan import slug

    who = arguments.get("as")
    if who is None and name == BATCH and isinstance(steps := arguments.get("steps"), list):  # Puesto dentro de los pasos: si es el mismo en todos, vale
        said = {args["as"] for x in steps if isinstance(x, dict) and isinstance(args := x.get("args"), dict) and isinstance(args.get("as"), str)}
        if len(said) > 1:
            return _fail("params_invalid", "Los pasos de `batch` traen `as` distintos.", "Pon un solo `as` fuera de `steps`.")
        who = next(iter(said), None)
    if who is not None and (not isinstance(who, str) or not slug(who)):
        return _fail("params_invalid", "`as` es el nombre corto con el que entraste.", "Entra con team.join o quítalo.")
    presence.called(rt)
    token = WHO.set(slug(who) if who else None)
    try:
        out = _run_tool(rt, name, arguments, wait)
        if who and (news := team_of(rt).aside(slug(who))):
            out["team"] = news
        return out
    finally:
        WHO.reset(token)


def _run_tool(rt: Runtime, name: str, arguments: dict[str, Any], wait: float) -> dict[str, Any]:
    out = _batch(rt, arguments, wait) if name == BATCH else _dispatch(rt, name, arguments, wait)
    # La interfaz marca en el registro lo que no salió bien.
    if not out["ok"]:
        out["error"] = {**out["error"], **{k: tool_names(out["error"][k]) for k in ("message", "hint") if out["error"].get(k)}}
        rt.hub.publish("agent.failed", {"tool": name, "message": out["error"]["message"]}, "agent")
    # La IA se entera de que la persona pidió algo sin tener que preguntar.
    waiting = _requests(rt)
    if waiting and not name.startswith("annotations"):
        out["pending_requests"] = waiting
    return out


def _requests(rt: Runtime) -> int:
    """Pedidos de la persona sin atender. A un ayudante solo le cuentan los de sus piezas; los demás los reparte la directora."""
    from ..team import team_of
    from ..team.plan import modules, owners

    doc = rt.project.document
    asked = [n for n in doc.annotations.values() if n.request and not n.resolved]
    me = team_of(rt).members.get(WHO.get() or "")
    if asked and me and not me.director:
        owner, plan = owners(doc), modules(doc)
        asked = [n for n in asked if (m := owner.get(n.anchor.part or "")) and plan[m]["who"] == me.name]
    return len(asked)


def _bench(rt: Runtime, who: str, name: str, args: dict[str, Any]) -> Callable[[float], dict[str, Any]] | None:
    """Una ayudante prueba en su banco, sin ocupar la física que ve la persona. En pausa, no: contesta el equipo como siempre."""
    from ..team import team_of

    team = team_of(rt)
    member = team.members.get(who)
    if member is None or team.stopped or member.paused or not team.benches.takes(name, args, member):
        return None
    member.called = time.time()
    return lambda wait: team.benches.call(member, name, args, wait)


def _picture(path: Path) -> dict[str, str]:
    """La imagen para el modelo. Los clientes de MCP cortan los mensajes de más de 1 MB: si el PNG pesa mucho, va en JPEG."""
    raw, mime = path.read_bytes(), "image/png"
    if len(raw) > MAX_PNG:
        from PIL import Image

        picture = Image.open(io.BytesIO(raw)).convert("RGB")
        for quality in (90, 80, 65, 45):
            out = io.BytesIO()
            picture.save(out, "JPEG", quality=quality, optimize=True)
            raw, mime = out.getvalue(), "image/jpeg"
            if len(raw) <= MAX_PNG:
                break
    return {"mime": mime, "data": base64.b64encode(raw).decode()}


def _call(rt: Runtime, name: str, arguments: dict[str, Any], wait: float) -> dict[str, Any]:
    args = dict(arguments)
    try:
        spec = registry.get(name)
        if not spec.agent:
            raise A3DError("not_for_agents", f"{spec.name} no está disponible para la IA.", status=403)
    except A3DError as exc:
        known = [t["name"] for t in toolset()]
        return {"ok": False, "error": {**exc.to_dict(), "hint": "Usa uno de los nombres de details.tools.",
                                       "details": {"tools": known}}, "images": []}
    confirmed = bool(args.pop("confirmed", False)) if spec.confirm else False
    if (who := WHO.get()) and (at := _bench(rt, who, spec.name, args)):
        try:
            return at(wait)
        except A3DError as exc:
            return {"ok": False, "error": exc.to_dict(), "images": []}
    response = rt.bus.execute(spec.name, args, actor="agent", confirmed=confirmed)
    if not response.ok:
        return {"ok": False, "error": response.error, "images": []}
    result = response.result
    if spec.name in ("jobs.wait", "jobs.get"):
        # Un trabajo contesta igual que la herramienta que lo lanzó: su resultado o su error, no un sobre dentro de otro.
        info = rt.jobs.get(args["job"])
        if not info.finished:
            return {"ok": True, "result": None, "images": [], "job": info.model_dump(exclude={"result"}), "note": f"Sigue en curso. Repite {called('jobs.wait')} con job={info.id}."}
        response.job = info
    if response.job:
        info = rt.jobs.wait(response.job.id, wait)
        if not info.finished:
            return {"ok": True, "result": None, "images": [], "job": info.model_dump(exclude={"result"}),
                    "note": f"Sigue en curso. Llama a {called('jobs.wait')} con job={info.id}."}
        if info.status != "done":
            error = info.error or {"code": "cancelled", "message": "Trabajo cancelado.", "hint": None}
            return {"ok": False, "error": error, "images": []}
        result = info.result
        if info.draft and isinstance(result, dict):
            result = {"draft": True, **result}
    images = []
    if isinstance(result, dict) and isinstance(result.get("image"), dict) and "id" in result["image"]:
        from .capture import image_path

        path = image_path(rt, result["image"]["id"])
        if path.is_file():
            images.append(_picture(path))
    return {"ok": True, "images": images, **_fitting(result)}


def _fitting(result: Any) -> dict[str, Any]:
    """El resultado tal cual o, si es enorme, resumido y diciendo qué falta. La acción se hizo igual."""
    if weight(result) <= START:
        return {"result": result}
    short, cut = shorten(result)
    return {"result": short, "shortened": cut,
            "note": "La acción se hizo. La respuesta era muy larga y va resumida: en `shortened` está lo que falta. Para verlo, pide menos cosas a la vez (`parts`, `include` o menos muestras)."}
