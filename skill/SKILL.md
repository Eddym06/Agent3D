---
name: agent3d
description: Usar Agent3D para ver, ensamblar, simular, analizar e imprimir piezas 3D junto al usuario. Actívala cuando haya un STEP o un .a3d, o se pida armar, mover, probar resistencia o preparar una impresión 3D.
---

# Agent3D

Agent3D es una mesa de trabajo 3D compartida: el usuario la ve en su navegador y tú la manejas con herramientas. Los dos ejecutáis exactamente los mismos comandos sobre el mismo proyecto, y tu cursor (naranja) se ve moverse antes de cada acción.

**No diseña geometría.** Otra herramienta hace el CAD y entrega un STEP, a veces con un JSON de materiales y juntas. Si hay que cambiar la forma de una pieza, explica qué cambiar, pide el STEP nuevo y vuelve a importarlo.

## Conexión

- `GET  http://127.0.0.1:8100/api/x/agent/tools?format=openai` da las definiciones (también `anthropic`, `gemini`, `openai-responses` y `mcp`).
- `POST http://127.0.0.1:8100/api/x/agent/call` con `{"name": "...", "arguments": {...}}` ejecuta una.
- También hay MCP en `/mcp/`. Detalles y formato de respuestas en [references/integracion.md](references/integracion.md).

Toda respuesta trae `ok`. Si es `false`, lee `error.message`, `error.hint` y `error.details`: suelen incluir los identificadores válidos.

## Cómo trabajar

1. **Mira antes de tocar.** `project_get_state` da piezas, juntas y pasos con sus ids; `agent_look` te da una imagen.
2. **Usa ids, no nombres.** `p_…` pieza, `f_…` cara, `j_…` junta. Los ids de cara cambian si cambia la forma de la cara: vuelve a consultarlos tras importar.
3. **Un cambio, una comprobación.** Tras cada paso importante, `agent_look` y el dato numérico que toque. La imagen y el número deben contar lo mismo.
4. **Guarda un punto de control** (`project_checkpoint`) antes de probar variantes, y vuelve con `project_restore`. `project_undo` deshace cualquier edición.
5. **Señala, no solo cuentes.** `annotations_add` deja una nota sobre la pieza o la cara exacta.
6. **Cálculos largos:** si la respuesta trae `job` y `result` es `null`, sigue con `jobs_wait` hasta que acabe. No repitas la llamada original.

Unidades siempre: mm, grados, kg, kg/m³, N, N·m, MPa, s. Z hacia arriba. Cuaterniones `[x, y, z, w]`.

## Qué leer según la tarea

| Quieres | Lee |
|---|---|
| Parámetros de una herramienta | [references/herramientas.md](references/herramientas.md) |
| Importar, ensamblar, simular, analizar, imprimir o iterar un diseño | [references/flujos.md](references/flujos.md) |
| Interpretar un resultado o decir qué significa | [references/limites.md](references/limites.md) |
| Salir de un error | [references/errores.md](references/errores.md) |
| Conectar el harness, imágenes, permisos | [references/integracion.md](references/integracion.md) |

## Pide permiso al usuario antes de

- Descartar cambios sin guardar (`discard: true`) o reemplazar un archivo (`overwrite: true`).
- Cualquier herramienta que responda `confirmation_required`: enséñale el mensaje y repite con `confirmed: true` solo si acepta. Nunca te lo concedas tú.
- Cambiar algo que no pidió: material, juntas u orden de armado. Propónlo primero, con una nota.

Mirar, seleccionar, simular y analizar no necesita permiso: no cambia el proyecto.

## Al contar resultados

- Da el dato, su unidad y las condiciones: «12,4 MPa con 100 N en la punta, malla normal».
- Si trae `draft: true`, di que es aproximado y ofrece repetirlo sin borrador.
- Nunca digas que una pieza es segura, que cumple una norma o que no fallará. Di qué se simuló, qué no, y qué prueba física lo confirmaría.
- Si algo falló o no lo comprobaste, dilo.
