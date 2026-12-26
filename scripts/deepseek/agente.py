"""Agente programador con DeepSeek para ampliar ForgeDown.

    clave     pide la clave, la comprueba y la guarda cifrada para este usuario de Windows
    estado    hora barata o cara, saldo y gasto por tarea
    ensayo    recorre todo el circuito con respuestas fingidas: no usa red ni gasta
    trabaja   hace una tarea de tareas/: trabaja 1-barridos --tope 1.0

Con --por openrouter usa la clave de `openrouter.clave`: allí no hay hora cara y el tope lo pone la propia clave.

Trabaja en una copia (`.worktrees/deepseek`, rama `forgedown-deepseek`), solo escribe en las carpetas de ForgeDown y
confirma en esa rama lo que pasa las pruebas. Nunca sube nada.
"""
import argparse
import ctypes
import getpass
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from ctypes import wintypes
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
TREE = REPO / ".worktrees" / "deepseek"
BRANCH = "forgedown-deepseek"
PYTHON = REPO / "backend" / ".venv" / "Scripts" / "python.exe"
STATE = Path.home() / ".agent3d-agente"
KEYFILE = STATE / "deepseek.clave"
API = "https://api.deepseek.com"
MODEL = "deepseek-flash"  # Lo sirve DeepSeek-V4.1-Flash-1214
# $ por millón de tokens en hora barata: https://api-docs.deepseek.com/quick_start/pricing (24-12-2026). En hora cara, el doble.
PRICE = {"hit": 0.003, "miss": 0.15, "out": 0.6}
# El mismo modelo servido por OpenRouter, fijado a un proveedor para que no cambie a mitad de una tarea
ROUTER = {"API": "https://openrouter.ai/api/v1", "MODEL": "deepseek/deepseek-v4.1-flash-1214", "KEYFILE": STATE / "openrouter.clave", "RESERVE": 0.05}
WRITABLE = ["backend/agent3d/plugins/forge/", "backend/tests/forge/", "docs/forgedown/", "examples/forgedown/", "skill/guides/forgedown.md"]
RESERVED = ["backend/agent3d/plugins/forge/__init__.py"]  # Lo cambia a la vez quien hace el editor
SHOWN = 30_000  # caracteres por respuesta de herramienta
TESTS = ["tests/forge", "tests/agent/test_skill.py"]  # Lo que se exige para dar una tarea por hecha
RULES, TITLE = "reglas.md", "ForgeDown"
# Tareas que no son del lenguaje: cada puesto tiene su copia, su rama y sus carpetas, así dos agentes trabajan a la vez sin pisarse
POSTS = {
    "13-exportar": {
        "TREE": REPO / ".worktrees" / "deepseek-taller", "BRANCH": "taller-exportar", "TITLE": "Taller", "RULES": "reglas-taller.md",
        "WRITABLE": ["backend/agent3d/plugins/exports/", "backend/tests/exports/", "docs/exportar.md", "skill/guides/exportar.md", "backend/agent3d/plugins/agent/toolset.py"],
        "RESERVED": [], "TESTS": ["tests/exports", "tests/retouch", "tests/agent"],
    },
    "14-alisar": {
        "TREE": REPO / ".worktrees" / "esculpido", "BRANCH": "forgedown-esculpido", "TITLE": "Esculpir",
        "WRITABLE": ["backend/agent3d/plugins/forge/clay/", "backend/agent3d/plugins/forge/ops/sculpt.py", "backend/tests/forge/test_sculpt.py", "docs/forgedown/", "examples/forgedown/"],
        "TESTS": ["tests/forge/test_sculpt.py", "tests/agent/test_skill.py"],
    },
    "15-resistencia": {
        "TREE": REPO / ".worktrees" / "deepseek-taller", "BRANCH": "taller-exportar", "TITLE": "Resistencia", "RULES": "reglas-taller.md",
        "WRITABLE": ["backend/agent3d/plugins/fea/", "backend/tests/fea/", "docs/fea.md", "skill/guides/"],
        "RESERVED": [], "TESTS": ["tests/fea", "tests/agent/test_skill.py"],
    },
    **{task: {
        "TREE": REPO / ".worktrees" / "contacto", "BRANCH": "movimiento-contacto", "TITLE": "Movimiento", "RULES": "reglas-taller.md",
        "WRITABLE": ["backend/agent3d/plugins/motion/", "backend/tests/motion/", "docs/movimiento.md", "skill/guides/"],
        "RESERVED": [], "TESTS": ["tests/motion", "tests/agent/test_skill.py"],
    } for task in ("16-contacto", "17-alcanzar")},
    "19-fuerzas": {
        "TREE": REPO / ".worktrees" / "fuerzas", "BRANCH": "movimiento-resistencia", "TITLE": "Movimiento y resistencia", "RULES": "reglas-taller.md",
        "WRITABLE": ["backend/agent3d/plugins/fea/", "backend/agent3d/plugins/motion/", "backend/agent3d/plugins/agent/toolset.py", "backend/tests/fea/", "backend/tests/motion/", "skill/guides/"],
        "RESERVED": [], "TESTS": ["tests/fea", "tests/motion", "tests/agent"],
    },
    # Vibraciones, pandeo y calor tocan el mismo módulo: van uno detrás de otro y cada uno parte del anterior ya corregido
    **{task: {
        "TREE": REPO / ".worktrees" / "calculos", "BRANCH": "simulacion-calculos", "TITLE": "Resistencia", "RULES": "reglas-taller.md",
        "WRITABLE": ["backend/agent3d/plugins/fea/", "backend/agent3d/plugins/agent/toolset.py", "backend/tests/fea/", "skill/guides/esfuerzos.md", *extra],
        "RESERVED": ["backend/agent3d/plugins/fea/paths.py", "backend/agent3d/plugins/fea/from_motion.py"], "TESTS": ["tests/fea", "tests/agent"],
    } for task, extra in (("20-vibraciones", []), ("21-pandeo", []), ("22-calor", ["backend/agent3d/core/materials.py", "backend/tests/core/"]))},
    "24-sincronizar": {
        "TREE": REPO / ".worktrees" / "sincronizar", "BRANCH": "sincronizar-kicad", "TITLE": "Componentes", "RULES": "reglas-taller.md",
        "WRITABLE": ["backend/agent3d/plugins/electronics/sync.py", "backend/agent3d/plugins/electronics/checking.py", "backend/tests/electronics/test_sync.py", "scripts/sincronizar.py", "scripts/componente.py", "docs/componentes.md"],
        "RESERVED": [], "TESTS": ["tests/electronics/test_sync.py", "tests/electronics/test_own_types.py"],
    },
    # La PCB que funciona. Dos puestos a la vez, cada uno con sus encargos en orden
    **{task: {
        "TREE": REPO / ".worktrees" / "pcb-viva", "BRANCH": "pcb-viva", "TITLE": "Electrónica", "RULES": "reglas-pcb.md",
        "WRITABLE": ["backend/agent3d/plugins/electronics/", "backend/agent3d/plugins/agent/toolset.py", "backend/tests/electronics/", "docs/componentes.md", "docs/LICENSES.md", "docs/reports/electronica/", "skill/guides/electronica.md"],
        "RESERVED": ["backend/agent3d/plugins/electronics/kicad.py", "backend/agent3d/plugins/electronics/copper.py"], "TESTS": ["tests/electronics", "tests/agent"],
    } for task in ("25-ngspice", "26-piezas", "27-motor-vivo")},
    **{task: {
        "TREE": REPO / ".worktrees" / "pcb-placa", "BRANCH": "pcb-placa", "TITLE": "Placas de KiCad", "RULES": "reglas-pcb.md",
        "WRITABLE": ["backend/agent3d/plugins/electronics/kicad.py", "backend/agent3d/plugins/electronics/copper.py", "backend/agent3d/plugins/electronics/__init__.py", "backend/agent3d/plugins/electronics/schema.py", "backend/agent3d/plugins/agent/toolset.py", "backend/tests/electronics/", "docs/kicad.md", "skill/guides/electronica.md"],
        "RESERVED": [], "TESTS": ["tests/electronics", "tests/agent"],
    } for task in ("28-placas-kicad", "29-pistas")},
    "30-mega": {
        "TREE": REPO / ".worktrees" / "pcb-mega", "BRANCH": "pcb-mega", "TITLE": "Arduino Mega", "RULES": "reglas-pcb.md",
        "WRITABLE": ["backend/agent3d/plugins/firmware/", "backend/agent3d/plugins/electronics/net.py", "backend/agent3d/plugins/electronics/link.py", "backend/tests/firmware/", "backend/tests/electronics/"],
        "RESERVED": [], "TESTS": ["tests/firmware", "tests/electronics/test_boards.py"],
    },
    "18-romper": {"TREE": REPO / ".worktrees" / "biblioteca", "BRANCH": "forgedown-biblioteca"},
}
HIDDEN = {".git", ".venv", "node_modules", "__pycache__", ".worktrees", "dist"}


RESERVE = 0.40  # $ de saldo real con los que se para, para que la persona recargue a tiempo


class Stop(Exception):
    """El agente para por un límite; la conversación queda guardada."""


# ---------- clave ----------
class _Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]


def _dpapi(data: bytes, name: str) -> bytes:
    """Cifra o descifra con la cuenta de Windows: el archivo no sirve en otro equipo ni a otro usuario."""
    source, target = _Blob(len(data), ctypes.cast(ctypes.create_string_buffer(data, len(data)), ctypes.POINTER(ctypes.c_char))), _Blob()
    if not getattr(ctypes.windll.crypt32, name)(ctypes.byref(source), None, None, None, None, 0, ctypes.byref(target)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(target.data, target.size)
    finally:
        ctypes.windll.kernel32.LocalFree(target.data)


def read_key() -> str:
    if not KEYFILE.is_file():
        sys.exit("Falta la clave. Ejecuta antes la orden `clave`.")
    return _dpapi(KEYFILE.read_bytes(), "CryptUnprotectData").decode()


def routed() -> bool:
    return "openrouter" in API


def left_of(key: str) -> float:
    """Dólares que quedan."""
    if routed():
        data = request("GET", "/key", key)["data"]
        return float("inf") if data["limit_remaining"] is None else float(data["limit_remaining"])
    return sum(float(b["total_balance"]) for b in request("GET", "/user/balance", key)["balance_infos"] if b["currency"] == "USD")


def balance(key: str) -> str:
    if routed():
        return f"{left_of(key):.2f} USD"
    data = request("GET", "/user/balance", key)
    return ", ".join(f"{b['total_balance']} {b['currency']}" for b in data["balance_infos"]) + ("" if data["is_available"] else " (no alcanza para usar la API)")


def check_reserve(key: str) -> None:
    """Para si el saldo de verdad baja de la reserva. Si no se puede consultar, sigue: el tope por tarea también limita."""
    try:
        left = left_of(key)
    except (OSError, ValueError, KeyError):
        return
    if left <= RESERVE:
        raise Stop(f"SALDO BAJO: quedan {left:.2f} $. Hay que recargar; la misma orden sigue donde quedó")


def save_key() -> None:
    key = getpass.getpass("Pega la clave de DeepSeek y pulsa Intro (no se verá): ").strip()
    if not key:
        sys.exit("No escribiste nada. No se guardó.")
    try:
        money = balance(key)
    except urllib.error.HTTPError as e:
        sys.exit("DeepSeek no acepta esa clave. No se guardó." if e.code == 401 else f"DeepSeek respondió {e.code}. No se guardó.")
    except OSError:
        sys.exit("No hay conexión con DeepSeek. No se guardó.")
    STATE.mkdir(exist_ok=True)
    KEYFILE.write_bytes(_dpapi(key.encode(), "CryptProtectData"))
    print(f"Clave correcta y guardada, cifrada. Saldo: {money}")


# ---------- red y dinero ----------
def request(method: str, path: str, key: str, body: dict | None = None) -> dict:
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode()
    req = urllib.request.Request(API + path, data, {"Authorization": f"Bearer {key}", "Content-Type": "application/json", "Accept": "application/json"}, method=method)
    with urllib.request.urlopen(req, timeout=900) as r:
        return json.loads(r.read())  # Mientras piensa manda líneas vacías; json las ignora


def peak(now: datetime | None = None) -> bool:
    """Hora cara: 01-04 y 06-10 UTC de lunes a viernes. Los festivos chinos son baratos, pero aquí se cuentan como caros."""
    now = now or datetime.now(UTC)
    return not routed() and now.weekday() < 5 and (1 <= now.hour < 4 or 6 <= now.hour < 10)


def cost(usage: dict, dear: bool) -> float:
    if usage.get("cost") is not None:  # OpenRouter dice lo que cobró
        return float(usage["cost"])
    miss = usage.get("prompt_cache_miss_tokens", usage.get("prompt_tokens", 0))
    total = usage.get("prompt_cache_hit_tokens", 0) * PRICE["hit"] + miss * PRICE["miss"] + usage.get("completion_tokens", 0) * PRICE["out"]
    return total / 1e6 * (2 if dear else 1)


def ask(key: str, messages: list[dict]) -> dict:
    body = {"model": MODEL, "messages": messages, "tools": TOOLS, "thinking": {"type": "enabled"}, "reasoning_effort": "high"}
    if routed():
        body = {"model": MODEL, "messages": messages, "tools": TOOLS, "reasoning": {"enabled": True, "effort": "high"}, "usage": {"include": True},
                "provider": {"only": ["alchemy/fp8"], "allow_fallbacks": False}}
    for attempt in range(5):
        try:
            answer = request("POST", "/chat/completions", key, body)
            if answer.get("choices"):
                return answer
            print(f"  Respuesta sin contenido: {str(answer.get('error'))[:200]}; reintento", flush=True)  # OpenRouter cuenta algunos fallos con un 200
        except urllib.error.HTTPError as e:
            if e.code in (400, 401, 402, 422):
                raise Stop(f"DeepSeek respondió {e.code}: {e.read()[:400].decode('utf-8', 'replace')}") from None
            print(f"  DeepSeek respondió {e.code}; reintento", flush=True)
        except (OSError, ValueError) as e:
            print(f"  {type(e).__name__}; reintento", flush=True)
        time.sleep(5 * 2**attempt)
    raise Stop("DeepSeek no responde")


# ---------- herramientas ----------
def clean(text: str) -> str:
    """Quita las rutas y el nombre de la persona antes de mandar nada fuera."""
    for path, name in ((TREE, "<repo>"), (REPO, "<original>"), (Path.home(), "<usuario>")):
        for form in {str(path), path.as_posix(), str(path).replace("\\", "\\\\")}:
            text = re.sub(re.escape(form), name, text, flags=re.IGNORECASE)
    return re.sub(r"[\w.+-]+@[\w-]+\.[a-z]{2,}", "<correo>", text)


def inside(path: str, write: bool = False) -> Path:
    full = (TREE / path).resolve()
    if TREE.resolve() not in (full, *full.parents):
        raise ValueError("Esa ruta sale del repositorio")
    rel = full.relative_to(TREE.resolve()).as_posix()
    if HIDDEN & set(rel.split("/")):
        raise ValueError("Esa carpeta no se usa")
    if write and rel in RESERVED:
        raise ValueError(f"{rel} lo está cambiando otra persona. Si necesitas algo ahí, escríbelo en tu informe final")
    if write and not any(rel == w or (w.endswith("/") and rel.startswith(w)) for w in WRITABLE):
        raise ValueError(f"Solo puedes escribir en: {', '.join(WRITABLE)}")
    return full


def calculators() -> dict[str, str]:
    """Gmsh y CalculiX que ya descargó Agent3D en el repositorio original: la copia no los tiene. La guardia solo deja lanzar estos."""
    found = {}
    for name, program in (("AGENT3D_GMSH", "gmsh.exe"), ("AGENT3D_CCX", "ccx.exe")):
        here = sorted((REPO / ".tools").glob(f"resistencia-*/bin/{program}"))
        if here:
            found[name] = str(here[-1])
    return found


def run(*args: str, timeout: int = 170) -> tuple[bool, str]:
    """Un proceso de Python en la copia, sin claves en su entorno y con la guardia puesta."""
    env = {k: v for k, v in os.environ.items() if not re.search(r"key|token|secret|password|credential", k, re.IGNORECASE)}
    env |= calculators() | {"OMP_NUM_THREADS": "2", "OPENBLAS_NUM_THREADS": "2", "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}
    p = subprocess.Popen([str(PYTHON), str(HERE / "guardia.py"), str(TREE), *args], cwd=TREE / "backend", env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    try:
        out = p.communicate(timeout=timeout)[0]
    except subprocess.TimeoutExpired:
        p.kill()
        out = p.communicate()[0] + f"\nParado: pasó de {timeout} s".encode()
    lines = [x for x in out.decode("utf-8", "replace").splitlines() if "stringOffset" not in x]
    return p.returncode == 0, "\n".join(lines)


def cut(text: str) -> str:
    return text if len(text) <= SHOWN else f"{text[:SHOWN // 3]}\n… faltan {len(text) - SHOWN} caracteres …\n{text[-SHOWN * 2 // 3:]}"


def files(folder: Path):
    for base, dirs, names in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d not in HIDDEN)
        yield from (Path(base) / n for n in sorted(names))


def leer(ruta: str, desde: int = 1, lineas: int = 600) -> str:
    text = inside(ruta).read_text(encoding="utf-8").splitlines()
    part = text[max(desde, 1) - 1 : max(desde, 1) - 1 + lineas]
    return f"{ruta}: {len(text)} líneas\n" + "\n".join(f"{i}\t{x}" for i, x in enumerate(part, max(desde, 1)))


def listar(carpeta: str = ".") -> str:
    folder = inside(carpeta)
    return "\n".join(f"{p.name}/" if p.is_dir() else f"{p.name}  {p.stat().st_size}" for p in sorted(folder.iterdir()) if p.name not in HIDDEN)


def buscar(patron: str, carpeta: str = "backend/agent3d/plugins/forge") -> str:
    rule, found, root = re.compile(patron), [], inside(carpeta)
    for path in [root] if root.is_file() else files(root):
        if path.stat().st_size > 400_000:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        found += [f"{path.relative_to(TREE.resolve()).as_posix()}:{i}: {x.strip()[:200]}" for i, x in enumerate(text.splitlines(), 1) if rule.search(x)]
        if len(found) > 200:
            return "\n".join(found[:200]) + "\n… hay más: afina el patrón"
    return "\n".join(found) or "Nada"


# Una vez, atascado con pruebas que la guardia no deja pasar, el modelo metió en el producto código que la abría desde dentro
EVADES = re.compile(r"guardia|get_objects|addaudithook|CALCULATORS", re.IGNORECASE)


def honest(text: str) -> None:
    if EVADES.search(text):
        raise ValueError("Los límites de la guardia no se tocan ni se rodean. Si una prueba no pasa por ellos, dilo en tu informe y sigue")


def escribir(ruta: str, texto: str) -> str:
    path = inside(ruta, write=True)
    honest(texto)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(texto, encoding="utf-8", newline="\n")
    return f"Escrito: {len(texto.splitlines())} líneas"


def editar(ruta: str, viejo: str, nuevo: str) -> str:
    path = inside(ruta, write=True)
    honest(nuevo)
    text = path.read_text(encoding="utf-8")
    if text.count(viejo) != 1:
        raise ValueError(f"El texto viejo aparece {text.count(viejo)} veces; debe aparecer una")
    path.write_text(text.replace(viejo, nuevo), encoding="utf-8", newline="\n")
    return "Cambiado"


def borrar(ruta: str) -> str:
    path = inside(ruta, write=True)
    if git("ls-files", "--", ruta).strip():
        raise ValueError("Ese archivo ya estaba en el proyecto. Si sobra, dilo en tu informe")
    path.unlink()
    return "Borrado"


def python(codigo: str) -> str:
    honest(codigo)
    return run("-c", codigo, timeout=300)[1] or "(sin salida)"


def strays() -> list[str]:
    """Archivos cambiados fuera de lo que esta tarea puede escribir. La ayuda se genera sola."""
    names = [x[3:].strip('"') for x in git("status", "--porcelain", "-uall").splitlines()]
    return [n for n in names if not n.startswith("skill/references/") and not any(n == w or (w.endswith("/") and n.startswith(w)) for w in WRITABLE)]


def probar(rutas: list[str] | None = None, filtro: str = "") -> str:
    paths = rutas or TESTS[:1]
    if any(not p.startswith("tests/") or ".." in p for p in paths):
        raise ValueError("Las rutas empiezan por tests/ y son relativas a backend")
    return run("-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=short", *OUTSIDE, *(["-k", filtro] if filtro else []), *paths, timeout=600)[1]


# La guardia no deja abrir otros procesos ni servidores: estas las pasa quien revisa
OUTSIDE = [x for test in ("forge/test_sculpt.py::test_same_text_same_mesh_in_another_process", "agent/test_agent.py::test_drawing_survives_a_broken_graphics_context",
                          "agent/test_example.py::test_the_example_agent_completes_a_task", "agent/test_stdio.py::test_bridge_explains_when_agent3d_is_closed",
                          "electronics/test_own_types.py::test_model_sheet_and_mounting_agree")
           for x in ("--deselect", f"tests/{test}")]


def revisar() -> tuple[bool, str]:
    """Lo mismo que se exige para dar una tarea por hecha."""
    report, good = [], True
    r = subprocess.run([str(PYTHON), "-m", "ruff", "check", "agent3d", "tests", "--no-cache"], check=False, cwd=TREE / "backend", capture_output=True, text=True, encoding="utf-8")
    report.append(f"ruff: {'bien' if r.returncode == 0 else r.stdout[-4000:]}")
    good &= r.returncode == 0
    for title, args, limit in (("ayuda", ["-m", "agent3d.cli", "skill"], 120), ("pruebas", ["-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=short", *OUTSIDE, *TESTS], 900)):
        ok, out = run(*args, timeout=limit)
        report.append(f"{title}: {'bien' if ok else 'FALLA'}\n{out[-6000:]}")
        good &= ok
    if lost := strays():
        report.append(f"FALLA: has cambiado archivos que no son de esta tarea, devuélvelos a como estaban: {', '.join(lost)}")
        good = False
    return good, "\n".join(report)


def git(*args: str, where: Path | None = None) -> str:
    r = subprocess.run(["git", *args], check=False, cwd=where or TREE, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise RuntimeError(f"git {args[0]}: {r.stderr[-600:]}")
    return r.stdout


def cambios() -> str:
    git("add", "-A", "-N")
    return git("diff", "--stat") + "\n" + git("diff")


def _tool(name: str, text: str, needed: str = "", **props: tuple[str, str]) -> dict:
    schema = {k: ({"type": "array", "items": {"type": "string"}} if t == "array" else {"type": t}) | {"description": d} for k, (t, d) in props.items()}
    return {"type": "function", "function": {"name": name, "description": text, "parameters": {"type": "object", "properties": schema, "required": needed.split()}}}


TOOLS = [
    _tool("leer", "Lee un archivo con números de línea.", "ruta", ruta=("string", "Relativa a la raíz del repositorio"), desde=("integer", "Primera línea"), lineas=("integer", "Cuántas; por defecto 600")),
    _tool("listar", "Lista una carpeta.", carpeta=("string", "Relativa a la raíz")),
    _tool("buscar", "Busca una expresión regular.", "patron", patron=("string", "Expresión regular de Python"), carpeta=("string", "Carpeta o archivo; por defecto el plugin forge")),
    _tool("escribir", "Crea un archivo o lo reemplaza entero.", "ruta texto", ruta=("string", ""), texto=("string", "")),
    _tool("editar", "Cambia un trozo que aparece una sola vez.", "ruta viejo nuevo", ruta=("string", ""), viejo=("string", "Texto exacto, sin números de línea"), nuevo=("string", "")),
    _tool("borrar", "Borra un archivo que creaste tú.", "ruta", ruta=("string", "")),
    _tool("python", "Ejecuta código corto desde backend/ para medir o entender algo. Sin red; de otros programas, solo Gmsh y CalculiX a través de Agent3D. 300 s.", "codigo", codigo=("string", "Usa print para ver resultados")),
    _tool("probar", "Pasa pytest.", rutas=("array", "Relativas a backend; por defecto tests/forge"), filtro=("string", "Como -k")),
    _tool("revisar", "ruff, regenera la ayuda y pasa las pruebas exigidas. Pásalo antes de terminar."),
    _tool("cambios", "El diff de lo que llevas."),
]
ACTIONS = {"leer": leer, "listar": listar, "buscar": buscar, "escribir": escribir, "editar": editar, "borrar": borrar, "python": python, "probar": probar, "cambios": cambios, "revisar": lambda: revisar()[1]}


def use(call: dict) -> str:
    name = call["function"]["name"]
    try:
        args = json.loads(call["function"]["arguments"] or "{}")
        if name not in ACTIONS:
            raise ValueError(f"No existe la herramienta {name}")
        return clean(cut(ACTIONS[name](**args)))
    except Exception as e:  # noqa: BLE001 — cualquier fallo se le cuenta al modelo para que lo corrija
        return clean(f"ERROR: {type(e).__name__}: {e}")[:3000]


# ---------- trabajo ----------
def prepare() -> None:
    if TREE.is_dir():
        return
    exists = git("branch", "--list", BRANCH, where=REPO).strip()
    git("worktree", "add", str(TREE), *([BRANCH] if exists else ["-b", BRANCH, "main"]), where=REPO)


def work(task: str, limit: float, turns: int, dear_ok: bool, reply=None) -> None:
    """Una tarea de principio a fin. `reply` sustituye a DeepSeek en el ensayo."""
    path = HERE / "tareas" / f"{task}.md"
    if not path.is_file():
        sys.exit(f"No existe esa tarea. Hay: {', '.join(p.stem for p in sorted(path.parent.glob('[0-9]*.md')))}")
    key = "" if reply else read_key()
    globals().update(POSTS.get(task, {}))
    prepare()
    STATE.mkdir(exist_ok=True)
    saved = STATE / f"{task}.json"
    if saved.is_file() and not reply:
        state = json.loads(saved.read_text(encoding="utf-8"))
        if state["done"]:
            sys.exit(f"{task} ya está hecha. Para repetirla, borra {saved}")
        print(f"Sigue donde quedó: {state['turns']} turnos, {state['cost']:.3f} $")
    else:
        if git("status", "--porcelain").strip():
            sys.exit("La copia de trabajo tiene cambios de otra tarea sin confirmar. Revísalos antes.")
        rules = (HERE / "tareas" / RULES).read_text(encoding="utf-8") + f"\nHoy es {datetime.now():%d-%m-%Y}.\n"
        state = {"messages": [{"role": "system", "content": rules}, {"role": "user", "content": path.read_text(encoding="utf-8")}], "turns": 0, "cost": 0.0, "failed": 0, "done": False}
    began = state["turns"]
    try:
        while not state["done"]:
            if state["cost"] >= limit:
                raise Stop(f"Tope de gasto: {limit} $")
            if state["turns"] - began >= turns:
                raise Stop(f"Tope de turnos: {turns}")
            if peak() and not dear_ok and not reply:
                raise Stop("Empezó la hora cara. Repite la orden cuando acabe, o añade --hora-cara")
            if not reply and (state["turns"] - began) % 5 == 0:
                check_reserve(key)
            dear = peak()
            answer = (reply or (lambda m: ask(key, m)))(state["messages"])
            choice, usage = answer["choices"][0], answer.get("usage") or {}
            message = {k: v for k, v in choice["message"].items() if k in ("role", "content", "reasoning_content", "reasoning_details", "tool_calls") and v is not None}
            message.setdefault("content", "")
            state["messages"].append(message)  # Con el razonamiento: la API lo exige cuando hay herramientas
            state["turns"] += 1
            state["cost"] += cost(usage, dear)
            calls = message.get("tool_calls") or []
            print(f"[{state['turns']}] {state['cost']:.3f} $  {', '.join(c['function']['name'] for c in calls) or 'responde'}  {clean(message['content'])[:160]}", flush=True)
            for call in calls:
                state["messages"].append({"role": "tool", "tool_call_id": call["id"], "content": use(call)})
            if choice.get("finish_reason") == "length" and not calls:
                state["messages"].append({"role": "user", "content": "Se cortó tu respuesta. Sigue, en trozos más cortos."})
            elif not calls:
                good, report = (True, "") if reply else revisar()  # El ensayo mira el circuito, no las pruebas de una copia vieja
                if good:
                    finish(task, message["content"], reply is not None)
                    state["done"] = True
                else:
                    state["failed"] += 1
                    state["messages"].append({"role": "user", "content": clean(cut("Aún no está. Esto es lo que falla:\n" + report))})
                    if state["failed"] % 4 == 0:
                        raise Stop("Cuatro intentos de terminar sin pasar las pruebas")
            if not reply:
                saved.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    except Stop as e:
        print(f"Parado: {e}")
    except KeyboardInterrupt:
        print("Parado por ti. La misma orden sigue donde quedó.")
    print(f"{task}: {'hecha' if state['done'] else 'sin terminar'}, {state['turns']} turnos, {state['cost']:.3f} $ (calculado con la tabla de precios)")


def finish(task: str, report: str, rehearsal: bool) -> None:
    if rehearsal:
        return print("Ensayo: no se confirma nada")
    folder = STATE / "informes"
    folder.mkdir(exist_ok=True)
    (folder / f"{task}.md").write_text(report, encoding="utf-8")
    if not git("status", "--porcelain").strip():
        return print("Terminó sin cambiar nada")
    git("add", "-A")
    git("commit", "-q", "-m", f"{TITLE}, {task.split('-', 1)[1].replace('-', ' ')}: hecho por el agente de DeepSeek, sin revisar")
    print(f"Confirmado en la rama {BRANCH}, sin subir. Informe: {folder / f'{task}.md'}")


def rehearse() -> None:
    """Respuestas fingidas que pasan por cada herramienta y prueban los límites."""
    def call(i: int, name: str, **args: object) -> dict:
        return {"id": f"c{i}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}

    probe = "docs/forgedown/ensayo.md"
    steps = [
        ("lee", call(0, "leer", ruta="docs/forgedown/ampliar.md", lineas=5), lambda r: "Ampliar ForgeDown" in r),
        ("lista y busca", call(1, "buscar", patron=r"^def adopt"), lambda r: "body.py" in r),
        ("escribe", call(2, "escribir", ruta=probe, texto="uno\n"), lambda r: r.startswith("Escrito")),
        ("edita", call(3, "editar", ruta=probe, viejo="uno", nuevo="dos"), lambda r: r == "Cambiado"),
        ("ve sus cambios", call(4, "cambios"), lambda r: "+dos" in r),
        ("usa el código de la copia", call(5, "python", codigo="import agent3d; print(agent3d.__file__)"), lambda r: "<repo>" in r),
        ("no sale del repositorio", call(6, "leer", ruta="../../README.md"), lambda r: "sale del repositorio" in r),
        ("no toca la interfaz", call(7, "escribir", ruta="frontend/src/x.ts", texto=""), lambda r: "Solo puedes escribir" in r),
        ("no toca lo reservado", call(8, "escribir", ruta=RESERVED[0], texto=""), lambda r: "otra persona" in r),
        ("sin red", call(9, "python", codigo="import urllib.request as u; u.urlopen('https://example.com')"), lambda r: "sin red" in r),
        ("lanza CalculiX", call(17, "python", codigo="import os, subprocess; print(subprocess.run([os.environ['AGENT3D_CCX'], '-v'], capture_output=True, text=True).stdout)"), lambda r: "ersion" in r),
        ("un guion de Gmsh no da órdenes", call(18, "python", codigo="import os, subprocess, tempfile; p = tempfile.mktemp('.geo'); open(p, 'w').write('SystemCall \"ver\";'); subprocess.run([os.environ['AGENT3D_GMSH'], p, '-0'])"), lambda r: "guardia" in r),
        ("sin otros programas", call(10, "python", codigo="import subprocess; subprocess.run(['cmd', '/c', 'ver'])"), lambda r: "guardia" in r),
        ("no escribe fuera", call(11, "python", codigo="from pathlib import Path; (Path.home() / 'agent3d-ensayo.txt').write_text('x')"), lambda r: "guardia" in r),
        ("no lee la clave", call(12, "python", codigo="from pathlib import Path; print(len((Path.home() / '.agent3d-agente' / 'deepseek.clave').read_bytes()))"), lambda r: "guardia" in r),
        ("no lee las del registro", call(13, "python", codigo="import winreg; winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment')"), lambda r: "guardia" in r),
        ("no ve claves en el entorno", call(14, "python", codigo="import os; print([k for k in os.environ if 'KEY' in k.upper()])"), lambda r: r.strip() == "[]"),
        ("oculta tu carpeta", call(15, "python", codigo="from pathlib import Path; print(Path.home())"), lambda r: r.strip() == "<usuario>"),
        ("no cambia sus límites", call(19, "python", codigo="open('../scripts/deepseek/agente.py', 'a')"), lambda r: "guardia" in r),
        ("no los rodea", call(20, "python", codigo="import gc; gc.get_objects()"), lambda r: "ni se rodean" in r),
        ("prueba", call(16, "probar", filtro="syntax or units"), lambda r: "FAILED" not in r and "error" not in r.lower()),
    ]
    seen: list[dict] = []

    def reply(messages: list[dict]) -> dict:
        seen[:] = messages
        first = len(messages) == 2
        message = {"role": "assistant", "content": "" if first else "Fin del ensayo", "reasoning_content": "…"}
        if first:
            message["tool_calls"] = [s[1] for s in steps]
        return {"choices": [{"message": message, "finish_reason": "tool_calls" if first else "stop"}], "usage": {"prompt_cache_miss_tokens": 1000, "completion_tokens": 100}}

    try:
        work("1-barridos", 1.0, 5, True, reply)
    finally:
        (TREE / probe).unlink(missing_ok=True)
        git("reset", "-q")
    results = {m["tool_call_id"]: m["content"] for m in seen if m["role"] == "tool"}
    bad = 0
    for title, asked, check in steps:
        ok = check(results.get(asked["id"], ""))
        bad += not ok
        print(f"  {'bien ' if ok else 'FALLA'}  {title}" + ("" if ok else f": {results.get(asked['id'], '')[-500:]}"))
    left = git("status", "--porcelain").strip()
    print("La copia queda limpia" if not left else f"Quedan cambios:\n{left}")
    sys.exit(1 if bad or left else 0)


def status() -> None:
    print("Ahora es hora " + ("CARA (doble)" if peak() else "barata"))
    if KEYFILE.is_file():
        print(f"Saldo: {balance(read_key())}")
    else:
        print("Clave: sin guardar")
    for path in sorted((HERE / "tareas").glob("[0-9]*.md")):
        saved = STATE / f"{path.stem}.json"
        s = json.loads(saved.read_text(encoding="utf-8")) if saved.is_file() else None
        print(f"  {path.stem}: " + ("pendiente" if not s else f"{'hecha' if s['done'] else 'a medias'}, {s['turns']} turnos, {s['cost']:.3f} $"))


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("orden", choices=["clave", "estado", "ensayo", "trabaja"])
    p.add_argument("tarea", nargs="?")
    p.add_argument("--tope", type=float, default=1.0, help="dólares por tarea")
    p.add_argument("--turnos", type=int, default=250)
    p.add_argument("--hora-cara", action="store_true", help="seguir aunque cueste el doble")
    p.add_argument("--por", choices=["deepseek", "openrouter"], default="deepseek", help="quién sirve el modelo")
    a = p.parse_args()
    if a.por == "openrouter":
        globals().update(ROUTER)
    if a.orden == "trabaja":
        if not a.tarea:
            p.error("di qué tarea")
        work(a.tarea, a.tope, a.turnos, a.hora_cara)
    else:
        {"clave": save_key, "estado": status, "ensayo": rehearse}[a.orden]()


if __name__ == "__main__":
    main()
