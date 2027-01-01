<p align="center"><img src="frontend/public/icon.svg" width="120" alt="Logo de Agent3D"></p>

# Agent3D

Una mesa de trabajo 3D para armar, mover, probar y preparar piezas. La usan a la vez una **persona**, desde el navegador, y una **IA**, con herramientas: las dos ejecutan los mismos comandos sobre el mismo proyecto.

![Un paso de armado con las manos animadas](docs/img/armar.jpg)

Pídele a la IA un diseño y lo hace con [ForgeDown](docs/forgedown/README.md), un lenguaje propio de piezas y conjuntos. También recibe lo que hace tu CAD (STEP, y si hay, un JSON con materiales y juntas; SolidWorks, STL, 3MF y placas de KiCad) y guarda proyectos `.a3d`.

| Banco | Para qué |
|---|---|
| **Modelo** | Diseñar y retocar, colocar y encajar piezas, buscar choques, medir, trazar cables, dejar notas y comparar versiones en 3D |
| **Demo** | El diseño funcionando en un taller, un jardín, un escritorio, una cocina o una sala |
| **Mover** | Juntas, límites y motores, simulación con física y escenas de uso |
| **Electrónica** | Arduino, ESP32, STM32 y Raspberry Pi Pico (chip) emulados con su programa real, circuitos, motores y placas de KiCad encendidas |
| **Fabricación** | Cómo se hace cada pieza desde el bloque en bruto: proceso, operaciones animadas, avisos y material de partida. Al final se ensamblan |
| **Armar** | Pasos de montaje animados con sus herramientas, lista de materiales y guía de construcción para imprimir |
| **Resistencia** | Tensiones, uniones, vibraciones, pandeo, calor, fatiga y deformación al imprimir. Malla con Gmsh; resuelve Agent3D en memoria, o CalculiX si no es lineal |
| **Revisar** | Riesgos para las personas, piezas que se cruzan, huecos y paredes finas |
| **Producir** | Preparar los archivos para la máquina. Impresora: busca la mejor impresión entre varias laminadas de verdad y ajusta holguras con probetas. Fresadora y láser: sigue el archivo real y hace programas sencillos |

> Los cálculos y las revisiones son estimaciones: sirven para comparar y decidir qué probar. Agent3D no certifica que nada sea seguro y no envía nada a ninguna máquina.

## Instalar en Windows

Un solo archivo, `Agent3D-Instalar-VERSIÓN.exe` (unos 280 MB; ocupa 770 MB instalado). Trae todo lo que necesita: no hace falta instalar nada más ni ser administrador. Windows 10 u 11 de 64 bits.

1. Haz doble clic en él y pulsa **Instalar**. Tarda menos de un minuto.
2. Ábrelo desde el icono del escritorio o del menú Inicio. Agent3D se abre en tu navegador.
3. Se cierra desde su icono junto al reloj, con **Cerrar Agent3D**.

**Actualizar:** abre el instalador nuevo; sustituye al anterior. **Quitar:** Configuración > Aplicaciones > Agent3D > Desinstalar. En los dos casos tus proyectos se quedan: están en la carpeta `Agent3D` de tu usuario, junto con los programas opcionales que hayas descargado. Si algo no arranca, el motivo está en `registro.txt`, en esa misma carpeta.

> **El aviso de Windows.** El instalador no va firmado, porque eso exige un certificado de pago. Al abrirlo, Windows puede decir «Windows protegió su PC» y que el editor es desconocido: es cierto, no puede comprobar quién lo hizo. Ábrelo solo si te lo ha dado alguien de confianza o lo has construido tú; en ese caso, «Más información» > «Ejecutar de todas formas». No hace falta desactivar ninguna protección, y no lo hagas.

Todavía no hay una versión publicada para descargar. Para construir el archivo hace falta el entorno de desarrollo de abajo; después basta un comando, que lo deja en `dist/`:

```powershell
backend\.venv\Scripts\python scripts\instalador\construir.py
```

### Programas opcionales

Gmsh, CalculiX, OrcaSlicer y el compilador de Arduino no van en el instalador. Tampoco los emuladores de ESP32, STM32 y Pico. Al abrirlo por primera vez, Agent3D baja solo los emuladores, Gmsh y CalculiX (unos 80 MB); el compilador de cada placa, en cuanto la pones en el circuito (de 100 a 200 MB). Se ve en una pastilla arriba y se puede cancelar. OrcaSlicer, cuando lo uses. Para que no baje nada solo, `AGENT3D_NO_DOWNLOADS=1`. Comprueba que sean los originales y los guarda en su carpeta, sin instalar nada en Windows.

| Programa | Para | Cómo |
|---|---|---|
| Gmsh 4.15 y CalculiX 2.24 | Resistencia | Se baja solo la primera vez, o con el botón **Descargar** en el banco Resistencia |
| Compiladores y emuladores de Arduino, ESP32, STM32 y Pico | Electrónica | El emulador, la primera vez; el compilador, al poner la placa. Si ya tienes el compilador en Arduino IDE, se usa ese |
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

En **azul** está lo que haces tú; en **naranja**, lo que hace la IA. La interfaz está en español e inglés: `Ctrl K` y escribe «idioma». Los avisos que calcula el servidor también cambian de idioma; los nombres de materiales y las fichas de componentes siguen en español.

**En el celular o con gafas:** `Archivo > Conectar al celular` enseña un código QR para ver el modelo sobre tu mesa con la cámara. Todavía no se ha probado con un celular ni con unas gafas de verdad.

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
python examples\api\agente_minimo.py "Abre la prensa y dime si choca algo al cerrarla"
```

Tu programa debe hacer dos cosas:

- **Pedir permiso a la persona** cuando una herramienta responda `confirmation_required`, y repetir la llamada con `confirmed: true` solo si acepta. Quita ese campo de lo que escriba el modelo.
- **Seguir los cálculos largos**: si llega `job` con `result: null`, llama a `jobs` con `do="wait"`.

### Por MCP

- HTTP: `http://127.0.0.1:8100/mcp/`
- stdio, conectado al Agent3D abierto: `backend\.venv\Scripts\agent3d mcp`. Con el instalador, `%LOCALAPPDATA%\Programs\Agent3D\python\python.exe -m agent3d.cli mcp`.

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

Necesitas [Git](https://git-scm.com/downloads/win), [uv](https://docs.astral.sh/uv/getting-started/installation/), [Node.js 22 o superior](https://nodejs.org/) y pnpm (`npm install -g pnpm`). uv descarga Python 3.13 por su cuenta, sin tocar el del sistema.

```powershell
git clone https://github.com/Eddym06/Agent3D.git
cd Agent3D
cd backend; uv sync --python 3.13; cd ..
cd frontend; pnpm install; pnpm build; cd ..
backend\.venv\Scripts\agent3d serve --open examples\prensa\prensa.a3d
```

Abre http://127.0.0.1:8100. Para actualizar: `git pull` y repite `uv sync` y `pnpm install; pnpm build`. Si se te olvida, el servidor lo avisa al arrancar. En Linux es igual, con `backend/.venv/bin/agent3d`.

Pruebas y modo de desarrollo:

```powershell
cd backend; uv sync --group dev --python 3.13; .venv\Scripts\python -m pytest; .venv\Scripts\ruff check agent3d tests
cd frontend; pnpm typecheck; pnpm test; pnpm dev
```

`pnpm dev` sirve la interfaz en http://localhost:5180 y se recarga sola. Tras cambiar un comando, `agent3d skill` regenera la referencia de herramientas; tras cambiar un modelo, `agent3d contracts` y `pnpm contract`. Si añades avisos en el servidor, `python scripts/avisos.py faltan` dice cuáles no tienen inglés.

Una función nueva es una carpeta en `backend/agent3d/plugins/` y otra en `frontend/src/plugins/`; no hay listas que editar. Empieza por [`docs/architecture.md`](docs/architecture.md) y [`docs/design.md`](docs/design.md). El estado y lo que falta por probar están en [`docs/status.md`](docs/status.md).

## Licencia

**Agent3D by Eddy Manuel.** Con la colaboración de [Niko-Vanetti](https://github.com/Niko-Vanetti).

Es software libre con licencia [AGPL-3.0](LICENSE) y los términos de [NOTICE.md](NOTICE.md). Puedes usarlo, estudiarlo, modificarlo y compartirlo, también en una empresa. Lo que diseñes con él es tuyo y puedes venderlo.

- **Si repartes una versión modificada o la ofreces por internet**, publica su código con la misma licencia.
- **Da crédito**: «Basado en Agent3D by Eddy Manuel», con el enlace a este proyecto, también en su ventana «Acerca de».
- **Si lo quieres en un producto cerrado**, hace falta una licencia comercial aparte. Escribe a eddym062806@gmail.com.

Para aportar, lee [CONTRIBUTING.md](CONTRIBUTING.md).

Las licencias de las bibliotecas y programas que usa están en [`docs/LICENSES.md`](docs/LICENSES.md). Gmsh, CalculiX y OrcaSlicer se ejecutan como programas aparte y no forman parte de este repositorio.
