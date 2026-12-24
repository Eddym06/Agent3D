# Prueba Haiku 4: la IA con la skill y las herramientas de Agent3D

> Revisión: el choque es real, pero la causa que se da es dudosa. Según los pasos de armado, el husillo se enrosca en el soporte y llega a la mandíbula, así que es normal que avance con ella: lo que hay que revisar es el tope de −32 mm o el largo del husillo, no la junta. El barrido de las juntas en una llamada ya existe (`travel`); el cliente de prueba no enseñaba su descripción.

Estado: completado (encargos 1 a 7).

## Encargo 1: "Explícame qué es este diseño y si algo está mal."

**Qué pedí a las herramientas:** `project_get_state`, `agent_look`, `parts_inspect`, `parts_check_collisions`, `checks(do="list")`, `shape_info(do="holes", part="p_moving")`, y `annotations(do="read")` para leer el pedido de la persona.

**Llamadas:** unas 15 (incluido un intento fallido de `annotations(do="read")` sin `note`).

**Lo logré:** sí.

**Respuesta a la persona:** Es una prensa de banco de 194 × 94 × 54 mm (14 piezas, 2,97 kg en total según los materiales del proyecto). La base (hierro fundido) lleva una mandíbula fija atornillada con cuatro tornillos M6 y una mandíbula móvil que se desliza sobre la base (carrera de -32 a +30 mm). El husillo gira sobre la mandíbula móvil y pasa por un soporte fijo en el otro extremo; la palanca con dos pomos sirve para girarlo. Cada mandíbula lleva una placa de agarre de acero templado.
Lo que veo mal o incompleto:
- El husillo y la mandíbula móvil no están unidos por rosca: la junta `j_spindle` gira el husillo, pero `j_jaw` es un deslizador independiente sin motor ni acoplamiento. Al girar la palanca, la mandíbula no se mueve. Hay que modelar la rosca o un acoplamiento.
- El agujero de la mandíbula móvil es liso (12,2 mm) y solo tiene 8,2 mm de profundidad; el husillo de 12 mm entra 8 mm. No hay tuerca ni rosca modelada.
- No he encontrado choques entre piezas (`overlaps: 0`). Los contactos de la base con la mandíbula fija y con el soporte son asientos correctos.
- No hay requisitos definidos (`checks` vacío), así que no hay nada que compruebe el diseño todavía.

**Qué me confundió o falló:** `annotations(do="read")` sin `note` devuelve `params_invalid` con "Field required", pero no dice que lo que falta es el `note`; el ejemplo de ayuda sí lo muestra. El mensaje no se entiende a la primera.

**Qué cambiaría:** que el error de parámetro nombre el campo que falta y su tipo, y que `annotations(do="read")` sin argumentos liste las notas abiertas.

## Encargo 2: Atiende lo que la persona haya pedido desde la interfaz

**Pedido:** nota n_30c99368 (autor: persona, sobre «Mandíbula móvil»): «Los agujeros de los tornillos me quedaron muy justos: agrándalos un poco».

**Qué pedí a las herramientas:** `annotations_requests`, `annotations(do="read", note="n_30c99368")`, `shape_info(do="holes", part="p_moving")` y `annotations(do="edit", resolved=false, reply=...)`.

**Llamadas:** 5.

**Lo logré:** a medias. No cambié la geometría: la mandíbula móvil no tiene agujeros de tornillos (solo uno de 12,2 mm para el husillo). Cambiarlo sería adivinar, así que pregunté. Dejé el pedido abierto con una respuesta.

**Respuesta a la persona (en la nota):** «No he tocado nada todavía. La mandíbula móvil solo tiene un agujero (12,2 mm, por donde pasa el husillo). Sus tornillos van a la mandíbula fija y al soporte, no a esta pieza. ¿Te refieres a los agujeros de la mandíbula fija (6,6 mm) o del soporte, o al del husillo? Dímelo y lo agrando.»

**Qué me confundió o falló:** el texto dice «agujeros de los tornillos» en la pieza que no los tiene; la nota está anclada a la pieza sin cara concreta (`anchor.face: null`).

**Qué cambiaría:** que el pedido pueda anclarse a una cara o a un agujero concreto desde la interfaz, para no tener que deducirlo.

## Encargo 3: "¿Aguanta la mandíbula móvil si aprieto fuerte, unos 800 N?"

**Qué pedí a las herramientas:** `fea_install(do="status")` (todo disponible, Gmsh 4.15.0 y CalculiX 2.24, sin descargar nada), `measure(do="entities", part="p_moving")` para elegir caras, `fea_study(do="create")`, dos `set_fixture` (deslizamiento en las caras de la ranura guía y en el fondo del agujero del husillo, como sustituto de la tuerca), `set_load` (800 N empujando sobre la cara de agarre `f_0c4b63eb`), y `fea_solve` en calidad `draft` y luego `normal`.

**Llamadas:** 8.

**Lo logré:** a medias. El cálculo corre y el equilibrio cuadra (reacción de 800 N), pero el resultado no es fiable en el pico ni en la unión con el husillo.

**Resultado (normal, 800 N, fundición GJL-250, malla 36 454 elementos):**
- Tensión lejos de los apoyos: 2,55 MPa (factor 220 frente a 250 MPa de rotura).
- Pico junto al apoyo: 6,8 MPa (factor 33,5). Cambia mucho entre `draft` (5,0 MPa) y `normal` (6,8 MPa): `mesh_error_percent` 144,7.
- Desplazamiento máximo: 0,0006 mm.

**Respuesta a la persona:** En este modelo, la mandíbula móvil aguanta 800 N sin problema: la tensión lejos de los apoyos es de unos 2,6 MPa, frente a unos 250 MPa de rotura de la fundición. Pero no lo doy por seguro: el pico junto a la fijación depende de la malla, el apoyo del husillo es una aproximación (la rosca no está modelada) y el husillo de 12 mm no lo he calculado; probablemente es la pieza más débil. Para confirmarlo haría falta una prueba física con galga extensométrica en el punto de más tensión.

**Qué me confundió o falló:** no hubo errores de herramienta. Me confundió que `fea_study(do="create")` dejara `material: null` (el estudio toma el de la pieza, pero no se ve hasta el cálculo), y que `mesh_error_percent` (144,7) no esté explicado en la respuesta: no sé si indica error de malla o diferencia entre calidades.

**Qué cambiaría:** que `fea_study(do="create")` muestre el material heredado; que `fea_solve` explique `mesh_error_percent`; y una forma de fijar un tornillo o un husillo (con rosca) sin sustituirlo por una cara.

## Encargo 4: "Comprueba que la prensa abre y cierra sin chocar."

**Qué pedí a las herramientas:** `joints(do="list")`, `joints(do="set_value")` de `j_jaw` en -32 (cerrada), 30 (abierta), y en -20, -25, -28 y -30 para localizar dónde empieza el choque; `parts_check_collisions` en cada posición, y `joints(do="reset")` al final para dejar la prensa en su posición de montaje (cero).

**Llamadas:** 11 (una de ellas, un bucle de 4 movimientos con comprobación).

**Lo logré:** sí, con una salvedad: la comprobación es por posiciones sueltas, no un barrido continuo, así que un roce breve entre dos posiciones puede escapárseme. Y `checks` sigue vacío (no añadí el requisito `no_clash` para no cambiar el proyecto).

**Resultado:**
- Abierta (30 mm): 0 solapes.
- -20 mm: 0 solapes.
- -25 mm: solape husillo / soporte, 197 mm³, profundidad 1,0 mm.
- -28 mm: solape husillo / soporte, 786 mm³, 4,0 mm.
- -30 mm: husillo / soporte 1 114 mm³ (6,0 mm) y palanca / soporte 290 mm³ (1,9 mm).
- Cerrada del todo (-32 mm, límite de la junta): mismos choques que a -30.

**Respuesta a la persona:** No, la prensa no cierra sin chocar. Abre bien, pero al cerrar, el collarín de 20 mm del husillo (tramo entre x = 100 y 112 mm en su posición de montaje) choca con el soporte del husillo a partir de unos -24 mm de carrera. A -30 mm también choca la palanca. Hasta -20 mm no hay solapes. La causa de fondo está en el modelo: `j_spindle` une el husillo a la mandíbula móvil (`parent: p_moving`), así que al cerrar la mandíbula arrastra también el husillo y la palanca hacia el soporte. En una prensa real el husillo gira en el soporte sin desplazarse y la mandíbula avanza por la rosca. Hay que cambiar la junta (husillo fijo en el soporte, rosca entre husillo y mandíbula) antes de arreglar el collarín o el recorrido. Es una comprobación aproximada de geometría, no una simulación de movimiento.

**Qué me confundió o falló:** no hubo errores de herramienta. Me costó deducir qué pieza chocaba: el solape solo me dice «Soporte del husillo / Husillo», y tuve que buscar en `measure(do="entities")` el cilindro de 20 mm para ubicar el collarín. Además, mover `j_jaw` no mueve el husillo ni la palanca de forma independiente, así que los resultados se leen mejor con la geometría delante.

**Qué cambiaría:** que `parts_check_collisions` diga qué cara o cilindro choca (no solo las piezas), y que `joints(do="set_value")` pueda hacer un barrido y devuelva el primer valor con choque. Esto evitaría repetir llamadas a mano. Y que `steps(do="verify")` o `checks` (`no_clash`) recorran el movimiento de las juntas: `steps(do="verify")` dio 12 de 12 pasos «ok» y no vio este choque, que sí aparece al mover `j_jaw`.

## Encargo 5: "¿La puedo imprimir en PLA? Dime qué tendría que cambiar."

**Qué pedí a las herramientas:** `print_prepare(do="slicer")` (OrcaSlicer 2.5.4 disponible), `print_prepare(do="parts")`, `print_prepare(do="profiles", search="A1")`, y `print_make(do="check")` con `parts` = base, mandíbula fija, mandíbula móvil y soporte, y `material: "pla"`. No cambié el proyecto (no incluí piezas, no laminé, no envié nada a ninguna impresora).

**Llamadas:** 4 (más 2 de ayuda y la guía `impresion.md`).

**Lo logré:** a medias. Tengo la revisión geométrica en PLA, pero no el laminado ni la resistencia en PLA.

**Resultado:**
- Ninguna de las 14 piezas está lista para imprimir: `print_prepare(do="parts")` deja las 14 fuera (`included: 0`) porque son de fundición, acero, acero inoxidable o latón. La herramienta lo indica en `not_printable_material`.
- Revisión en PLA de las cuatro piezas de fundición:
  - Mandíbula fija: sin voladizos, grosor mínimo 3,7 mm. Bien.
  - Base: 2,4 cm² de voladizo (medio); necesita soportes o girarla.
  - Mandíbula móvil: 8,0 cm² de voladizo (alto), en el techo de la ranura guía y en el agujero del husillo. Hay que girarla o añadir soportes.
  - Soporte del husillo: 1,2 cm² de voladizo (alto) en su agujero.
- Riesgo de warping bajo en todas.

**Respuesta a la persona:** Tal como está, no se puede imprimir: todas las piezas son de metal o fundición, y el filamento no las sustituye. Para hacer una versión en plástico (PLA) habría que:
1. Decidir qué piezas van en plástico. La mandíbula fija se puede imprimir casi tal cual; la base, la móvil y el soporte necesitan orientación o soportes.
2. Reorientar la mandíbula móvil (el techo de la ranura y el agujero del husillo quedan en voladizo) y revisar el agujero del husillo.
3. Comprobar la resistencia en PLA con un estudio nuevo: el cálculo de 800 N que hice es en fundición, y el PLA aguanta menos. Eso no lo he calculado.
Los tornillos, el husillo, la palanca, los pomos y las placas de agarre tendrían que comprarse o fabricarse aparte.

**Qué me confundió o falló:** no hubo errores. El aviso de «no se imprime con filamento» aparece en `print_prepare(do="parts")`, pero la revisión (`print_make(do="check")`) acepta piezas de fundición en PLA sin avisar de que el material cambia: lo tomé como un modelo nuevo en PLA, no como una versión de la pieza.

**Qué cambiaría:** que `print_make(do="check")` con `material` distinto del de la pieza lo diga en la respuesta, y que `print_make(do="explore")` me proponga la orientación de la mandíbula móvil sin tener que pedirla yo.

## Encargo 6: "Déjame una guía corta de cómo se arma."

**Qué pedí a las herramientas:** `steps(do="verify")`, `guide(do="read")` (la guía completa en texto, para ver qué ya dice). No escribí nada en la guía (ni intro ni compras).

**Llamadas:** 2 (más 2 de ayuda).

**Lo logré:** sí, en cuanto a la guía; con una nota: la guía está calculada con los pasos actuales, pero no recoge varias cosas que faltan (abajo).

**Guía corta (la que le daría):**
1. Base: apóyala con la guía hacia arriba.
2. Mandíbula fija: alinea sus dos agujeros con los de la base y atorníllala con dos M6×44 (llave Allen de 5 mm), apretando alterno.
3. Placa de agarre fija: fíjala con las ranuras hacia la zona de trabajo.
4. Mandíbula móvil: entra por arriba, encajada en la guía de la base.
5. Placa de agarre móvil: ranuras enfrentadas a las de la fija.
6. Soporte del husillo: en el extremo de la guía, atornillado con dos M6×44 igual que antes.
7. Husillo: atraviesa el soporte y entra en la mandíbula móvil; gíralo a mano unas diez vueltas.
8. Palanca: céntrala en la cabeza del husillo.
9. Pomos: uno en cada extremo de la palanca, a presión.

**Lo que falta en la guía (y que he visto al revisarla):**
- Las placas de agarre se fijan con «glue» en los pasos 4 y 6, pero no hay adhesivo ni otro sistema de fijación en la lista de materiales.
- El husillo no tiene herramienta (paso 9, «Falta la herramienta»).
- Sin la corrección de la junta del husillo (encargo 4), el paso 9 monta una prensa que choca al cerrarse. La guía no lo dice.
- `steps(do="verify")` da 12 de 12 pasos «ok» y 0 choques; no comprueba el recorrido de las juntas ni el acceso de la llave.

**Qué me confundió o falló:** no hubo errores. Me llamó la atención que la guía (edición 305AC0) diga «sin decidir» para casi todas las piezas: la guía es de la versión actual del proyecto, no de la prensa ya montada.

**Qué cambiaría:** que la guía avise de un paso con fijación sin material asociado («glue» sin adhesivo) y de las juntas con choque al moverse.

## Encargo 7: Guardar una versión con su motivo y proponer qué más probar

**Qué pedí a las herramientas:** `versions(do="save")` con nombre y nota (versión `v_74af17b6`, «Prensa: antes de corregir el husillo»), y `annotations_suggest` con tres propuestas que sí puedo cumplir: cierre sin choques, PLA de la mandíbula móvil y cómo fijar las placas. Restauré la posición de las juntas a cero antes de guardar (`joints(do="reset")`).

**Llamadas:** 2 (más la de reset del encargo 4).

**Lo logré:** sí.

**Respuesta a la persona (en el «+»):** ¿Cierra la prensa sin chocar? · ¿Aguantaría la mandíbula en PLA? · ¿Cómo se fijan las placas?

**Qué me confundió o falló:** nada. No cambié la geometría ni los materiales. La nota de la mandíbula móvil (n_30c99368) sigue abierta con mi pregunta.

## Lista priorizada de mejoras

**Skill**
1. Añadir a `guides/armado.md` y `guides/esfuerzos.md` el paso de comprobar el movimiento: `joints(do="set_value")` en los límites + `parts_check_collisions`. `steps(do="verify")` dio 12/12 «ok» con un choque real al cerrar.
2. En `guides/esfuerzos.md`: cómo leer `mesh_error_percent` y que el pico junto a una fijación no vale como cifra (ya lo dice en parte; falta la comparación entre calidades).
3. En `guides/impresion.md`: que una pieza de fundición revisada en PLA no cambia su material en el proyecto; decirlo antes de dar la revisión por buena.
4. En `guides/armado.md`: revisar adhesivos y herramientas antes de dar la guía.

**Herramientas**
1. `annotations(do="read")` sin `note`: `params_invalid` con «Field required» sin decir qué campo es.
2. `parts_check_collisions`: decir la cara o el cilindro que choca, no solo el par de piezas.
3. `joints(do="set_value")`: barrido que devuelva el primer valor con choque.
4. `steps(do="verify")`: comprobar también el recorrido de las juntas.
5. `fea_study(do="create")`: mostrar el material heredado (ahora `material: null`).
6. `fea_solve`: explicar `mesh_error_percent` (144,7 %).
7. Poder fijar un tornillo o un husillo con rosca sin sustituirlo por una cara.
8. `print_make(do="check")`: avisar si el material no es el de la pieza.

**Agent3D**
1. Modelo: `j_spindle` tiene `parent: p_moving`, así que el husillo y la palanca se mueven con la mandíbula y chocan con el soporte a -24 mm. Hay que fijar el husillo en el soporte y unir la mandíbula por rosca.
2. Modelo: las placas de agarre se pegan («glue») y no hay adhesivo en la lista de materiales; el paso del husillo no tiene herramienta.
3. Pedidos desde la interfaz: el pedido n_30c99368 pide «agujeros de los tornillos» en la mandíbula móvil, que no los tiene. Anclar el pedido a una cara o agujero concreto evitaría la pregunta.
4. `checks` está vacío: sin requisitos (por ejemplo `no_clash` o `strength`), nada vigila el diseño cuando cambia.

## Limpieza y estado

- Juntas en posición de montaje (reset). Proyecto sin cambios de geometría ni materiales.
- Única escritura en el repositorio: este informe. Sin git, sin instalaciones, sin descargas (Gmsh y CalculiX ya estaban instalados).
- Pendiente de la persona: n_30c99368 (agujeros) y la decisión sobre la junta del husillo.
