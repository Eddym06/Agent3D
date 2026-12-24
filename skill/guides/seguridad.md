# Revisar riesgos y geometría

**Cuándo:** antes de fabricar, al cambiar algo que se mueve o carga peso, y siempre que haya niños, comida, calor o personas encima o debajo. Ninguna revisión declara un diseño seguro: tú tampoco.

## Riesgos para las personas
1. Pregunta cómo se usará y guárdalo con `safety(do="set_context")`. Escribe lo que te digan; lo que no se sabe queda sin responder.
2. `safety(do="review")`. Cada riesgo trae por qué (`why`), en qué se basa (`basis`), qué falta por saber (`unknown`), qué prueba física haría falta (`test`) y qué hacer (`action`).
3. No mira qué pasa si otra pieza o la mesa frena el movimiento antes del límite: simúlalo.
4. Cuenta primero los `high`, con su prueba. Cuenta también `not_checked`.
5. Propón arreglos. Cuando el usuario decida, `safety(do="note")` con lo que **él** hizo o dijo.

## Geometría antes de fabricar
1. `verify(do="run")`, con `min_clearance` y `min_wall` si el proceso los pide.
2. Recorre `findings`: `interference` (se cruzan), `clearance` (hueco que se cerrará), `thin_wall` (pared fina).
3. Corrige en el CAD, o `verify(do="accept")` con el motivo si es a propósito. Repite.

## Errores comunes
- **«No salió nada, así que es seguro.»** Di qué se miró, con qué límites y qué no se miró.
- **Vaciar la lista** aceptando o anotando sin que el usuario haya decidido.
- **Olvidar que `verify(do="run")` mira la postura actual.** El recorrido se mira con [simulación](simulacion.md).
- **Usar un informe con `stale: true`:** el diseño cambió. Repite.
- **Arrancar una máquina, un motor o una impresora** sin que una persona lo confirme delante de ella.

## Comprobar
`safety(do="report")` y `verify(do="report")` sin `stale`, y cada riesgo grave con una decisión del usuario o a la vista.
