# Agent3D

Visor, ensamblador y simulador 3D que usan por igual personas e IA. Lee antes de tocar nada:
`docs/architecture.md` (cómo añadir algo), `docs/ownership.md` (qué puedes editar), `docs/design.md` (interfaz), `docs/status.md` (estado).

## Comandos (Windows, desde la raíz)
```
cd backend;  uv sync --group dev --python 3.13        # entorno
backend/.venv/Scripts/python -m agent3d.cli serve --port 8100 [--open examples/prensa/prensa.a3d]
cd frontend; pnpm install; pnpm dev                   # web en 5180; AGENT3D_PORT y AGENT3D_WEB_PORT cambian puertos
cd backend;  .venv/Scripts/python -m pytest           # y: .venv/Scripts/ruff check agent3d tests
cd frontend; pnpm test; pnpm typecheck
backend/.venv/Scripts/python -m agent3d.cli contracts; cd frontend; pnpm contract   # tras cambiar core/models.py
```

## Reglas
- La IA es quien trabaja; la persona pide, mira y decide (decisión 29). Diseña cada función primero para la IA.
- Todo cambio pasa por un comando del bus. La interfaz no tiene caminos propios.
- Identificadores del código en inglés; textos, comentarios y docs en español. Textos visibles siempre con `t()`.
- Sin dependencias nuevas sin pasar por el orquestador y `docs/LICENSES.md`. Gmsh, CalculiX y OrcaSlicer nunca se importan: se ejecutan.
- Un resultado aproximado se marca como borrador. No presentes una simulación como certificación.
- Azul (`--accent`) = persona; naranja (`--agent`) = IA. Sin emojis, sin degradados.
- Nada está hecho sin evidencia: prueba, captura o medida. Di lo que no pudiste probar.
- Prueba en navegador con el MCP de Chrome DevTools, nunca Playwright, y con `scripts/browser_lock.py`.
- No uses `git push --force`. No subas binarios pesados, secretos ni dependencias.
