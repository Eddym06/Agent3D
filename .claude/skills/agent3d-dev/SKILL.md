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

## Trampas conocidas
- MuJoCo: metros y cuaternión `[w,x,y,z]`. Agent3D: mm y `[x,y,z,w]`.
- `import_step` devuelve la pieza suelta, sin envoltorio, cuando el archivo tiene una sola.
- OpenCascade no es seguro entre hilos sobre la misma forma: usa `ctx.geometry`, que ya lleva candado al mallar.
- `Part.home` es la pose ensamblada; `Part.pose`, la actual. Juntas y pasos se definen respecto a `home`.
- Las poses temporales (`setTransientPose`) no generan comandos: límpialas al terminar.
- En PowerShell 5.1 no uses `Set-Content` sin `-Encoding utf8`: rompe los acentos.
