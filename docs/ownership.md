# Quién edita qué

Nadie edita carpetas ajenas. Si necesitas un cambio fuera de lo tuyo, pídelo en el informe.

| Carpeta | Responsable |
|---|---|
| `backend/agent3d/core`, `api`, `contracts.py`, `cli.py`, `contracts/` | Orquestador |
| `backend/pyproject.toml`, `uv.lock`, `frontend/package.json`, `pnpm-lock.yaml` | Orquestador |
| `frontend/src/core`, `ui`, `shell`, `main.tsx` | Orquestador |
| `docs/` (salvo `docs/reports/`), `.github`, `scripts`, `skill`, `CLAUDE.md` | Orquestador |
| Plugins `project`, `agent`, `print`, `versions`, `panels`, `safety` (backend, frontend y pruebas) | Orquestador |
| Plugins `importer`, `view`, `assembly`, `hands`, `measure`, `notes`, `scenes` en backend; `viewer`, `tree`, `assembly`, `hands`, `measure`, `notes`, `scenes` en frontend; sus pruebas | A |
| Plugins `motion`, `steps`, `fea`, `verify`, `fits`, `guide`, `cables` (backend, frontend y pruebas); `backend/agent3d/core/materials.py` | B |
| `docs/reports/A-*.md` / `docs/reports/B-*.md` | A / B |
| `examples/<nombre>/` | Quien lo crea; `examples/build_samples.py` y `prensa` son del orquestador |

Pruebas en `backend/tests/<plugin>/` y junto al código en el frontend (`*.test.ts`).

## Nombres reservados de comandos
`import.*`, `view.*`, `parts.*`, `groups.*`, `hands.*`, `measure.*`, `annotations.*`, `scenes.*` → A · `joints.*`, `motion.*`, `steps.*`, `fea.*`, `materials.*`, `verify.*`, `fits.*`, `guide.*`, `cables.*` → B · `project.*`, `jobs.*`, `agent.*`, `print.*`, `versions.*`, `panels.*`, `safety.*` → orquestador.

**Traspaso:** `annotations.*` y las notas del frontend siguen en el plugin `agent` hasta la entrega A-3; entonces A las mueve al plugin `notes` y puede quitar de `agent` solo esos archivos y registros.

## Puertos y datos
| | API | Web | `AGENT3D_HOME` |
|---|---|---|---|
| Orquestador | 8100 | 5180 | por defecto |
| A | 8110 | 5181 | `.home` de su worktree |
| B | 8120 | 5182 | `.home` de su worktree |

El MCP de Chrome DevTools comparte un navegador: `python scripts/browser_lock.py acquire A`, trabaja en tu propia pestaña y `release A` al terminar. Retenlo pocos minutos.
