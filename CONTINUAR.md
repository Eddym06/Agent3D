# Continuar Agent3D

Traspaso para el Claude que siga, al día el 27-12-2026. Lee esto primero; después `CLAUDE.md`, `docs/architecture.md`, `docs/ownership.md`, `docs/design.md` y `docs/scope-2.md`.

## Qué pidió el usuario
Agent3D: visor, ensamblador y simulador 3D que usan por igual una persona (interfaz) y una IA (herramientas), con calidad de producto premium. Se integrará en **su propio harness, que no es Claude Code** y llama a modelos por API. Recibe STEP + JSON de otro CAD, y también diseña piezas y conjuntos con ForgeDown. Guarda `.a3d`.

- Repo: https://github.com/Eddym06/Agent3D.git, rama `main`. Commit y push de cada integración verificada.
- Un orquestador y dos subagentes en paralelo (sonnet u opus; sonnet para lo sencillo), cada uno en su worktree y rama.
- El usuario habla español. Textos y documentación, en español.
- Autorizó las descargas que necesite el proyecto («descarga lo que necesites»). Preguntar antes de algo destructivo o de pago.

**Reglas que puso:** nunca `push --force`; sin secretos, binarios pesados ni dependencias en el repo; sin líneas de atribución en los commits; no usar Playwright; `tgrep` para buscar en el repo, nunca `grep` ni `rg`; nada se marca como hecho sin evidencia y se dice lo que no se probó; no copiar código, assets ni marca de terceros; licencias en `docs/LICENSES.md`. La electrónica, los circuitos y exportar geometría, que al principio quedaban fuera, ya están hechos. El simulador de aire es una idea para después.

## Dónde está cada cosa

Lo unido está en `main`. Del 27-12-2026 queda por unir una rama, `auditoria`, que lleva también `haas` (fresadora vertical, grabado, realidad virtual) y el brazo de metal. Contiene (juntas, muelles, fatiga, cabina, instalador, piezas básicas, ESP32 y STM32, más los arreglos de la auditoría) y `haas` (fresadora nueva). Mira `git log main..auditoria`.

## Hecho
El encargo original y el alcance añadido. Qué se comprobó, qué no y los límites conocidos están en `docs/status.md`; el detalle de cada parte, en `docs/reports/`; las decisiones, en `docs/decisions.md`.

## Siguiente paso
La lista única de lo que falta es `docs/pendiente.md`, con el orden de cierre. Las ideas sin aprobar, en `docs/ideas.md`.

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
- Tras un `git pull`, `pnpm build`: el puerto 8100 sirve la interfaz compilada. El servidor avisa si está desfasada.
- Orca, sin interfaz, supone siempre «Cool Plate». Hay que decirle la cama (`--curr-bed-type`) o calienta mal.
- Tras cambiar comandos, `agent3d skill`; tras cambiar modelos, `agent3d contracts` y `pnpm contract`. El CI lo exige.
- `main.tsx` no puede llevar `import.meta.glob`: Vite lo adelanta y las hojas de los plugins se cargarían antes que las de la base. Hay una prueba que lo vigila.
- Al principio se actualizaron paquetes globales de Python del usuario (pillow 11.3.0→13.0.0, platformdirs 4.9.2→4.16.0, webcolors 25.10.0→24.8.0), y pillow choca con su streamlit. Se le avisó y no respondió.
