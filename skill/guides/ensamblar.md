# Ensamblar piezas

**Cuándo:** hay que colocar piezas unas respecto a otras. Si el STEP ya viene montado, no muevas nada: ve a [simulación](simulacion.md) o [armado](armado.md).

## Pasos
1. `project_history(do="checkpoint")`.
2. `project_get_state` con `parts: [...]` y `faces: true`, o `measure(do="entities")`, para ver las caras: tipo, eje, radio y normal.
3. `parts_place(do="snap_preview")` y, si convence, `parts_place(do="snap")`. Para un tornillo: primero su cilindro con el del agujero, después la cara de apoyo de la cabeza.
4. `parts_place(do="move")` solo para desplazamientos con número conocido.
5. `parts_check_collisions`. Cuando esté bien, `parts_place(do="set_home")`: esa posición es el **montaje**, de la que parten la explosión, los pasos y el cero de las juntas.
6. `groups(do="create")` si ayuda a encontrar las piezas. Un grupo solo organiza.

## Errores comunes
- **Mover un mecanismo con `parts_place(do="move")`:** rompe la junta. Usa `joints(do="set_value")`.
- **Olvidar `along`** con lo que la pieza ya lleva montado.
- **Leer `diameters.difference` al revés:** positivo es holgura si el destino es un agujero.
- **Tomar por fallo un ajuste buscado:** un rodamiento a presión se cruza un poco. Mira `depth` y pregunta.
- `parts_place(do="reset")` devuelve al montaje guardado, no a «como estaba hace un momento»: para eso está `project_history(do="undo")`.

## Comprobar
Sin pares `overlap` inesperados y `agent_look` desde dos vistas. Las holguras, con `measure(do="take")`, nunca a ojo.
