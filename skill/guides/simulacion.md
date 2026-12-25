# Juntas y simulación de movimiento

**Cuándo:** algo gira, desliza o cae, y quieres saber hasta dónde llega, qué fuerza hace o si choca al moverse.

## Pasos
1. `joints(do="list")`. Si faltan, `joints(do="suggest")` propone a partir de la geometría o `joints(do="import")` lee un URDF o un JSON. Si hay muchos tornillos con su propia bisagra, `joints(do="fix_hardware")` los fija sin cambiar el mecanismo. Si no, `joints(do="create")` indicando `face` (el agujero o eje real): es más fiable que escribir origen y eje.
2. Da `limits` a lo que tenga tope. **El valor 0 es la posición de montaje.**
3. Une la base al suelo: junta `fixed` sin `parent`, o `anchors` solo para esa simulación. Si no, se cae.
4. `joints(do="set_value")` recorre el movimiento sin física: mira si es el que esperabas y vuelve con `joints(do="reset")`.
5. `parts_edit(do="material")` en todo: sin masa no hay física que valga.
6. `motion_simulate`. Con `draft: true` para probar y sin él para el dato que vas a contar. Mueve con `targets` (posición, velocidad o par). La primera vez tarda más porque calcula las formas de choque. Para elegir motores no hace falta simular: `joints(do="hold", loads=[…])` da el par que pide cada junta para sostenerse y su margen en la peor postura.
7. `motion_results(do="series")` para una curva y `motion_results(do="playback")` para enseñársela al usuario.
8. Simula hasta **los dos** límites: pueden estar mal puestos y que otra pieza, o la mesa, frene antes.

**¿Choca en cierta posición?** No hace falta simular: `joints(do="set_value")` con el valor, `parts_check_collisions` y `joints(do="reset")`.

## En vivo
Para probar qué pasa si alguien aprieta, empuja o tira, sin escribir la simulación entera:
1. `motion_live(do="start")` con `anchors` para la base. La persona lo ve en su ventana y puede agarrar piezas a la vez que tú.
2. `motion_live(do="drive")` lleva una junta con esfuerzo limitado y la mantiene: así se aprieta una mordaza. `saturated` quiere decir que empuja al máximo contra algo.
3. `motion_live(do="pull")` tira de una pieza. Con `at_limit` la mano no pudo más; mira `moved_mm` para saber si cedió.
4. `motion_live(do="apply")` deja las piezas así, o `motion_live(do="control")` con `stop` las devuelve.

Lo que salga depende del rozamiento supuesto. Sirve para decidir; la cifra que vayas a contar, sácala de `motion_simulate`.

**¿Abre, cierra o gira sin chocar?** `parts_check_collisions` con `travel: true`: una llamada recorre todas las juntas de tope a tope y dice desde qué valor choca, sin mover ni guardar nada. No pruebes posiciones a mano. Si es algo que el diseño debe cumplir siempre, apúntalo como requisito `no_clash` ([requisitos](requisitos.md)).

## Errores comunes
- **Llamar «fuerza de apriete»** a lo que cuesta mover la junta en vacío. Para saber cuánto aprieta, tiene que haber algo entre medias.
- **Un avance no mueve solo su tornillo:** si el diseño no dice el paso de la rosca, el giro y el avance son independientes. No lo inventes.
- **Todo se cae o sale volando:** falta anclar la base, o hay piezas metidas unas en otras al empezar.
- **Leer solo el valor final:** mira también `peak_force_N`, `stopped_by`, `contacts` y los avisos.
- **Dar por buena una simulación con `stale: true`** (el diseño cambió) o `stable: false`.
- **Pasar por alto `passed_through`:** entre piezas unidas por una junta (un eje en su agujero) no se calcula el choque, así que pueden atravesarse y seguir. Si sale una pareja ahí, el recorrido real acaba en `first_s` y las fuerzas posteriores no valen.
- **Suponer que un motor llega a lo que le pides:** una velocidad puede quedarse corta por el rozamiento. Lo dice un aviso; compara también `end` con lo esperado.
- **Confundir las dos fuerzas:** `peak_motor` es el esfuerzo del motor para mover la junta (accionamiento); `peak_force_N` es lo que la unión soporta en todas las direcciones, peso incluido.
- **Fiarse del pico de un golpe:** entre cuerpos rígidos depende mucho del cálculo. Vale para comparar, no como cifra.

## Comprobar
En reposo, la fuerza contra el suelo es el peso (`parts_inspect` × 9,81). El recorrido queda dentro de `limits` y la vista en `agent_look` coincide con los números. Es una estimación con piezas que no se deforman: dilo.
