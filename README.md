# Agent3D

Una mesa de trabajo 3D para armar, mover, probar y preparar piezas. La usan a la vez una **persona**, desde el navegador, y una **IA**, con herramientas: las dos ejecutan los mismos comandos sobre el mismo proyecto.

![Un paso de armado con las manos animadas](docs/img/armar.jpg)

No diseña piezas. Recibe lo que hace tu CAD (STEP, y si hay, un JSON con materiales y juntas; también STL y 3MF) y guarda proyectos `.a3d`.

| Banco | Para qué |
|---|---|
| **Ensamblar** | Colocar y encajar piezas, buscar choques, medir, trazar cables, dejar notas y comparar versiones en 3D |
| **Mover** | Juntas, límites y motores, simulación con física y escenas de uso |
| **Fabricación** | Cómo se hace cada pieza desde el bloque en bruto: proceso, operaciones animadas, avisos y material de partida |
| **Armar** | Pasos de montaje con manos animadas, lista de materiales y guía de construcción para imprimir |
| **Resistencia** | Tensiones y deformación de una pieza. Malla con Gmsh; resuelve Agent3D en memoria, o CalculiX si no es lineal |
| **Revisar** | Riesgos para las personas, piezas que se cruzan, huecos y paredes finas |
| **Producir** | Preparar los archivos para la máquina. Hoy, impresión 3D: buscar la mejor impresión entre varias laminadas de verdad, ver una impresora siguiendo el archivo real con avisos de choques, ajustar holguras con probetas y abrir el resultado en tu programa |

> Los cálculos y las revisiones son estimaciones: sirven para comparar y decidir qué probar. Agent3D no certifica que nada sea seguro y no envía nada a ninguna máquina.

## Instalar en Windows

Necesitas [Git](https://git-scm.com/downloads/win), [uv](https://docs.astral.sh/uv/getting-started/installation/), [Node.js 22 o superior](https://nodejs.org/) y pnpm (`npm install -g pnpm`). uv descarga Python 3.13 por su cuenta, sin tocar el del sistema.

```powershell
git clone https://github.com/Eddym06/Agent3D.git
cd Agent3D
cd backend; uv sync --python 3.13; cd ..
cd frontend; pnpm install; pnpm build; cd ..
```

Para arrancarlo:

```powershell
backend\.venv\Scripts\agent3d serve --open examples\prensa\prensa.a3d
```

Abre http://127.0.0.1:8100. Tus proyectos y archivos subidos quedan en la carpeta `Agent3D` de tu usuario.

Para actualizar: `git pull` y repite las líneas de `uv sync` y `pnpm install; pnpm build`. Si se te olvida, el servidor lo avisa al arrancar.

En Linux es igual, con `backend/.venv/bin/agent3d`.

### Programas opcionales

Agent3D los descarga cuando los pides, comprueba que sean los originales y los guarda en su carpeta, sin instalar nada en Windows.

| Programa | Para | Cómo |
|---|---|---|
| Gmsh 4.15 y CalculiX 2.24 | Resistencia | Botón **Descargar** en el banco Resistencia |
| OrcaSlicer 2.5.4 | Laminar | Botón **Descargar OrcaSlicer** en Producir. Si ya lo tienes, indica su ruta en `AGENT3D_ORCA` |

## Usarlo

1. Suelta un STEP en la ventana, o abre un ejemplo. Si tienes el JSON de materiales y juntas, suéltalos juntos.
2. Elige un banco arriba. El panel derecho enseña lo que se puede hacer en él.
3. `Ctrl K` busca cualquier acción por su nombre y enseña su atajo.
4. Todo se deshace con `Ctrl Z`, también lo que haga la IA. `Ctrl S` guarda.

| Tecla | Acción | Tecla | Acción |
|---|---|---|---|
| `F` | Encuadrar | `M` | Mover y girar |
| `C` | Cortar la vista | `E` | Encajar |
| `X` | Separar las piezas | `D` | Medir |
| `H` / `I` | Ocultar / ver solo | `N` / `⇧N` | Nota / dibujar |
| `Q` | Elegir piezas o caras | `Espacio` | Reproducir |

En **azul** está lo que haces tú; en **naranja**, lo que hace la IA. La interfaz está en español e inglés: `Ctrl K` y escribe «idioma». Los avisos que calcula el servidor salen por ahora solo en español.

### El JSON que acompaña al STEP

Es opcional. Las piezas se buscan por su nombre en el STEP. El formato completo está en [`contracts/input.schema.json`](contracts/input.schema.json) y hay un ejemplo real en [`examples/prensa/prensa.json`](examples/prensa/prensa.json).

Las juntas también se pueden sacar de Fusion con [`examples/fusion-juntas`](examples/fusion-juntas), o importar desde un URDF.

## Conectar una IA

Con Agent3D abierto, cualquier programa que llame a un modelo puede usarlo. No hace falta Claude Code ni ningún cliente concreto.

### Por API

```http
GET  http://127.0.0.1:8100/api/x/agent/tools?format=openai
POST http://127.0.0.1:8100/api/x/agent/call
     {"name": "project_get_state", "arguments": {}}
```

`format` admite `openai`, `openai-responses`, `anthropic`, `gemini` y `mcp`: son las definiciones listas para pasar al modelo. El bucle completo cabe en pocas líneas:

```python
import json, urllib.request

BASE = "http://127.0.0.1:8100/api/x/agent"

def http(url, body=None):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data, {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(request, timeout=180))

def call(name, **arguments):
    return http(f"{BASE}/call", {"name": name, "arguments": arguments})

tools = http(f"{BASE}/tools?format=openai")            # pásalas al modelo tal cual
state = call("project_get_state")                      # {"ok": true, "result": {...}, "images": []}
view = call("agent_look", view="iso")                  # view["images"][0] = {"mime", "data" en base64}
```

[`examples/api/agente_minimo.py`](examples/api/agente_minimo.py) es un agente entero sin dependencias. Sin configurar nada hace una demostración; con `MODEL_URL`, `MODEL_NAME` y `MODEL_KEY` usa tu modelo:

```powershell
python examples\api\agente_minimo.py "Abre la prensa y dime qué choca al cerrarla"
```

Tu programa debe hacer dos cosas:

- **Pedir permiso a la persona** cuando una herramienta responda `confirmation_required`, y repetir la llamada con `confirmed: true` solo si acepta. Quita ese campo de lo que escriba el modelo.
- **Seguir los cálculos largos**: si llega `job` con `result: null`, llama a `jobs` con `do="wait"`.

### Por MCP

- HTTP: `http://127.0.0.1:8100/mcp/`
- stdio: `backend\.venv\Scripts\agent3d mcp`, que se conecta al Agent3D abierto.

### Las instrucciones para el modelo

La carpeta [`skill/`](skill/SKILL.md) enseña a una IA a trabajar bien con Agent3D. Dale `SKILL.md` como instrucciones y deja que abra las demás guías solo cuando le hagan falta: cada una cubre una tarea (importar, simular, imprimir…) con los pasos, los errores habituales y cómo comprobar el resultado. Los detalles de conexión están en [`integracion.md`](skill/references/integracion.md).

## Ajustes

| Variable | Qué cambia |
|---|---|
| `AGENT3D_HOME` | Carpeta de proyectos, subidas y programas. Por defecto, `Agent3D` en tu usuario |
| `AGENT3D_PORT` | Puerto, 8100 por defecto |
| `AGENT3D_ROOTS` | Otras carpetas de las que puede leer archivos, separadas por `;` (`:` en Linux) |
| `AGENT3D_HOSTS` | Nombres de equipo desde los que se admite la conexión, además del propio |
| `AGENT3D_ORCA`, `AGENT3D_GMSH`, `AGENT3D_CCX` | Ruta de cada programa si ya lo tienes |

Agent3D está pensado para usarse en tu propio equipo: no tiene usuarios ni contraseñas. No lo expongas a internet.

## Desarrollar

```powershell
cd backend; uv sync --group dev --python 3.13; .venv\Scripts\python -m pytest; .venv\Scripts\ruff check agent3d tests
cd frontend; pnpm typecheck; pnpm test; pnpm dev
```

`pnpm dev` sirve la interfaz en http://localhost:5180 y se recarga sola. Tras cambiar un comando, `agent3d skill` regenera la referencia de herramientas; tras cambiar un modelo, `agent3d contracts` y `pnpm contract`.

Una función nueva es una carpeta en `backend/agent3d/plugins/` y otra en `frontend/src/plugins/`; no hay listas que editar. Empieza por [`docs/architecture.md`](docs/architecture.md) y [`docs/design.md`](docs/design.md). El estado y lo que falta por probar están en [`docs/status.md`](docs/status.md).

## Licencias

Las de las bibliotecas y programas que usa están en [`docs/LICENSES.md`](docs/LICENSES.md). Gmsh, CalculiX y OrcaSlicer se ejecutan como programas aparte y no forman parte de este repositorio.
