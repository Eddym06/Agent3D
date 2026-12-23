# Agent3D

Visualiza, ensambla y simula piezas 3D. Lo usan por igual una persona, desde el navegador, y un modelo de IA, con herramientas. Recibe STEP + JSON y trabaja con proyectos `.a3d`.

En construcción: consulta `docs/status.md`.

## Arrancar en Windows

Necesitas [uv](https://docs.astral.sh/uv/), Node 22 o superior y pnpm.

```powershell
cd backend; uv sync --python 3.13; cd ..
cd frontend; pnpm install; pnpm build; cd ..
backend/.venv/Scripts/python -m agent3d.cli serve --open examples/prensa/prensa.a3d
```

Abre http://127.0.0.1:8100.
