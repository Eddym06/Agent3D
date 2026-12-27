---
name: agent3d-dev
description: Cómo añadir, probar y entregar una función en Agent3D (comando, plugin, panel, escena o cálculo). Úsala al trabajar en este repositorio.
---

# Trabajar en Agent3D

1. Mira `docs/ownership.md`: ¿es tuya la carpeta? Si no, pide el cambio en tu informe.
2. Diseña primero el comando (nombre, parámetros con unidades, resultado, errores). Si la IA no puede usarlo leyendo solo su docstring, está mal descrito.
3. Escribe la prueba con `run`, `prensa` y `rt` de `backend/tests/conftest.py`. Incluye el caso imposible: id inexistente, valor fuera de rango, cancelación.
4. Lanza errores con `A3DError(code, mensaje, hint=...)`: el mensaje dice qué pasó y el hint cómo salir.
5. Interfaz: componentes de `src/ui`, tokens de `docs/design.md`, textos con `t()`, y los estados vacío, carga, error y borrador.
6. Verifica en el navegador: captura en claro y oscuro, consola limpia, teclado. Critica la captura antes de darla por buena.
7. Pasa pytest, ruff, vitest y tsc. Escribe el informe en `docs/reports/`.

## Al terminar
- Un comando nuevo va en su grupo de `plugins/agent/toolset.py`. Mira antes si basta con ampliar uno.
- La lista de herramientas se manda entera en cada conversación: hay un tope de letras en `tests/agent/test_agent.py`. Descripciones cortas; lo que se usa poco va en `LIGHT`.
- Tras cambiar comandos, `python -m agent3d.cli skill`; tras cambiar `core/models.py`, `contracts` y `pnpm contract`. El CI lo exige.
- Un arreglo lleva una prueba que fallaba antes.
- `docs/status.md`, `docs/pendiente.md` y `docs/decisions.md` los pone al día quien une las ramas, no cada rama.
- El repositorio es público: ni claves, ni rutas personales, ni cómo se explota un fallo.

## Trampas conocidas
- MuJoCo: metros y cuaternión `[w,x,y,z]`. Agent3D: mm y `[x,y,z,w]`.
- `import_step` devuelve la pieza suelta, sin envoltorio, cuando el archivo tiene una sola.
- OpenCascade no es seguro entre hilos sobre la misma forma: usa `ctx.geometry`, que ya lleva candado al mallar.
- `Part.home` es la pose ensamblada; `Part.pose`, la actual. Juntas y pasos se definen respecto a `home`.
- Las poses temporales (`setTransientPose`) no generan comandos: límpialas al terminar.
- En PowerShell 5.1 no uses `Set-Content` sin `-Encoding utf8`: rompe los acentos.
