"""La skill del harness no puede citar herramientas, errores ni archivos que no existen."""

import json
import re

from agent3d.core.runtime import REPO
from agent3d.plugins.agent.mcp_server import local_definitions
from agent3d.plugins.agent.tools import agent_specs, describe, tool_schema, toolset
from agent3d.skill_docs import AREAS, write

SKILL = REPO / "skill"
DOCS = {p: p.read_text("utf-8") for p in SKILL.rglob("*.md")}


def test_reference_is_current():
    assert write(check=True) == 0


def test_links_exist():
    for path, text in DOCS.items():
        for link in re.findall(r"\]\((?!http)([^)#]+)", text):
            assert (path.parent / link).is_file(), f"{path.name}: {link}"


def test_tools_exist():
    local_definitions()
    names = {t["name"] for t in toolset()}
    for path, text in DOCS.items():
        for word in re.findall(r"`([a-z]+_[a-z_]+)", text):
            if word.split("_")[0] in AREAS and path.name not in ("errores.md", "herramientas.md"):
                assert word in names, f"{path.name}: {word}"


def test_error_codes_exist():
    code = "\n".join(p.read_text("utf-8") for p in (REPO / "backend" / "agent3d").rglob("*.py"))
    rows = re.findall(r"^\| (`.+?) \|", DOCS[SKILL / "guides" / "errores.md"], re.M)
    for name in re.findall(r"`(\w+)`", " ".join(rows)):
        assert f'"{name}"' in code, name


def test_every_guide_is_reachable_and_complete():
    guides = {p for p in DOCS if p.parent.name == "guides"}
    linked = {(SKILL / link).resolve() for link in re.findall(r"\]\((guides/[^)]+)\)", DOCS[SKILL / "SKILL.md"])}
    assert guides == linked
    for path in guides - {SKILL / "guides" / "errores.md"}:
        assert all(part in DOCS[path] for part in ("**Cuándo:**", "## Errores comunes", "## Comprobar")), path.name


def test_descriptions_name_tools_not_commands():
    known = {s.name for s in agent_specs()}
    for spec in agent_specs():
        text = describe(spec).split("\nEjemplos: ")[0] + json.dumps(tool_schema(spec), ensure_ascii=False)
        for word in re.findall(r"(?<![\w.«\"/])[a-z]+\.[a-z_]+\b(?!\.\w)", text):
            assert word not in known, f"{spec.tool_name}: {word}"
