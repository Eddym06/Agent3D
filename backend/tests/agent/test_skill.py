"""La skill del harness no puede citar herramientas, errores ni archivos que no existen."""

import re

from agent3d.core.runtime import REPO
from agent3d.plugins.agent.mcp_server import local_definitions
from agent3d.plugins.agent.tools import agent_specs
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
    names = {s.tool_name for s in agent_specs()}
    for path, text in DOCS.items():
        for word in re.findall(r"`([a-z]+_[a-z_]+)", text):
            if word.split("_")[0] in AREAS and path.name not in ("errores.md", "herramientas.md"):
                assert word in names, f"{path.name}: {word}"


def test_error_codes_exist():
    code = "\n".join(p.read_text("utf-8") for p in (REPO / "backend" / "agent3d").rglob("*.py"))
    rows = re.findall(r"^\| (`.+?) \|", DOCS[SKILL / "references" / "errores.md"], re.M)
    for name in re.findall(r"`(\w+)`", " ".join(rows)):
        assert f'"{name}"' in code, name
