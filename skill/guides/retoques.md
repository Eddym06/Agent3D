# Retocar una pieza STEP

**Cuándo:** hace falta un cambio pequeño en una pieza ya diseñada: un agujero más grande para un tornillo, un borde redondeado, 2 mm más de grosor, o partirla para que quepa en la impresora. Para varios cambios a la vez, o para añadir y quitar material, usa una [receta](recetas.md). Si hay que rediseñar, es trabajo del CAD: dilo. Con un STL o 3MF solo valen las recetas y `split`; lo demás responde `brep_missing`.

## Pasos
1. Mira qué motivó el cambio y mide antes (`measure(do="take")`, `parts_check_collisions`, `fits(do="recommend")`): la cifra sale de ahí, no de memoria.
2. Localiza la cara. `shape_info(do="holes")` da los agujeros con su diámetro, hondura, bocas y tramos; `measure(do="entities")`, las caras y aristas. Si la persona ya señaló una, está en la selección de `project_get_state`.
3. Retoca:

   | Quiero | Herramienta |
   |---|---|
   | Agrandar, achicar, mover o tapar un agujero | `shape_edit(do="edit_hole")`. Sin `face` si la pieza solo tiene uno; si hay varios, el error los lista |
   | Un agujero nuevo, también con la cabeza del tornillo alojada | `shape_edit(do="add_hole")` |
   | Redondear o achaflanar | `shape_edit(do="round_edges")` |
   | Más o menos grosor, largo o alto | `shape_edit(do="move_face")` |
   | Partirla en dos, con pasadores | `shape_edit(do="split")` |

   Si dudas o el cambio es grande, pásale `preview: true`: calcula y dice cómo quedaría sin cambiar nada.
4. Lee `warnings`. `equal_parts` son piezas idénticas que no han cambiado: pregunta, o usa `equal: true` si se pidió para todas. `suspect_joints` son juntas que ya no caen en su agujero.
5. Comprueba lo que motivó el cambio con la misma herramienta del paso 1, y míralo con `agent_look`. La persona ve lo nuevo marcado unos segundos y puede comparar antes y ahora en el panel Retocar.
6. Al terminar, `shape_export` escribe un STEP nuevo y `shape_info(do="changes")` da la lista. **Entrega las dos cosas:** el archivo del CAD no ha cambiado, y si nadie lo corrige, la próxima versión vendrá sin los retoques.

## Cuando llega otra versión del STEP
`import_file(do="step")` con `mode: "revise"` conserva la pieza retocada si en el archivo no cambió. Si cambió, entra la nueva y la pieza sale en `retouches_pending`: pregunta si sus retoques siguen haciendo falta y repítelos con `shape_edit(do="reapply")`. Lo que no reconoce con seguridad queda en `skipped`, con el motivo.

## Errores comunes
- **Reutilizar un id de cara.** Cambian con cada retoque. `shape_edit(do="edit_hole")` devuelve en `face` el nuevo; para lo demás, vuelve a pedirlos.
- **Esperar que lo de alrededor se mueva.** Al sacar una cara, las piezas que la tocaban se quedan donde estaban: busca choques.
- **`face_slanted`:** la cara acaba en un borde redondeado o inclinado. No se deja un escalón a medias: con una [receta](recetas.md) puedes quitar el redondeo, mover la cara y volver a redondear.
- **`retouch_failed` con `largest`:** es el mayor radio que sale. Ofrécelo, no lo apliques sin decirlo.
- **Agujero justo para un tornillo:** `screw` hace un paso holgado, no una rosca. Impreso sale algo más estrecho.
- **Seguir usando resultados viejos.** La resistencia, la impresión y los ajustes calculados eran de la forma anterior: repítelos.
- **Dar por buena una pieza partida** que cargue peso: la unión aguanta menos que la pieza entera, y ningún cálculo de aquí simula el pegamento.

## Comprobar
`volume_after_mm3` y `size_after` cambian lo que esperabas, no hay choques nuevos y la persona sabe qué se cambió, en qué pieza y que falta pasarlo al CAD.
