# Importar un diseño

**Cuándo:** llega un STEP, un STL, un 3MF o un .a3d. Prefiere siempre el STEP: trae piezas con nombre, jerarquía y superficies exactas.

## Pasos
1. `project_list_files` da la ruta. Si el archivo está en el equipo del usuario, que lo arrastre a la ventana, o súbelo ([integración](../references/integracion.md)).
2. Según `kind`:
   - `project`: `project_open`.
   - `step`: `import_step`. Con `manifest` pasas el JSON de materiales, juntas y pasos. `mode: "merge"` lo añade al proyecto abierto; sin eso abre uno nuevo. Si es **otra versión del diseño abierto**, `mode: "revise"` (abajo).
   - `mesh`: primero `import_mesh_info`. Un STL no dice su unidad: con `sure: false` pregunta cuánto mide la pieza de verdad. Después `import_mesh` con `unit`. Queda al lado del conjunto; `position` o `place` lo cambian.
3. Lee `warnings` enteros y cuéntalos: piezas sin nombre, sin sólido, abiertas o que el JSON pedía y no están.
4. `parts_set_material` en lo que no lo traiga. Si lo supones tú, dilo.
5. Si flota o está hundido, `parts_drop_to_plane`. Guarda con `project_save`.

## Actualizar con otra versión
`import_step` con `mode: "revise"` cambia formas y posiciones, y conserva ids, materiales, juntas, pasos, estudios y comentarios. Guarda antes con `versions_save`. Después lee `revision`:
- `missing`: ya no vienen en el archivo y siguen en el proyecto. Pregunta si se borran; `drop_missing: true` lo hace.
- `suspect_joints`: el eje ya no cae en su agujero. Corrige con `joints_update`.
- `faces_lost`: cargas, medidas o notas que apuntaban a una cara que ya no está. Vuelve a ponerlas.
- `retouches_pending`: piezas con retoques que cambiaron en el archivo. Mira [retoques](retoques.md).
- Repite `checks_run`, y los estudios de las piezas en `updated`.

## Errores comunes
- **Tamaño absurdo:** 25,4 veces mayor o menor es pulgada contra milímetro; 1000 veces, metros.
- **Esperar masa de una malla abierta** o medidas exactas de un STL: sus caras son deducidas.
- **Reimportar sin `mode: "revise"`:** abre un proyecto nuevo y se pierde lo decidido.
- **Que el CAD cambie los nombres:** las piezas se emparejan por nombre. Si salen como `missing` y `added` a la vez, es eso: deshaz y pide el STEP con los nombres de siempre.
- **Usar `discard: true`** para quitarte de encima `unsaved_changes`: solo si el usuario acepta perderlos.

## Comprobar
`project_get_state` tiene las piezas esperadas, `parts_inspect` da el tamaño y la masa que cuadran con lo que dice el usuario, y `agent_look` lo enseña bien.
