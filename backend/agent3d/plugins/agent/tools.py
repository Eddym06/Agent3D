"""Una sola fuente para MCP, OpenAI, Anthropic y Gemini: el registro de comandos."""

from __future__ import annotations

import base64
import io
import json
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from ...core.bus import CommandSpec, registry
from ...core.errors import A3DError

if TYPE_CHECKING:
    from ...core.runtime import Runtime

Format = Literal["openai", "openai-responses", "anthropic", "gemini", "mcp"]
MAX_CHARS = 60_000
MAX_PNG = 600_000  # En base64 ocupa un tercio más
_CONFIRM = {
    "type": "boolean",
    "description": "true solo si el usuario ya aprobó esta acción concreta. Nunca lo decidas por tu cuenta.",
}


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
    """Los textos citan comandos («parts.snap») y la IA llama a herramientas (parts_snap). Entre comillas se queda como está: ahí se pide el comando."""
    known = {s.name: s.tool_name for s in agent_specs()}
    return _COMMAND.sub(lambda m: known.get(m[0], m[0]), text)


def _translated(node: Any) -> Any:
    if isinstance(node, list):
        return [_translated(n) for n in node]
    if not isinstance(node, dict):
        return node
    return {k: tool_names(v) if k == "description" and isinstance(v, str) else _translated(v) for k, v in node.items()}


def describe(spec: CommandSpec) -> str:
    text = tool_names(spec.description)
    if spec.job:
        text += "\nCálculo en segundo plano: si no termina a tiempo devuelve un trabajo; sigue con jobs_wait."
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


def definitions(fmt: Format) -> list[dict[str, Any]]:
    out = []
    for spec in agent_specs():
        name, text, schema = spec.tool_name, describe(spec), tool_schema(spec)
        if fmt == "openai":
            out.append({"type": "function", "function": {"name": name, "description": text, "parameters": schema}})
        elif fmt == "openai-responses":
            out.append({"type": "function", "name": name, "description": text, "parameters": schema, "strict": False})
        elif fmt == "anthropic":
            out.append({"name": name, "description": text, "input_schema": schema})
        elif fmt == "gemini":
            out.append({"name": name, "description": text, "parameters": _gemini(schema)})
        else:
            out.append({
                "name": name, "title": spec.title, "description": text, "inputSchema": schema,
                "annotations": {"title": spec.title, "readOnlyHint": spec.kind == "query",
                                "destructiveHint": spec.confirm is not None, "openWorldHint": False},
            })
    return out


def call_tool(rt: Runtime, name: str, arguments: dict[str, Any], wait: float = 45) -> dict[str, Any]:
    """Ejecuta una herramienta como la IA. Devuelve {ok, result | error, job?, images}."""
    out = _call(rt, name, arguments, wait)
    # La interfaz marca en el registro lo que no salió bien.
    if not out["ok"]:
        out["error"] = {**out["error"], **{k: tool_names(out["error"][k]) for k in ("message", "hint") if out["error"].get(k)}}
        rt.hub.publish("agent.failed", {"tool": name, "message": out["error"]["message"]}, "agent")
    # La IA se entera de que la persona pidió algo sin tener que preguntar.
    waiting = sum(n.request and not n.resolved for n in rt.project.document.annotations.values())
    if waiting and not name.startswith("annotations"):
        out["pending_requests"] = waiting
    return out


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
        known = [s.tool_name for s in agent_specs()]
        return {"ok": False, "error": {**exc.to_dict(), "hint": "Usa uno de los nombres de details.tools.",
                                       "details": {"tools": known}}, "images": []}
    confirmed = bool(args.pop("confirmed", False)) if spec.confirm else False
    response = rt.bus.execute(spec.name, args, actor="agent", confirmed=confirmed)
    if not response.ok:
        return {"ok": False, "error": response.error, "images": []}
    result = response.result
    if spec.name in ("jobs.wait", "jobs.get"):
        # Un trabajo contesta igual que la herramienta que lo lanzó: su resultado o su error, no un sobre dentro de otro.
        info = rt.jobs.get(args["job"])
        if not info.finished:
            return {"ok": True, "result": None, "images": [], "job": info.model_dump(exclude={"result"}), "note": f"Sigue en curso. Repite jobs_wait con job={info.id}."}
        response.job = info
    if response.job:
        info = rt.jobs.wait(response.job.id, wait)
        if not info.finished:
            return {"ok": True, "result": None, "images": [], "job": info.model_dump(exclude={"result"}),
                    "note": f"Sigue en curso. Llama a jobs_wait con job={info.id}."}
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
    size = len(json.dumps(result, ensure_ascii=False))
    if size > MAX_CHARS:
        return {"ok": False, "images": images, "error": {
            "code": "result_too_large", "message": f"La respuesta ocupa {size} caracteres, demasiado para leerla entera.",
            "hint": "La acción sí se realizó. Pide menos: limita `parts`, `include` o el número de muestras.", "details": None}}
    return {"ok": True, "result": result, "images": images}
