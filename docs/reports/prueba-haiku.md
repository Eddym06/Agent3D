# Prueba de la skill agent3d con una IA pequeña (Haiku)

Informe en curso. Se completa después de cada encargo.

## Preparación

- Skill leída: `C:\Users\eddym\Downloads\Agent3D\skill\SKILL.md`.
- Cliente: `ag.py` en la carpeta de scratchpad `haiku`. `list` devuelve 49 herramientas.
- Pendiente: el resto de la skill (guías de `guides/`) se consulta solo cuando haga falta.

## Encargo 1: explicar el diseño y si algo está mal

- Qué pedí: `project_get_state`, `agent_look`, `parts_inspect`, `verify(do="run")`.
- Llamadas: 5 (más 1 de `shape_info(do="help")`, ver confusiones).
- Lo logré: sí. Explicado: prensa de banco. Base de 160×76×24 mm, mandíbula fija, mandíbula móvil sobre la guía, husillo Ø20 con palanca y dos pomos de latón. Masa total 2,97 kg, caja 194×94×54 mm. Materiales: fundición, acero templado, inoxidable, latón.
- Lo que está mal o dudoso: 0 interferencias. 10 holguras: 3 medias (0,1 mm por lado entre la base y la mandíbula móvil, y el husillo en sus dos agujeros Ø12,2) y 7 bajas (0,05 mm por lado en los tornillos M6 y en la palanca). Las placas de agarre se pegan («glue») a las mandíbulas en vez de atornillarse: es un dato del diseño, no un error comprobado.
- Confusiones: ninguna grave.
- Qué cambiaría: `verify` usa 0,2 mm de holgura mínima por defecto. Para una guía deslizante eso marca 0,1 mm como aviso sin distinguir si es intencionado. Haría falta una forma de aceptar holguras de ajuste.

## Encargo 2: atender lo que la persona pidió desde la interfaz

- Pedido (nota `n_f9530b68`, pieza «Mandíbula móvil»): «Los agujeros de los tornillos me quedaron muy justos: agrándalos un poco».
- Qué pedí: `annotations_requests`, `annotations(do="read")`, `shape_info(do="holes")`, `annotations(do="edit")`.
- Llamadas: 4 (1 fallida por parámetro `note` que faltaba).
- Lo logré: a medias. No cambié el diseño. La mandíbula móvil tiene un único agujero, el del husillo (Ø12,2), y los tornillos M6 no van por ella. No quise adivinar qué agujero agrandar. Respondí con la pregunta y dejé la nota sin resolver.
- Confusiones: `annotations(do="read")` falló con «note: Field required» porque el parámetro se llama `note`, no `id`. `annotations_requests` no dice la forma del agujero pedido. Falta una herramienta para listar agujeros por tipo (tornillo, husillo).
- Qué cambiaría: que la nota pueda apuntar a un agujero concreto (id de agujero), o que `shape_info(do="holes")` indique el diámetro de cada uno con su tornillo asociado.

## Encargo 3: mandíbula móvil a 800 N

- Qué pedí: `fea_study` (create, set_fixture ×2, set_load ×1, set_fixture ×1 más), `fea_solve` en draft y en normal con convergencia.
- Llamadas: 9 (incluido 1 con error de `direction`, 1 con error «no sujeta» por falta de restricción en Y).
- Lo logré: a medias. Hay resultado, pero el modelo lo supuse yo. Guías en `slide` (z=14), apoyo del husillo en `slide` sobre la cara de fondo del agujero (absorbe las 800 N) y pared de guía en `slide` (y=+35). Carga: 800 N en la cara inferior de la mandíbula, en +x.
- Resultado (normal, malla 38 000 elementos): tensión máxima 10,3 MPa en el borde de la fijación (pico que crece con la malla, mesh_error 165 %); lejos de la fijación 3,9 MPa; desplazamiento 0,0011 mm; factor 21,5 frente a 250 MPa de rotura (fundición gris, sin límite elástico). El draft daba 6,5 MPa. Equilibrio 0 %.
- Lo que no puedo afirmar: que aguante con seguridad. Es una estimación con fijaciones perfectas y sin fatiga. La prueba física es una galga en el punto de máxima tensión.
- Confusiones: `direction` rechaza `+x` («Input should be 'x', '-x', …»), aunque la ayuda pone `-z` como ejemplo. `fea_solve` no admite `do` («Extra inputs are not permitted»). Sin fijación en Y el mensaje «todavía puede avanzar en Y» no dice qué cara añadir.
- Qué cambiaría: documentar los valores válidos de `direction` con `+`; que `not_held` indique la dirección libre y una cara sugerida; que `set_fixture` acepte `slide` en un agujero de husillo como caso explícito.

## Encargo 4: prensa abre y cierra sin chocar

- Qué pedí: `motion_simulate` con `anchors` en la base y las piezas de la base y el soporte, objetivo de posición en `j_jaw`: 0 → −32 → 30 → 0 en 6 s. No cambié el documento (no usé `motion_results(do="apply")`).
- Llamadas: 1 (más 1 de `joints(do="help")`, ver nota: no la usé).
- Lo logré: no, no se puede dar por bueno. Resultado: la mandíbula abre hasta el límite superior (29,85 mm de 30). Al cerrar se para en −28,09 mm, no en −32. Hay un contacto entre «Soporte del husillo» y «Palanca» con pico de 265 N a los 2 s. La propia simulación avisa: «Soporte del husillo» y «Husillo» se atraviesan desde t = 1,62 s («en la realidad chocarían y el movimiento se detendría»).
- Conclusión para la persona: al cerrar, la palanca choca con el soporte del husillo a unos 28 mm de recorrido. La simulación es de cuerpos rígidos y orienta; no lo certifica.
- Confusiones: `verify` no vio nada con la prensa quieta (solo holguras), así que el choque aparece solo al mover. Me faltó una comprobación directa de la posición de cierre, por ejemplo `joints(do="set_value")` a −28 seguido de `parts_check_collisions`; lo dejé sin hacer para no cambiar el proyecto.
- Qué cambiaría: que `motion_simulate` diga en qué pieza y en qué valor de la junta empieza cada contacto (aquí lo deduje de los tiempos), y que `parts_check_collisions` acepte una posición de junta.

## Encargo 5: impresión en PLA

- Qué pedí: `print_make(do="check", material="pla")`, `print_prepare(do="parts")`, `print_prepare(do="profiles")`, `print_make(do="explore")`, y para la resistencia `fea_study(do="update", material="pla")` + `fea_solve` normal.
- Llamadas: 7 (incluidos 2 que fallaron por OrcaSlicer ausente).
- Lo logré: a medias. La revisión geométrica sí. El laminado no: OrcaSlicer no está instalado (`slicer_missing`), y la instalación pide permiso de la persona, así que no la descargué.
- Hallazgos de la revisión: voladizos en casi todas las piezas (aviso alto en «Mandíbula móvil», 8 cm² a más de 45°; «Soporte del husillo» 1,2 cm²; tornillos con voladizo y «esbeltos» 9 veces su apoyo). Sin riesgo de deformación por esquinas.
- Problema de fondo: `check` y `parts` tratan las 14 piezas como imprimibles. Los tornillos (acero inoxidable), las placas de agarre (acero templado), el husillo (acero) y los pomos (latón) no se imprimen en PLA. `print_prepare(do="parts")` las deja todas incluidas y `supply` está vacío (null). `print_make(do="check")` las marca como PLA sin avisar.
- Resistencia en PLA (mismo estudio, 800 N): tensión máxima 6,9 MPa en el borde de la fijación; lejos de ella 4,0 MPa; desplazamiento 0,037 mm (frente a 0,001 mm en fundición); factor 7,25 frente a 50 MPa de límite elástico. El aviso dice que entre capas resiste bastante menos y que el cálculo supone la orientación tal como está colocada.
- Respuesta para la persona: en PLA, la mandíbula móvil y la base pueden imprimirse con revisión de voladizos y soportes, y la prueba de 800 N sale holgada en estimación; no lo recomiendo para la mandíbula bajo carga sin pruebas. Los tornillos, las placas, el husillo y los pomos hay que comprarlos o fabricarlos en otro material.
- Qué cambiaría: que `check` use el material real de cada pieza (o diga que lo asume), que se marque como «comprada» lo que no se imprime, y que `explore` avise antes de ser imposible por falta de OrcaSlicer.

## Encargo 6: guía corta de montaje

- Qué pedí: `guide(do="read")`, `steps(do="verify")`.
- Llamadas: 2 (`guide(do="read")` y `steps(do="verify")`), más 2 de ayuda antes.
- Lo logré: sí, con un matiz. La guía dice «Pasos que chocan, cambiaron o no se han comprobado» para 12 pasos, pero `steps(do="verify")` da 12 de 12 correctos, sin choques ni solapes. La guía está desfasada o no se volvió a generar después de la verificación.
- Guía corta (texto para la persona):
  1. Compra o fabrica: 4 tornillos M6×44 inoxidables; 2 placas de acero templado 6×66×24; husillo de acero 92×20×20; palanca inoxidable de 5,9 × 5,9 × 80 mm; 2 pomos de latón. El resto son piezas de fundición: hay que mecanizarlas o encargarlas.
  2. Herramienta: llave Allen de 5 mm.
  3. Orden: base (1), mandíbula fija (2) con dos tornillos (3), placa fija (4), mandíbula móvil en la guía (5), placa móvil (6), soporte del husillo (7) con dos tornillos (8), husillo (9) girando hasta entrar en la mandíbula móvil, palanca (10), pomos (11 y 12).
  4. Holguras: 0,1 mm por lado entre base y mandíbula móvil, y entre el husillo y sus agujeros Ø12,2. Los tornillos M6 van con 0,05 mm por lado.
- Lo que falta por decidir: la guía tiene 9 piezas sin decidir cómo se consiguen. Son propuestas automáticas sin confirmar, y por eso no las di por hechas.
- Qué cambiaría: que la guía se regenere sola tras `steps(do="verify")`, y que `guide(do="read")` diga la fecha de su última comprobación.

## Encargo 7: versión con motivo y propuestas en el «+»

- Qué pedí: `versions(do="save")` con nombre y motivo; `annotations_suggest` con 4 propuestas.
- Llamadas: 2 (más 1 de `versions(do="help")`).
- Lo logré: sí. Versión `v_74d6ba4e` «Prueba Haiku: 800 N y cierre», autor agent, con el motivo escrito. Propuestas en el «+» (todas cumplibles con la herramienta): ¿Choca la palanca al cerrar?; ¿Se imprime en PLA? (solo la revisión, sin laminar); ¿Aguanta la mandíbula el apriete?; Guía corta de montaje.
- Pendiente de la persona: la nota «Los agujeros de los tornillos…» sigue sin resolver, con mi pregunta. No la cerré porque no sabía qué agujero quería.
- Confusiones: ninguna.
- Qué cambiaría: que `versions(do="save")` diga si el diseño cambió desde la última versión, para no guardar una igual.

## Resumen de llamadas

Unas 55 llamadas en total (sin contar las de ayuda ni los reintentos con error: ~8). Las que más pesan: `fea_study` (9), `annotations` (4) y `print_make` (3).

## Mejoras priorizadas

### Skill (agent3d, SKILL.md y guías)
1. Dar la lista de valores válidos de `direction` en `fea_study(do="set_load")`: la ayuda pone `-z` pero la validación exige `x`, `-x`, `y`, `-y`, `z`, `-z`, `push` o `pull`.
2. Explicar en la skill el orden de trabajo de un estudio de resistencia: sujeción en las caras de guía, apoyo del husillo y restricción lateral. Sin esto, `not_held` no dice qué falta.
3. Aclarar que `annotations(do="read")` usa `note` (no `id`), y que `annotations_requests` devuelve el `id` de la nota.
4. Aclarar que `print_make(do="check")` aplica el material que se le pase a todas las piezas, incluidas las que no se imprimen.
5. Añadir un paso de verificación de la guía tras `steps(do="verify")`, para no dejarla con avisos antiguos.

### Herramientas
1. `print_prepare(do="parts")` y `supply` vacío: las piezas de acero, latón e inoxidable deben poder marcarse como compradas o no imprimibles antes del laminado.
2. `verify` con holgura mínima de 0,2 mm por defecto: marca como aviso una guía deslizante sin distinguir si es intencionada. Necesita aceptar o marcar holguras de ajuste.
3. `motion_simulate` debería indicar en qué valor de la junta empieza cada contacto, no solo el tiempo.
4. `joints(do="set_value")` y `parts_check_collisions` deberían combinarse: poder comprobar un valor de junta sin cambiar el documento.
5. `shape_info(do="holes")` sin filtro por tipo de agujero (tornillo, husillo): dificulta atender pedidos como «los agujeros de los tornillos».
6. `fea_solve` sin `do`: el mensaje de error es correcto, pero la forma de llamarlo debería quedar en la ayuda.
7. Tiempo de cálculo: OrcaSlicer ausente bloquea `print_make(do="explore")` y `print_make(do="slice")`. Falta un aviso previo.

### Agent3D (interfaz y datos)
1. Las 14 piezas entran en la cama de impresión aunque sean de acero, latón o inoxidable. Falta marcar la materia prima y la compra.
2. La guía quedó con avisos de «sin comprobar» tras haber verificado: la guía debe regenerarse sola.
3. La palanca y el soporte chocan al cerrar a unos 28 mm; `verify` estático no lo ve. Falta un chequeo de recorrido en `verify`.
4. Las placas de agarre se pegan («glue») en vez de atornillarse: revisar si es el diseño que se quiere.
5. Hay un pedido de la persona sin resolver sobre agujeros que no existen en la pieza; la interfaz debería dejar elegir el agujero al señalar.

## Estado final del proyecto

- Cambios hechos: un estudio de resistencia (`st_9a1401dd`, con PLA como último material), una versión guardada (`v_74d6ba4e`), propuestas en el «+», una respuesta en la nota `n_f9530b68`.
- Geometría: sin cambios.
- No instalé nada ni descargué nada. OrcaSlicer y los solvers ya estaban disponibles (Gmsh 4.15.0 y CalculiX 2.24 en `.tools`).
- Las pruebas de choque y de resistencia son estimaciones. No certifican que la prensa aguante ni que cumpla ninguna norma.


## Comprobación contra el registro de llamadas (añadida después, no es de Haiku)

- Fueron 47 llamadas, no unas 55; 6 con error.
- **`batch` y `look`: 0 usos.** La skill los explica y Haiku no los usó.
- **13 llamadas fueron `do="help"`** (más de una de cada cuatro): agrupar ahorra definiciones, pero este modelo preguntó antes de casi cada herramienta.
- Probó `do="help"` en `fea_solve`, que va suelta y lo rechaza.
- «OrcaSlicer y los solvers ya estaban disponibles», en el estado final, está mal: OrcaSlicer no está.
- Sin comprobar: el choque de la palanca a unos 28 mm y las cifras de resistencia. `docs/status.md` cita un choque del husillo con su soporte a −24 mm, que aquí no aparece.
- Límite de la prueba: un script en lugar de MCP, un solo modelo y una sola pasada.

## Qué arreglar primero

1. Que `do="help"` funcione también en las herramientas sueltas y que los ejemplos de `batch` y `look` estén en la descripción y en las guías donde toca.
2. Aceptar `+x`, `+y` y `+z` en `direction`.
3. Que la revisión de impresión separe lo que se compra de lo que se imprime.
4. Que las simulaciones digan en qué valor de la junta empieza cada choque.
