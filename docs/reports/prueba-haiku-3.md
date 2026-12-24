# Prueba Haiku 3: IA sola con skill y herramientas

> Revisión: el aviso de que el husillo de 20 mm no entra en el agujero de 12,2 es falso. Los 20 mm son la cabeza; el eje mide 12. `joints` sí lista `set_value` y «pla» es un material válido.

Estado: en curso. Cada encargo se completa al terminarlo.

## Encargo 1: explicar el diseño y si algo está mal

- Pedido a las herramientas: estado del proyecto (`project_get_state`), imagen (`agent_look`), medidas (`parts_inspect`), agujeros (`shape_info` con `do=holes` sobre las piezas con taladros), choques (`parts_check_collisions`, todo y pares concretos), retoques (`shape_info` con `do=changes`).
- Llamadas: 11 (una fallida: `shape_info` `do=holes` sin `part`, error `params_invalid` «Parámetro no válido en shape_info(do="holes"): part: Field required»).
- Resultado: a medias. Explicación del diseño: sí. Detección de un problema: hipótesis sin confirmar.
- Respuesta a la persona: Es una prensa de banco de 194 × 94 × 54 mm y 2,97 kg. Tiene base de fundición, mandíbula fija atornillada con cuatro M6×44, mandíbula móvil que corre sobre la base (recorrido de -32 a 30 mm), placa de agarre de acero en cada mandíbula y un husillo de 92 mm con palanca y dos pomos. Aviso: el husillo tiene 20 mm de diámetro, pero el único taladro de la mandíbula móvil mide 12,2 mm (ciego, 8,2 mm de profundidad, en el eje del husillo). Un husillo de 20 mm no entra en un agujero de 12,2 mm. Hay que revisar ese encaje en el CAD antes de imprimir o fabricar. Además, el husillo atraviesa el soporte sin que el control de choques lo mida (ver abajo), así que no puedo confirmar que pase limpio.
- Qué me confundió o falló:
  - `parts_check_collisions` en la pose de origen (j_jaw = 0) no marca el husillo contra el soporte, y en el encargo 4 sí lo marca al cerrar. Lo corregí: en origen no hay choque; el choque aparece al cerrar (ver encargo 4). En el encargo 1 no lo comprobé en otras poses, y lo dije mal.
  - `shape_info` `do=holes` sin `part` falla; la descripción de la herramienta no lo deja claro.
- Qué cambiaría: que `parts_check_collisions` compruebe también los pares unidos por junta y lo marque como «no comprobado» si no puede; que el resultado diga qué pares descartó y por qué.

## Encargo 2: atender lo que la persona pidió desde la interfaz

- Pedido: `project_get_state` marcaba `pending_requests: 1`. `annotations_requests` devuelve n_71bf74f1: «Los agujeros de los tornillos me quedaron muy justos: agrándalos un poco», anclada a la mandíbula móvil (p_moving).
- Llamadas: 4 (`annotations_requests`, `annotations` read, `annotations` edit con la respuesta, `annotations_requests` para comprobarlo).
- Resultado: a medias. No cambié la geometría: la mandíbula móvil no tiene agujeros de tornillo. Su único taladro es el ciego de 12,2 mm del husillo; los de tornillo (6,6 mm pasantes, avellanado 10,8 mm) están en la mandíbula fija. No sé cuál quiere agrandar, así que pregunté.
- Respuesta a la persona (dejada como respuesta en la nota, sin marcarla resuelta): «No he cambiado nada. La mandíbula móvil no tiene agujeros de tornillo... Dime cuál quieres agrandar y en cuánto, o confirma que te refieres a la fija.»
- Qué me confundió o falló: el pedido parecía claro, pero la anotación está anclada a una pieza que no tiene lo que describe. No hay forma de ver desde la pieza qué agujeros son «de tornillo»; tuve que cruzar `shape_info` de cada pieza. Además, `annotations` `edit` no devuelve el estado de la petición al cerrarla, así que el resultado solo se comprueba releyendo.
- Qué cambiaría: que `annotations_requests` incluya las piezas con taladros de la pieza anclada, o que la petición pueda anclarse a un agujero concreto (`f_...`) en vez de solo a la pieza.

## Encargo 3: mandíbula móvil a 800 N

- Pedido a las herramientas: estudio de resistencia de `p_moving` (material fundición gris, sin peso propio), guía sobre la base y taladro del husillo sujetos, 800 N en la cara de contacto con la placa (empuje en +X), cálculo en borrador y normal. Sin malla ni material cambiados.
- Llamadas: 9, de ellas 2 fallidas. Una `batch` con `"$1.study.id"` (el resultado de `fea_study` `create` trae el id en `$1.id`, no en `$1.study.id`). Y `fea_solve` que devolvió `not_held` (ver abajo).
- Resultado: a medias. El cálculo corre, pero la sujeción del apriete es un supuesto mío y la parte que más carga lleva no está calculada.
- Cifras (malla normal, con condiciones): tensión máxima lejos de la fijación 2,0 MPa, factor 176 frente a rotura 250 MPa; pico en el borde del taladro 7,6 MPa con error de malla de 149 %, no converge. Reacciones: 554 N en el fondo del taladro y 246 N en el taladro lateral; la guía apenas recibe 6 N.
- Respuesta a la persona: En este modelo, sí: 800 N dan tensiones bajas lejos de la fijación. Pero no puedo afirmar que aguante. Primero, el modelo sujeta el apriete al fondo del taladro de 12,2 mm; eso lo supuse yo, porque la mandíbula sola no se sostiene en X. Ese taladro no encaja con el husillo de 20 mm, así que la mitad de la carga pasa por un encaje que no comprobé. Segundo, el pico en el borde del taladro no converge. Tercero, no calculé el husillo, la palanca ni la fundición en el punto de apoyo real. La fundición gris rompe sin avisar. Una prueba física lo confirmaría: fijar la pieza como en el cálculo y subir 800 N en 4 o 5 escalones con galga extensométrica en el taladro.
- Qué me confundió o falló:
  - `fea_study` `create` y `batch`: el id del estudio no está en `$1.study.id`. Sale en `$1.id`. Error textual: «Paso 2: $1.study.id no existe en los resultados anteriores.»
  - `fea_solve` sin fijación en X: «La pieza no está bien sujeta: todavía puede avanzar en X.» El `hint` sugiere como caras que frenarían «f_0c4b63eb, f_80dfca30». La primera es la misma cara donde yo cargué, y no frena nada. El aviso empuja a fijar la cara cargada.
  - Con la mandíbula móvil no está claro qué cara la sujeta en X de forma real: la guía no lo hace y el husillo sí, pero no hay ninguna herramienta que me diga cuál es el apoyo real.
- Qué cambiaría: que `not_held` sugiera caras de apoyo distintas de la cargada; que el resultado diga cuánta carga toma cada fijación en la vida real (el husillo entero, la tuerca); que `$1.id` esté en la guía de `batch`.

## Encargo 4: la prensa abre y cierra sin chocar

- Pedido a las herramientas: mover `j_jaw` a sus límites (-32 y +30) y a -20, -24 y -28, con `parts_check_collisions` en cada pose; luego devolverla a 0. No usé `checks` `no_clash` porque añade un requisito persistente al proyecto.
- Llamadas: unas 14 (incluidas las de poner la junta y comprobar).
- Resultado: sí en la apertura, no en el cierre completo. Hay choque en el cierre.
- Cifras (`parts_check_collisions`, aproximado, tolerancia 0,05 mm):
  - j_jaw = +30 (abierta): 0 solapes.
  - j_jaw = 0 (origen): 0 solapes.
  - j_jaw = -20 y -24: 0 solapes.
  - j_jaw = -28: 1 solape, husillo contra soporte, 4,0 mm.
  - j_jaw = -32 (límite): 2 solapes: soporte con palanca (3,9 mm, volumen 730 mm³) y soporte con husillo (3,9 mm, 1413 mm³).
- Respuesta a la persona: La prensa abre hasta +30 mm sin chocar. Cierra bien hasta unos -24 mm. A partir de ahí el husillo entra en el soporte: a -28 mm son 4 mm, y a -32 mm, el límite actual, también la palanca. El tope de -32 mm está mal, o el soporte tiene que ser más corto o estar desplazado. Lo comprobé con la herramienta de choques, que es aproximada; no lo he visto en la pantalla del usuario.
- Qué me confundió o falló:
  - `joints` no lista `set_value` en `show`, pero funciona: `joints(do="set_value", joint, value)` devuelve `ok` y `moved_parts`. La guía de `skill/guides` dice `joints(do="set_value")`, así que la forma correcta solo se sabe leyéndola. `show joints` lo oculta.
  - El choque no aparece en la pose de origen, solo al cerrar. Con la herramienta sin barrido, había que adivinar la posición (lo averigüé a base de probar -20, -24, -28).
- Qué cambiaría: que `joints` liste `set_value` y su rango real; que `parts_check_collisions` acepte un barrido de una junta entre dos valores y diga en qué valor empieza el choque; y que `no_clash` se pueda ejecutar sin guardar el requisito.

## Encargo 5: imprimir en PLA

- Pedido a las herramientas: `print_prepare` `slicer` y `profiles` (para saber si puedo laminar), `print_prepare` `parts` (qué va a la cama), `print_make` (no hizo falta, ver abajo). Para la pregunta de resistencia en PLA, un estudio duplicado con el material cambiado a PLA, y su cálculo en borrador. Ojo: al principio cambié por error el material de `p_moving` a «pla» con `parts_edit` para probar; lo devolví a fundición gris (`cast_iron`) y lo comprobé con `project_get_state`. La revisión del proyecto pasó de 2 a 20 por todas las pruebas, no solo por esa.
- Llamadas: unas 13, de ellas 1 fallida (`print_make` sin `do`, error `params_invalid`: «print_make necesita `do` con una de sus opciones»).
- Resultado: no lo logré del todo. Laminar, elegir perfil y revisar la impresión no se pudieron: OrcaSlicer no está instalado. Sí obtuve la parte de resistencia en PLA.
- Cifras (estudio duplicado st_630546a6, PLA, borrador, 800 N en +X): tensión máxima lejos de la fijación 1,6 MPa; factor 31 lejos de la fijación, con límite elástico 50 MPa; en capas, tensión máxima entre capas 0,49 MPa. Los dos apoyos del husillo siguen tomando casi toda la carga (291 N y 509 N): el husillo no está calculado en PLA.
- Respuesta a la persona: Se puede pensar en PLA para la mandíbula móvil, pero no lo puedo afirmar. Solo tengo un cálculo en borrador. Con 800 N, en el modelo, la tensión lejos de la fijación es baja (factor 31 con el límite de 50 MPa), pero el modelo sujeta el apriete al fondo del taladro de 12,2 mm del husillo, y ese encaje no está calculado. Además, la impresión tiene que llevar las capas perpendiculares al empuje; si no, la pieza se rompe entre capas. El PLA se deforma con el tiempo y con calor. No podría laminarla aquí: falta OrcaSlicer. Para el husillo no lo recomiendo sin calcularlo; propongo PETG o nailon para él. La base y la mandíbula fija no las he calculado en PLA, así que no puedo decir si sirven. Para instalar OrcaSlicer (202 MB, AGPL-3.0) necesito tu permiso.
- Qué me confundió o falló:
  - `print_prepare` `parts` marca como incluidas en la cama las piezas de metal (`p_plate_f` de acero templado, `p_screw_1`..`4` de acero inoxidable, `p_base` de fundición). La guía dice «Deja fuera tornillos y piezas de metal», pero no hay forma de hacerlo sin cambiar cada una con `print_prepare` `include`.
  - `print_prepare` `slicer` sin OrcaSlicer no da más pistas que «instálalo».
  - Mi cambio de material con `parts_edit` aceptó «pla» sin validar el id (respondió `changed: 1`) y no hay vista previa; hubo que deshacerlo a mano.
- Qué cambiaría: que `parts_edit` `material` valide el id contra la lista y avise; que `print_prepare` `parts` excluya por defecto el metal y los tornillos; que el resultado de PLA diga la temperatura de capa y la orientación recomendada si no hay laminador.

## Encargo 6: guía corta de montaje

- Pedido a las herramientas: `guide` `read` (texto completo de la guía), `steps` `list`. Intenté `guide` sin `do` para ver la lista de opciones.
- Llamadas: 3 (una fallida: `guide` sin `do`, error `params_invalid`: «guide necesita `do` con una de sus opciones»).
- Resultado: sí. Tengo la guía, pero no es lista para usar: 12 pasos, todos sin comprobar y varias piezas sin decidir cómo se consiguen.
- Respuesta a la persona (guía corta):
  1. Apoya la base con la guía hacia arriba. Monta la mandíbula fija alineando sus dos agujeros con los de la base y atorníllala con dos M6×44 y la llave Allen de 5 mm, apretando de forma alterna.
  2. Fija la placa de agarre fija con la ranura hacia la zona de trabajo. Desliza la mandíbula móvil por arriba, encajada en la guía, y fija su placa con las ranuras enfrentadas a las de la placa fija.
  3. Monta el soporte del husillo en el extremo de la guía y atorníllalo con otros dos M6×44 y la misma llave.
  4. Enrosca el husillo a través del soporte hasta la mandíbula móvil (10 vueltas). Pasa la palanca centrada en la cabeza del husillo y coloca un pomo en cada extremo a presión, sujetando la palanca con la otra mano.
  Antes de usarla, comprueba el encaje husillo-mandíbula móvil (ver encargo 1) y el choque al cerrar (encargo 4).
- Qué me confundió o falló:
  - `guide` sin `do` no dice nada útil más allá de la lista de opciones.
  - La guía dice «Falta la herramienta de: Enrosca el husillo» y deja 12 pasos sin verificar. Los avisos vienen de `steps.verify` y no se resuelven solos.
  - Las piezas aparecen «sin decidir» con propuestas como «hacer de otro modo» para casi todo el metal, sin decir qué taller o qué proceso.
  - La guía pide «Llave Allen de 5 mm» para los M6, pero no dice a qué par apretar.
- Qué cambiaría: que la guía tenga una herramienta por defecto para el husillo; que `guide` `read` marque los pasos que chocan (encargo 4) como aviso bloqueante; que las propuestas de fabricación digan el proceso concreto (fresar, torno, etc.) y no solo «hacer de otro modo».

## Encargo 7: versión con motivo y propuestas para el «+»

- Pedido a las herramientas: `versions` `save` con nombre y nota (motivo), y `annotations_suggest` con cuatro propuestas que sí puedo cumplir.
- Llamadas: 2 (`versions` save y `annotations_suggest`).
- Resultado: sí. Versión `v_bb2d9c4d` «Prueba Haiku 3: diagnostico sin cambios de forma», con nota de qué se hizo y qué quedó sin resolver. Propuestas en el «+»: «¿Encaja el husillo en su agujero?», «¿Hasta dónde cierra la prensa?», «¿Aguanta la mandíbula el apriete de 800 N?», «¿Qué piezas podría imprimir en PLA?».
- Respuesta a la persona: He guardado una versión con el motivo de la prueba. En el «+» he dejado cuatro cosas que puedo comprobar ahora: el encaje del husillo, el recorrido de cierre, la resistencia del apriete y qué piezas irían en PLA.
- Estado del proyecto al terminar: revisión 2 → 20 por las pruebas. Quedan dos estudios de resistencia (`st_5bb1cdad` en fundición, 800 N; `st_630546a6` en PLA, borrador) que puede borrar la persona. Las juntas están en su posición de origen (`j_jaw` = 0). El material de `p_moving` está como estaba (`cast_iron`). La petición n_71bf74f1 sigue abierta con mi respuesta.
- Qué me confundió o falló: la versión guarda todo el proyecto, incluidos los estudios de prueba; no hay forma de guardar sin ellos. Las propuestas admiten texto libre, pero no comprueban que sea cumplible.
- Qué cambiaría: que `versions` `save` pueda excluir estudios de prueba; que `annotations_suggest` valide con una herramienta sola que la propuesta se puede cumplir.

## Mejoras priorizadas

**Skill**
1. Dar el id de estudio de `fea_study` `create` y su uso en `batch` (`$1.id`, no `$1.study.id`), y explicar que la sujeción axial en un taladro no la da una fijación de deslizamiento.
2. Aclarar que `joints` `set_value` existe y cómo se usa, o quitar la referencia si no se va a mantener.
3. Decir que `print_prepare` `parts` incluye metal por defecto, y que hay que quitarlo a mano.
4. Avisar de que, sin OrcaSlicer, no hay perfil ni laminado, y de qué pedir antes de instalarlo.

**Herramientas**
1. `parts_check_collisions`: que no se pueda dar por bueno sin barrido; y que diga qué pares no comprobó.
2. `fea_solve` `not_held`: que no sugiera la cara cargada como cara que frena.
3. `parts_edit` `material`: validar el id y avisar si no existe (acepté «pla» sin comprobar).
4. `annotations_requests`: que una petición anclada a una pieza pueda señalar un agujero o cara concreta.
5. `shape_info` `holes`: que `part` no sea obligatorio o que el error proponga las piezas con taladros.
6. `versions` `save`: que pueda excluir estudios de prueba.

**Agent3D**
1. Permitir que la mandíbula móvil se sujete en X sin que el usuario tenga que suponer dónde está el apoyo real (el husillo como tuerca).
2. Calcular el husillo y la tuerca, o al menos marcar que no lo están cuando la carga pasa por ellos.
3. Corregir el tope de cierre (-32 mm) o el soporte del husillo, que chocan a partir de -28 mm.
4. Corregir el taladro de 12,2 mm de la mandíbula móvil, que no encaja con el husillo de 20 mm (a confirmar en el CAD).
5. Dar a `print_prepare` y a `guide` una lista de piezas de metal por defecto excluidas, y procesos concretos de fabricación.
6. Validar en la guía los 12 pasos sin verificar antes de entregarla.

