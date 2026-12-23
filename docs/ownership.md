# Quién edita qué

Nadie edita carpetas ajenas. Si necesitas un cambio fuera de lo tuyo, pídelo en el informe.

| Carpeta | Responsable |
|---|---|
| `backend/agent3d/core`, `api`, `contracts.py`, `cli.py`, `contracts/` | Orquestador |
| `backend/pyproject.toml`, `uv.lock`, `frontend/package.json`, `pnpm-lock.yaml` | Orquestador |
| `frontend/src/core`, `ui`, `shell`, `main.tsx` | Orquestador |
| `docs/` (salvo `docs/reports/`), `.github`, `scripts`, `skill`, `CLAUDE.md` | Orquestador |
| Plugins `project`, `agent`, `print` (backend, frontend y pruebas) | Orquestador |
| Plugins `importer`, `view`, `assembly`, `hands` en backend; `viewer`, `tree`, `assembly`, `hands` en frontend; sus pruebas | A |
| Plugins `motion`, `steps`, `fea` (backend, frontend y pruebas); `backend/agent3d/core/materials.py` | B |
| `docs/reports/A-*.md` / `docs/reports/B-*.md` | A / B |
| `examples/<nombre>/` | Quien lo crea; `examples/build_samples.py` y `prensa` son del orquestador |

Pruebas en `backend/tests/<plugin>/` y junto al código en el frontend (`*.test.ts`).

## Nombres reservados de comandos
`import.*`, `view.*`, `parts.*`, `groups.*`, `hands.*` → A · `joints.*`, `motion.*`, `steps.*`, `fea.*`, `materials.*` → B · `project.*`, `jobs.*`, `agent.*`, `annotations.*`, `print.*` → orquestador.

## Puertos y datos
| | API | Web | `AGENT3D_HOME` |
|---|---|---|---|
| Orquestador | 8100 | 5180 | por defecto |
| A | 8110 | 5181 | `.home` de su worktree |
| B | 8120 | 5182 | `.home` de su worktree |

El MCP de Chrome DevTools comparte un navegador: `python scripts/browser_lock.py acquire A`, trabaja en tu propia pestaña y `release A` al terminar. Retenlo pocos minutos.
