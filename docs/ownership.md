# Quién edita qué

Nadie edita carpetas ajenas. Si necesitas un cambio fuera de lo tuyo, pídelo en el informe.

| Carpeta | Responsable |
|---|---|
| `backend/agent3d/core`, `api`, `contracts.py`, `cli.py`, `contracts/` | Orquestador |
| `backend/pyproject.toml`, `uv.lock`, `frontend/package.json`, `pnpm-lock.yaml` | Orquestador |
| `frontend/src/core`, `ui`, `shell`, `main.tsx` | Orquestador |
| `docs/` (salvo `docs/reports/`), `.github`, `scripts`, `skill`, `CLAUDE.md` | Orquestador |
| Plugins `project`, `agent`, `cad`, `gestures`, `print`, `cnc`, `retouch`, `forge`, `versions`, `panels`, `safety`, `team` (backend, frontend y pruebas); `modelos/` | Orquestador |
| Plugins `importer`, `view`, `assembly`, `hands`, `measure`, `notes`, `scenes` en backend; `viewer`, `tree`, `assembly`, `hands`, `measure`, `notes`, `scenes` en frontend; sus pruebas | A |
| Plugins `motion`, `steps`, `fea`, `verify`, `checks`, `fits`, `guide`, `making`, `cables` (backend, frontend y pruebas); `backend/agent3d/core/materials.py` | B |
| Plugins `electronics` y `firmware` (backend, frontend y pruebas); `examples/electronica-*`; `modelos/componentes/`; `skill/guides/electronica.md`, `firmware.md`, `soldadura.md`; `docs/reports/E-*.md` | Duet, según `docs/duet.md` |
| Entornos y personajes de la Demo: `frontend/src/plugins/scenes/{demo,library,places}/`, `backend/agent3d/plugins/scenes/{demo,library,places}.py` y sus carpetas, `scripts/biblioteca.*`, `backend/tests/scenes/test_{demo,places}.py`, los textos `demo.*`, sus filas de `docs/LICENSES.md` y `docs/reports/entornos/` | Codex, según la skill `entornos` |
| `docs/reports/A-*.md` / `docs/reports/B-*.md` | A / B |
| `examples/<nombre>/` | Quien lo crea; `examples/build_samples.py` y `prensa` son del orquestador |

Pruebas en `backend/tests/<plugin>/` y junto al código en el frontend (`*.test.ts`).

## Nombres reservados de comandos
`import.*`, `view.*`, `parts.*`, `groups.*`, `hands.*`, `measure.*`, `annotations.*`, `scenes.*` → A · `joints.*`, `motion.*`, `steps.*`, `fea.*`, `materials.*`, `verify.*`, `checks.*`, `fits.*`, `guide.*`, `making.*`, `cables.*` → B · `electronics.*`, `firmware.*` → Duet · `project.*`, `jobs.*`, `agent.*`, `print.*`, `versions.*`, `panels.*`, `safety.*`, `cad.*`, `gestures.*`, `shape.*`, `forge.*`, `team.*` → orquestador.

Las notas (`annotations.*`) viven en el plugin `notes` desde la entrega A-3; `agent` conserva el cursor, la actividad y las capturas.

## Puertos y datos
| | API | Web | `AGENT3D_HOME` |
|---|---|---|---|
| Orquestador | 8100 | 5180 | por defecto |
| A | 8110 | 5181 | `.home` de su worktree |
| B | 8120 | 5182 | `.home` de su worktree |
| Duet | 8130 | 5183 | `.home` de su copia |
| Codex | 8140 | 5184 | `.home` de su copia |
| Varias IA | 8150 | 5185 | `.home` de su copia |

El MCP de Chrome DevTools comparte un navegador: `python scripts/browser_lock.py acquire A`, trabaja en tu propia pestaña y `release A` al terminar. Retenlo pocos minutos.
