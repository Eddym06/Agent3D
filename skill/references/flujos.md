# Flujos de trabajo

Los nombres `p_…` y `f_…` son ejemplos: usa los que devuelva `project_get_state`.

## Importar un diseño
1. `project_list_files` para encontrar el STEP (o súbelo; ver [integracion.md](integracion.md)).
2. `import_step`. Si trae JSON de materiales y juntas, pásalo también. Es un trabajo: espera con `jobs_wait`.
3. Lee los avisos del resultado y cuéntalos: piezas sin nombre, sin sólido o con material supuesto.
4. `project_get_state` y `agent_look`. ¿Están todas las piezas, con el tamaño esperado? Un ensamble 25,4 veces mayor o menor delata pulgadas confundidas con milímetros.
5. `project_save`.

## Revisar con el usuario
1. `view_select` lo que vas a comentar y `agent_look` para comprobar que se ve.
2. `annotations_add` sobre la pieza o cara exacta, con el problema y qué propones.
3. Resume en el chat y deja las notas para que las recorra a su ritmo.

## Imprimir
1. Pregunta la impresora si no la sabes. `print_profiles` da los nombres exactos.
2. `print_orient` coloca las piezas en su mejor postura.
3. `print_check` con el material real. Trata primero los avisos `high`.
4. `print_slicer` dice si OrcaSlicer está. Si falta, pide permiso para instalarlo.
5. `print_slice`. Da tiempo, gramos, si lleva soportes y cuántas placas.
6. Entrega el archivo e indica impresora, perfil y filamento usados.

## Mejorar un diseño
1. **Define qué es mejor** con un número: menos de 100 g, sin soportes, cabe en 180 mm.
2. Mide el punto de partida y `project_checkpoint`.
3. Cambia **una** cosa cada vez: orientación, material o forma. La forma se cambia en el CAD y se vuelve a importar.
4. Repite la misma medición con las mismas condiciones y compara en una tabla corta.
5. Si empeora, `project_restore`. Para cuando se cumpla el objetivo o tras tres intentos sin avance, y explica qué lo limita.
