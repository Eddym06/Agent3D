# Juntas y simulación de movimiento

**Cuándo:** algo gira, desliza o cae, y quieres saber hasta dónde llega, qué fuerza hace o si choca al moverse.

## Pasos
1. `joints_list`. Si faltan, `joints_suggest` propone a partir de la geometría o `joints_import` lee un URDF o un JSON. Si no, `joints_create` indicando `face` (el agujero o eje real): es más fiable que escribir origen y eje.
2. Da `limits` a lo que tenga tope. **El valor 0 es la posición de montaje.**
3. Une la base al suelo: junta `fixed` sin `parent`, o `anchors` solo para esa simulación. Si no, se cae.
4. `joints_set_value` recorre el movimiento sin física: mira si es el que esperabas y vuelve con `joints_reset`.
5. `parts_set_material` en todo: sin masa no hay física que valga.
6. `motion_simulate`. Con `draft: true` para probar y sin él para el dato que vas a contar. Mueve con `targets` (posición, velocidad o par). La primera vez tarda más porque calcula las formas de choque.
7. `motion_get_series` para una curva y `motion_playback` para enseñársela al usuario.
8. Simula hasta **los dos** límites: pueden estar mal puestos y que otra pieza, o la mesa, frene antes.

## Errores comunes
- **Llamar «fuerza de apriete»** a lo que cuesta mover la junta en vacío. Para saber cuánto aprieta, tiene que haber algo entre medias.
- **Un avance no mueve solo su tornillo:** si el diseño no dice el paso de la rosca, el giro y el avance son independientes. No lo inventes.
- **Todo se cae o sale volando:** falta anclar la base, o hay piezas metidas unas en otras al empezar.
- **Leer solo el valor final:** mira también `peak_force_N`, `stopped_by`, `contacts` y los avisos.
- **Dar por buena una simulación con `stale: true`** (el diseño cambió) o `stable: false`.
- **Fiarse del pico de un golpe:** entre cuerpos rígidos depende mucho del cálculo. Vale para comparar, no como cifra.

## Comprobar
En reposo, la fuerza contra el suelo es el peso (`parts_inspect` × 9,81). El recorrido queda dentro de `limits` y la vista en `agent_look` coincide con los números. Es una estimación con piezas que no se deforman: dilo.
