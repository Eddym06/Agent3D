# Paneles a medida

**Cuándo:** el usuario va a repetir el mismo ajuste muchas veces, o quiere vigilar unas cifras. Para un cambio suelto, hazlo tú.

## Pasos
1. Prueba antes a mano el comando que pondrás en cada control y la consulta de cada cifra, y mira su resultado.
2. `panels_create` con pocos elementos: tres o cuatro. Tipos: `slider`, `number`, `switch`, `choice`, `button`, `reading` y `text`.
3. En `command` y `source.command` va el nombre con punto (`joints.set_value`), no el de la herramienta (`joints_set_value`).
4. `params` son los valores fijos y `slot` el camino donde entra el valor: `value`, o `translate.2` para el tercer número de una lista ya escrita en `params`.
5. `source.path` lleva a la cifra: `joints.id=j_jaw.value` busca en la lista `joints` el elemento cuyo `id` es `j_jaw`.
6. Para enseñar una medida, guárdala antes con `measure_add` y léela con `measure.list` y `measures.id=m_1a2b3c4d.value`.
7. `benches`: solo los bancos donde sirva.
8. Lee `readings` en la respuesta. Si algo trae `error`, corrígelo con `panels_update`.

## Errores comunes
- **Un control sin `source`** no sabe cuánto vale ahora.
- **Comandos no admitidos:** cálculos largos, borrados con permiso, archivos. El error `panel_command` lo dice.
- **Límites del deslizador distintos de los de la junta:** cópialos de `joints_list`, o pon menos si otra pieza frena antes.

## Comprobar
`panels_set` con un valor y mira que cambie lo que debe; `project_undo` después. `panels_read` da las cifras al día.
