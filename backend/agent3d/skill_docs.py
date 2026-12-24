"""Genera skill/references/herramientas.md desde el registro de comandos: la skill nunca se desfasa del código."""

from __future__ import annotations

import json
import sys
from typing import Any

from .plugins.agent.tools import agent_specs, called, describe, tool_schema, toolset

AREAS = {
    "project": "Proyecto e historial", "import": "Importar", "parts": "Piezas", "groups": "Grupos", "view": "Vista del usuario",
    "agent": "Ver la escena", "annotations": "Notas", "joints": "Juntas", "motion": "Simular movimiento", "steps": "Pasos de armado",
    "hands": "Manos", "guide": "Guía de construcción", "making": "Fabricación", "cables": "Cableado físico", "electronics": "Electrónica", "firmware": "Programas de las placas",
    "scenes": "Escenas de uso", "measure": "Medir",
    "forge": "Diseñar con ForgeDown", "materials": "Materiales", "fea": "Resistencia", "verify": "Verificación geométrica", "checks": "Requisitos", "safety": "Revisión de riesgos",
    "fits": "Ajustes y probetas", "print": "Impresión 3D", "versions": "Versiones", "panels": "Paneles", "jobs": "Trabajos en segundo plano",
}
_KIND = {"query": "consulta", "edit": "modifica el proyecto; se deshace con project_history(do=\"undo\")", "session": "cambia la vista; no entra en el historial",
         "control": "acción sobre archivos o el historial"}


def write(check: bool = False) -> int:
    """Escribe la referencia, o con check=True solo dice si está al día."""
    from .core.runtime import REPO
    from .plugins.agent.mcp_server import local_definitions

    local_definitions()  # Registra los comandos de todos los plugins
    from .plugins.forge.helping import reference

    old = 0
    for path, text in ((REPO / "skill" / "references" / "herramientas.md", render()), (REPO / "docs" / "forgedown" / "referencia.md", reference())):
        if path.is_file() and path.read_text(encoding="utf-8") == text:
            continue
        if check:
            print(f"Desactualizado: {path.relative_to(REPO).as_posix()}. Ejecuta: agent3d skill", file=sys.stderr)
            old = 1
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    return old


def _example(command: str, args: dict[str, Any]) -> str:
    tool, _, chosen = called(command).partition("(")
    if chosen:
        args = {"do": chosen.split('"')[1], **args}
    return f"{tool}({json.dumps(args, ensure_ascii=False)})"


def _type(s: dict[str, Any]) -> str:
    if "enum" in s:
        return " / ".join(f"`{v}`" for v in s["enum"])
    if "anyOf" in s:
        return " o ".join(dict.fromkeys(_type(o) for o in s["anyOf"] if o.get("type") != "null"))
    if s.get("type") == "array":
        n = s.get("minItems") if s.get("minItems") == s.get("maxItems") else None
        inner = _type(s.get("items") or {})
        return f"{n} × {inner}" if n else f"lista de {inner}"
    if s.get("type") == "object" and s.get("properties"):
        return "objeto"
    return {"string": "texto", "number": "número", "integer": "entero", "boolean": "sí/no", "object": "objeto"}.get(s.get("type", ""), "valor")


def _fields(s: dict[str, Any], depth: int = 1) -> list[str]:
    """Lo que lleva por dentro un objeto o una lista de objetos: sin esto, la IA tendría que adivinarlo."""
    for o in [s, *s.get("anyOf", [])]:
        inner = o.get("items") if o.get("type") == "array" else o
        if isinstance(inner, dict) and inner.get("type") == "object" and inner.get("properties"):
            out = []
            for name, f in inner["properties"].items():
                star = "*" if name in inner.get("required", []) else ""
                out.append(f"{'  ' * depth}- `{name}`{star} ({_type(f)}{_range(f)}){': ' + f['description'] if f.get('description') else ''}")
                if depth < 2:
                    out += _fields(f, depth + 1)
            return out
    return []


def _range(s: dict[str, Any]) -> str:
    for o in [s, *s.get("anyOf", [])]:
        lo, hi = o.get("minimum", o.get("exclusiveMinimum")), o.get("maximum", o.get("exclusiveMaximum"))
        if lo is not None or hi is not None:
            return f"; de {lo} a {hi}" if None not in (lo, hi) else f"; mín. {lo}" if hi is None else f"; máx. {hi}"
    return ""


def render() -> str:
    specs = agent_specs()
    out = ["# Herramientas", "", f"Generado con `agent3d skill`; no lo edites a mano. {len(toolset())} herramientas para {len(specs)} acciones.", "",
           "Los parámetros marcados con * son obligatorios. Unidades: mm, grados, kg, N, N·m, MPa y s, salvo que se indique otra.", ""]
    seen = sorted({s.name.split(".")[0] for s in specs}, key=lambda a: (list(AREAS).index(a) if a in AREAS else 99, a))
    for area in seen:
        out += [f"## {AREAS.get(area, area)}", ""]
        for spec in (s for s in specs if s.name.startswith(area + ".")):
            schema = tool_schema(spec)
            text = describe(spec).split("\nEjemplos: ")[0].split("\nCálculo en segundo plano")[0].split("\nPide permiso")[0]
            tags = [_KIND[spec.kind]] + (["cálculo largo (trabajo)"] if spec.job else []) + (["**pide permiso antes**: " + spec.confirm] if spec.confirm else [])
            out += [f"### {called(spec.name)}", f"*{spec.title}* · {'; '.join(tags)}", "", " ".join(text.split()), ""]
            required = schema.get("required", [])
            for name, s in schema["properties"].items():
                if name == "confirmed":
                    continue
                default = f"; por defecto `{json.dumps(s['default'], ensure_ascii=False)}`" if s.get("default") not in (None, [], {}) else ""
                out.append(f"- `{name}`{'*' if name in required else ''} ({_type(s)}{_range(s)}{default}){': ' + s['description'] if s.get('description') else ''}")
                out += _fields(s)
            if schema["properties"]:
                out.append("")
            for e in spec.examples[:3]:
                out.append(f"`{_example(spec.name, e)}`  ")
            out.append("")
    return "\n".join(line.rstrip() if not line.endswith("  ") else line for line in out).rstrip() + "\n"
