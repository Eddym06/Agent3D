# Continuar Agent3D

Traspaso del 23-12-2026 para el Claude que siga. Lee esto primero; después `CLAUDE.md`, `docs/architecture.md`, `docs/ownership.md`, `docs/design.md` y `docs/scope-2.md`.

## Qué pidió el usuario
Agent3D: visor, ensamblador y simulador 3D que usan por igual una persona (interfaz) y una IA (herramientas), con calidad de producto premium. Se integrará en **su propio harness, que no es Claude Code** y llama a modelos por API. El diseño CAD lo hace otra herramienta: Agent3D recibe STEP + JSON y guarda `.a3d`.

- Repo: https://github.com/Eddym06/Agent3D.git, rama `main`. Commit y push de cada integración verificada.
- Un orquestador y dos subagentes en paralelo (sonnet u opus; sonnet para lo sencillo), cada uno en su worktree y rama.
- El usuario habla español. Textos y documentación, en español.
- Autorizó las descargas que necesite el proyecto («descarga lo que necesites»). Preguntar antes de algo destructivo o de pago.

**Reglas que puso:** nunca `push --force`; sin secretos, binarios pesados ni dependencias en el repo; sin líneas de atribución en los commits; no usar Playwright; `tgrep` para buscar en el repo, nunca `grep` ni `rg`; nada se marca como hecho sin evidencia y se dice lo que no se probó; no copiar código, assets ni marca de terceros; licencias en `docs/LICENSES.md`. Fuera de alcance: aerodinámica, termodinámica, exportar geometría, electrónica y circuitos.

## Dónde está cada cosa

| Rama | Contenido |
|---|---|
| `main` | Lo que había antes: fases 0 a 4 y 9 |
| `pr1-integracion` | Pull request 1, a `main` |
| `pr2-alcance` | Pull request 2, encima del 1. **Es la rama más completa: trabaja desde aquí** |
| `agente-a`, `agente-b` | Trabajo de los subagentes, ya integrado entero. Sirven de historial |

Eddy pidió dejarlo todo en dos pull requests y él los fusiona: nada va directo a `main`. Primero el 1 y después el 2.

## Hecho
Todo el encargo original y el alcance añadido. Qué se comprobó, qué no y los límites conocidos están en `docs/status.md`; el detalle de cada parte, en `docs/reports/`; las decisiones, en `docs/decisions.md`.

## Siguiente paso exacto
1. Mirar los comentarios y el CI de los dos pull requests y resolver lo que salga. Un arreglo del 1 se hace en `pr1-integracion` y se trae a `pr2-alcance` con una fusión.
2. Cuando estén fusionados: probar en el Windows de Eddy lo que dice «Sin comprobar» en `docs/status.md`, empezando por la descarga de Gmsh y CalculiX, un laminado real y la fluidez.
3. Después, sus peticiones o las «Ideas para después».

## Cómo probar
```powershell
cd backend; uv sync --group dev --python 3.13; .venv/Scripts/python -m pytest; .venv/Scripts/ruff check agent3d tests
cd frontend; pnpm install; pnpm typecheck; pnpm test
```
- Servidores: `.claude/launch.json` (`api` en 8100, `web` en 5180). A usa 8110/5181 y B 8120/5182.
- **MCP de Chrome DevTools:** abre un Chrome aparte con `--remote-debugging-port=9223 --user-data-dir=<carpeta vacía>` y conecta el MCP a él. No abras ni copies el perfil personal del usuario.
- OrcaSlicer está en `~/Agent3D/herramientas/orcaslicer-2.5.4/` de esta máquina. En otra, `print.install_slicer` lo descarga y verifica; sin él se saltan las pruebas de laminado real.

## A tener en cuenta
- En Linux sin pantalla hace falta EGL para dibujar sin navegador; el programa lo elige solo. El CI de Windows no tiene OpenGL: las pruebas que dibujan se saltan o lo toleran allí.
- Tras cambiar comandos, `agent3d skill`; tras cambiar modelos, `agent3d contracts` y `pnpm contract`. El CI lo exige.
- `main.tsx` no puede llevar `import.meta.glob`: Vite lo adelanta y las hojas de los plugins se cargarían antes que las de la base. Hay una prueba que lo vigila.
- Al principio se actualizaron paquetes globales de Python del usuario (pillow 11.3.0→13.0.0, platformdirs 4.9.2→4.16.0, webcolors 25.10.0→24.8.0), y pillow choca con su streamlit. Se le avisó y no respondió.
