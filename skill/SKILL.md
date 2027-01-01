---
name: agent3d
description: Usar Agent3D para diseñar piezas y mecanismos 3D que funcionen de verdad, desde preguntar y planear hasta probarlos, y ver, ensamblar, medir, simular, analizar, documentar e imprimir junto al usuario. Actívala cuando haya un STEP, STL, 3MF, .a3d, un ensamble de SolidWorks o una placa de KiCad; cuando se pida diseñar una pieza, una caja o un soporte a medida, o copiar un objeto a partir de fotos; armar o mover un conjunto; probar resistencia, uniones, muelles, clips, fatiga, calor o vibraciones; montar y programar un Arduino, un ESP32 o un STM32 con servos y sensores; revisar riesgos; hacer una guía de montaje; o preparar impresión 3D, láser o fresadora.
---

# Agent3D

Agent3D es una mesa de trabajo 3D compartida: el usuario la ve en su navegador y tú la manejas con herramientas. Los dos ejecutáis exactamente los mismos comandos sobre el mismo proyecto, y tu cursor (naranja) se ve moverse antes de cada acción.

**Trae su propio lenguaje de diseño.** Con [ForgeDown](guides/forgedown.md) creas piezas mecánicas desde cero, con medidas que se cambian después. Lo más complejo llega de un CAD en STEP, a veces con un JSON de materiales y juntas. Esas piezas se cambian con [retoques](guides/retoques.md) sueltos o con una [receta](guides/recetas.md) de varios pasos; todo queda anotado para pasarlo al CAD. Si hay que rediseñar una pieza del CAD, explica qué cambiar, pide el STEP nuevo y vuelve a importarlo.

## Conexión

- `GET  http://127.0.0.1:8100/api/x/agent/tools?format=openai` da las definiciones (también `anthropic`, `gemini`, `openai-responses` y `mcp`).
- `POST http://127.0.0.1:8100/api/x/agent/call` con `{"name": "...", "arguments": {...}}` ejecuta una.
- También hay MCP en `/mcp/`. Detalles y formato de respuestas en [references/integracion.md](references/integracion.md).

Toda respuesta trae `ok`. Si es `false`, lee `error.message`, `error.hint` y `error.details`: suelen incluir los identificadores válidos.

## Las herramientas

Cada herramienta agrupa acciones parecidas y eliges con `do`: `parts_place(do="move", …)`. `do="help"` explica sus opciones, y con `of` una entera con sus parámetros.

La descripción de cada herramienta ya trae sus opciones y campos: no pidas ayuda antes de llamar. Las que se usan poco (cables, escenas, demo, manos, gestos, ajustes, fabricación, paneles, fresadora y láser, fotos, y laminar y simular la impresora) solo traen los nombres: pide antes `do="help"` con `of` y la opción.

Para gastar menos llamadas: `batch` manda varios pasos juntos y deja usar lo que devolvió uno en el siguiente (`"$1.id"`); `look: true` devuelve la imagen junto con el cambio. Los cálculos ya esperan solos hasta 45 s.

```json
{"steps": [
  {"tool": "view", "args": {"do": "select", "parts": ["p_1a2b3c4d"]}},
  {"tool": "parts_edit", "args": {"do": "color", "parts": "$1.parts", "color": "#3366cc"}}
], "look": true}
```

## Si te piden crear algo: primero que funcione

**Pregunta, planea, construye y prueba, en ese orden.** Lee [planear](guides/planear.md) antes de dibujar cualquier cosa con más de una pieza, que se mueva o que lleve electrónica:
1. **Pregunta** qué tiene que hacer y qué piezas hay. Lo que nadie diga, decídelo tú y apúntalo como supuesto.
2. **Razona** qué lo mueve, qué lo alimenta, qué sujeta cada pieza y cómo se monta. Con números.
3. **Escribe `plan.md`** y enséñalo. Con él, lanza a otra IA de [taller](guides/equipo.md) que monte el entorno mientras diseñas y la fabricación cuando le avises. Tú no dibujas entornos ni componentes que falten.
4. **Construye de dentro afuera:** lo comprado, lo que lo une y, al final, la carcasa.
5. **Pruébalo en marcha.** Verse bien y no chocar no es funcionar.

## Cómo trabajar

1. **Mira antes de tocar.** `project_get_state` da piezas, juntas y pasos con sus ids; `agent_look` te da una imagen. Si trae `recoverable`, hay trabajo que no se guardó cuando Agent3D se cerró: pregunta al usuario si lo abres o lo descartas con `project_file(do="recover")`.
2. **Usa ids, no nombres.** `p_…` pieza, `f_…` cara, `j_…` junta. Los ids de cara cambian si cambia la forma de la cara: vuelve a consultarlos tras importar.
3. **Un cambio, una comprobación.** Tras cada paso importante, `agent_look` y el dato numérico que toque. La imagen y el número deben contar lo mismo. Si `source` es `server`, no hay navegador abierto y solo ves las piezas.
4. **Guarda un punto de control** (`project_history(do="checkpoint")`) antes de probar variantes, y vuelve con `project_history(do="restore")`. `project_history(do="undo")` deshace cualquier edición.
5. **Señala, no solo cuentes.** `annotations(do="add")` deja una nota sobre la pieza o la cara exacta.
6. **Cálculos largos:** si la respuesta trae `job` y `result` es `null`, sigue con `jobs(do="wait")` hasta que acabe: entonces devuelve el resultado, o el error, de la herramienta que lo lanzó. No repitas la llamada original.
- **Atiende los pedidos.** La persona señala algo con «Cambiar» y lo pide. Si una respuesta trae `pending_requests`, o quieres quedarte a la escucha, usa `annotations_requests` (con `wait`), míralo con `annotations(do="read")` y ciérralo con `annotations(do="edit")` (`resolved: true` y `reply` con lo que hiciste). Si el pedido no cuadra con lo señalado (habla de «los tornillos» y esa pieza no lleva), no cambies otra cosa parecida: pregunta en `reply`, déjalo abierto y sigue con lo demás.
- **Propón qué probar.** Con un diseño abierto, `annotations_suggest` pone en el «+» de la persona hasta cuatro cosas concretas de ese diseño (una prueba de resistencia, preparar la impresión). Solo lo que puedas cumplir.

Unidades siempre: mm, grados, kg, kg/m³, N, N·m, MPa, s. Z hacia arriba. Cuaterniones `[x, y, z, w]`.

## Qué leer según la tarea

Lee **solo** la guía de lo que vas a hacer; ninguna hace falta por adelantado.

| Quieres | Guía |
|---|---|
| Crear algo nuevo que tenga que funcionar: preguntar, planear y probar | [planear](guides/planear.md) |
| Abrir un STEP, STL, 3MF, .a3d o un ensamble de SolidWorks | [importar](guides/importar.md) |
| Copiar un objeto real a partir de sus fotos | [fotos](guides/fotos.md) |
| Colocar y encajar piezas | [ensamblar](guides/ensamblar.md) |
| Juntas, límites, motores, física y tirar de las piezas en vivo | [simulacion](guides/simulacion.md) |
| Límites que el diseño tiene que cumplir, y la prueba final antes de darlo por terminado | [requisitos](guides/requisitos.md) |
| ¿Chocan las piezas? Quietas, `parts_check_collisions`; al abrir, cerrar o girar, la misma con `travel: true` | [simulacion](guides/simulacion.md) |
| Orden de montaje, herramientas, insertos, choques al entrar | [armado](guides/armado.md) |
| Grabar las manos del usuario y usar el gesto en un paso | [gestos](guides/gestos.md) |
| Cómo se hace una pieza: fresar, tornear, cortar, imprimir | [fabricacion](guides/fabricacion.md) |
| Hojas para fabricar y lista de compra | [construccion](guides/construccion.md) |
| Recorrido y corte de cables y mangueras | [cableado](guides/cableado.md) |
| Arduino, ESP32, STM32, servos, sensores, piezas sueltas y placas de KiCad: montar el circuito, encenderlo y comprobarlo | [electronica](guides/electronica.md) |
| Escribir y compilar el programa de la placa, monitor serie | [firmware](guides/firmware.md) |
| Enseñar cómo se usa | [escenas](guides/escenas.md) |
| Tensión, deformación y factor; piezas unidas con tornillos; muelles, clips y fatiga | [esfuerzos](guides/esfuerzos.md) |
| Lo que aguanta cada pieza de un mecanismo en marcha | [esfuerzos-movimiento](guides/esfuerzos-movimiento.md) |
| Vibraciones, resonancia y pandeo | [vibraciones](guides/vibraciones.md) |
| Temperatura, dilatación, y cuánto se curva una pieza al imprimirla | [calor](guides/calor.md) |
| Riesgos para las personas y errores de geometría | [seguridad](guides/seguridad.md) |
| Holguras entre piezas impresas | [ajustes](guides/ajustes.md) |
| Preparar una impresión 3D | [impresion](guides/impresion.md) |
| Cambiar un agujero, un borde o el grosor, o partir una pieza | [retoques](guides/retoques.md) |
| Diseñar una pieza desde cero, o una con medidas que se puedan cambiar | [forgedown](guides/forgedown.md) |
| Añadir o quitar material, ejes, roscas, texto o copias en una pieza que ya existe | [recetas](guides/recetas.md) |
| Hacer o comprobar un programa G-code de fresadora | [fresadora](guides/fresadora.md) |
| Cortar con láser, grabar nombres o comprobar su programa | [laser](guides/laser.md) |
| Ver el montaje en una superficie con la cámara del celular | [movil](guides/movil.md) |
| Cotas, notas y dibujos del usuario | [medir-y-notas](guides/medir-y-notas.md) |
| Cámara, corte, explosión, capturas | [vista](guides/vista.md) |
| Dar al usuario controles propios | [paneles](guides/paneles.md) |
| Guardar, comparar, volver atrás, mejorar | [versiones](guides/versiones.md) |
| Trabajar con otra IA que monte el entorno y la fabricación, o que haga un componente que falta | [equipo](guides/equipo.md) |
| Salir de un error | [errores](guides/errores.md) |

Para consultar: parámetros en [herramientas](references/herramientas.md) (es larga: busca el nombre de la herramienta, no la leas entera), plan para copiar en [plantilla-plan](references/plantilla-plan.md), significado de un resultado en [limites](references/limites.md) y conexión del harness en [integracion](references/integracion.md).

## Pide permiso al usuario antes de

- Descartar cambios sin guardar (`discard: true`) o reemplazar un archivo (`overwrite: true`).
- Cualquier herramienta que responda `confirmation_required`: enséñale el mensaje y repite con `confirmed: true` solo si acepta. Nunca te lo concedas tú.
- Ver sus fotos: si contesta `photo_private`, el permiso lo da ella en la pantalla.
- Arrancar, calentar o mover cualquier máquina real, incluida la impresora. Lo confirma la persona en ese momento, cada vez.
- Cambiar algo que no pidió: material, juntas u orden de armado. Propónlo primero, con una nota.

Consultar, seleccionar, simular y analizar no necesita permiso: no cambia el proyecto.

## Al contar resultados

- «Terminado» es que hace lo que se pidió, probado en marcha. Si solo comprobaste la forma, di eso.
- Da el dato, su unidad y las condiciones: «12,4 MPa con 100 N en la punta, malla normal».
- Si trae `draft: true`, di que es aproximado y ofrece repetirlo sin borrador.
- Nunca digas que una pieza es segura, que cumple una norma o que no fallará. Di qué se simuló, qué no, y qué prueba física lo confirmaría.
- Si algo falló o no lo comprobaste, dilo.
