"""Compilar un programa y contar sus errores de forma que se entiendan y se puedan señalar en el código."""

from __future__ import annotations

import base64
import gzip
import hashlib
import json
import re
import tempfile
from pathlib import Path
from typing import Any

from ...core.errors import A3DError
from ...core.jobs import JobContext
from ..electronics.schema import Program
from . import symbols
from .arduino import Toolchain, read_json

# Lo que suele querer decir cada error de gcc. El original va siempre al lado.
_HINTS: list[tuple[str, str]] = [
    (r"expected ['‘]([,;]+)['’](?: or ['‘];['’])? before", "Falta un punto y coma justo antes de aquí, a menudo al final de la línea anterior."),
    (r"expected ['‘]\}['’] at end of input", "Falta cerrar una llave }."),
    (r"expected ['‘]\)['’] before", "Falta cerrar un paréntesis )."),
    (r"expected (?:unqualified-id|declaration) before", "Hay algo fuera de su sitio: suele sobrar una llave } más arriba."),
    (r"['‘](.+?)['’] was not declared in this scope", "«{0}» no existe aquí: mira si está bien escrito, si falta declararlo o si falta su #include."),
    (r"['‘](.+?)['’] does not name a type", "«{0}» no se conoce como tipo: suele faltar su #include."),
    (r"(\S+\.h): No such file or directory", "Falta la biblioteca «{0}». Instálala en Arduino IDE o añade sus archivos al programa."),
    (r"['‘](?:class |struct )?(.+?)['’] has no member named ['‘](.+?)['’]", "«{0}» no tiene nada que se llame «{1}»."),
    (r"no matching function for call to ['‘](.+?)\(", "«{0}» no admite esos parámetros."),
    (r"too (few|many) arguments to function", "La función espera otra cantidad de parámetros."),
    (r"redefinition of ['‘](.+?)['’]", "«{0}» está definido dos veces."),
    (r"undefined reference to [`'‘](.+?)['’]", "Se usa «{0}» pero no está escrito en ningún sitio. Todo programa necesita setup() y loop()."),
    (r"was declared ['‘]extern['’] and later ['‘]static['’]", "Arduino confunde el «static» que va en la misma línea que la función: pásalo a la línea siguiente."),
    (r"missing terminating (\S+) character", "Falta cerrar unas comillas."),
    (r"invalid conversion from ['‘](.+?)['’] to ['‘](.+?)['’]", "Se da un «{0}» donde hace falta un «{1}»."),
    (r"text section exceeds available space|region [`'‘]text['’] overflowed", "El programa no cabe en la placa."),
]


def hint(message: str) -> str:
    for pattern, text in _HINTS:
        if m := re.search(pattern, message):
            return text.format(*m.groups())
    return ""


def source_of(p: Program) -> str:
    """Huella de lo que se compila: si cambia, el binario guardado ya no vale."""
    return hashlib.sha256(json.dumps([p.board, sorted(p.files.items())], ensure_ascii=False).encode()).hexdigest()[:20]


def key(cid: str) -> str:
    return f"electronics/{cid}.json"


def stored(results: dict[str, bytes], cid: str, p: Program | None) -> dict[str, Any] | None:
    """El último resultado de compilar, si sigue siendo el de este programa."""
    try:
        report = json.loads(results[key(cid)])
        return report if p and report["source"] == source_of(p) else None
    except (KeyError, ValueError, TypeError):
        return None


def program_of(report: dict[str, Any]) -> bytes:
    raw = base64.b64decode(report["hex"])
    return gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw


def public(report: dict[str, Any] | None) -> dict[str, Any] | None:
    return None if report is None else {k: v for k, v in report.items() if k != "hex"}


def _main(files: dict[str, str]) -> str:
    sketches = sorted((n for n in files if n.endswith(".ino")), key=lambda n: (n != "main.ino", n))
    if not sketches:
        raise A3DError("program_empty", "El programa no tiene ningún archivo .ino.", hint="Escribe main.ino con firmware.set_program.", status=422)
    return sketches[0]


def compile_(chain: Toolchain, p: Program, job: JobContext) -> dict[str, Any]:
    """Compila en una carpeta temporal. Un programa con errores no es un fallo del comando: es su resultado."""
    first = _main(p.files)
    folder = first.removesuffix(".ino")  # Arduino exige que la carpeta se llame como el archivo principal.
    with tempfile.TemporaryDirectory(prefix="agent3d-", ignore_cleanup_errors=True) as raw:
        work = Path(raw).resolve()
        sketch = work / folder
        sketch.mkdir()
        for name, text in p.files.items():
            (sketch / name).write_text(text, "utf-8", newline="\n")
        out = work / "salida"
        job.progress(None, "Compilando")
        esp, binary = p.board.startswith("esp32:"), p.board.startswith(("STMicroelectronics:", "rp2040:"))  # A 80 MHz el emulador va sobrado; a 240 puede ir a cámara lenta. El P4 que emula es el de la versión 3
        code, log = job.run_process([str(chain.exe), "compile", "--fqbn", p.board + (":ChipVariant=postv3" if p.board == "esp32:esp32:esp32p4" else ""), "--warnings", "default", "--output-dir", str(out),
                                     *(["--build-property", "build.f_cpu=80000000L"] if esp else []), *chain.extra(p.board), "--json", str(sketch)],
                                    cwd=work, env=chain.env, timeout=600)
        try:
            data = read_json(log)
        except ValueError as exc:
            raise A3DError("compiler_failed", "El compilador no pudo trabajar.", details=log[-1500:]) from exc
        built = data.get("builder_result") or {}
        found = [_issue(d, p.files) for d in built.get("diagnostics") or []]
        errors = [d for d in found if d["severity"] == "error"]
        report: dict[str, Any] = {"source": source_of(p), "ok": code == 0 and bool(data.get("success")), "errors": errors,
                                  "warnings": [d for d in found if d["severity"] == "warning"][:30], "size": _size(built), "hex": None}
        if report["ok"]:
            # La imagen de un ESP32 es su memoria entera, casi toda vacía: comprimida cabe en el proyecto
            raw = gzip.compress(symbols.attach((out / f"{first}.merged.bin").read_bytes(), (out / f"{first}.elf").read_bytes()), mtime=0) if esp else (out / f"{first}.{'bin' if binary else 'hex'}").read_bytes()
            report["hex"] = base64.b64encode(raw).decode()
        elif not errors:  # Errores del enlazador y otros sin línea.
            text = str(data.get("compiler_err") or data.get("error") or "No se pudo compilar.").replace(str(work), "").strip()
            line = next((x for x in text.splitlines() if re.search(r"undefined reference|multiple definition|error|overflow|No such", x)), text[:300])
            report["errors"] = [{"file": None, "line": None, "column": None, "severity": "error", "message": line.strip()[:400], "hint": hint(text)}]
        return report


def _issue(d: dict[str, Any], files: dict[str, str]) -> dict[str, Any]:
    name = re.split(r"[\\/]", d.get("file") or "")[-1]
    level = str(d.get("severity", "")).upper()
    out = {"file": None, "where": name, "line": None, "column": None, "severity": "error" if level in ("ERROR", "FATAL") else level.lower(),
           "message": str(d.get("message", "")).split("\n")[0]}
    if name in files:
        out |= {"file": name, "line": d.get("line"), "column": d.get("column"), **_semicolon(out["message"], files[name], d.get("line"), d.get("column"))}
    return {"hint": hint(out["message"]), **out}


def _semicolon(message: str, text: str, line: int | None, column: int | None) -> dict[str, Any]:
    """gcc señala lo que viene después del punto y coma que falta. Si eso abre su línea, el fallo está al final de la anterior con código."""
    rows = text.split("\n")
    if not re.search(_HINTS[0][0], message) or not line or not column or line > len(rows) or rows[line - 1][: column - 1].strip():
        return {}
    code = [re.sub(r"//.*", "", r).rstrip() for r in rows]
    before = next((i for i in range(line - 1, 0, -1) if code[i - 1].strip()), None)
    return {"line": before, "column": len(code[before - 1]) + 1, "hint": f"Falta un punto y coma al final de la línea {before}."} if before else {}


def _size(built: dict[str, Any]) -> dict[str, int]:
    sections = {s.get("name"): s for s in built.get("executable_sections_size") or []}
    out = {}
    for name, label in (("text", "flash"), ("data", "ram")):
        if s := sections.get(name):
            out |= {label: s.get("size", 0), f"{label}_max": s.get("max_size", 0)}
    return out
