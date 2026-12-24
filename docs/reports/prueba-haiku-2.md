# Prueba Haiku 2: IA usando Agent3D con la skill

Proyecto: «Prensa de banco» (copia de prueba, revisión 2). Cliente: `ag.py` en la carpeta scratchpad/haiku. Registro de llamadas: `llamadas.jsonl` en esa misma carpeta.

## Encargo 1: explicar el diseño y si algo está mal

- Pedí: `project_get_state`, `steps(do=list)`, `agent_look`, `annotations_requests`.
- Llamadas: 4.
- Resultado: sí (explicación hecha; sin verificación física).
- Explicación: prensa de banco de 14 piezas. Base de fundición (160×76×24 mm); mandíbula fija atornillada a la base con 2 tornillos M6×44 y soporte del husillo con otros 2; mandíbula móvil que desliza sobre la base (junta de avance, −32 a 30 mm), placas de agarre de acero en ambas mandíbulas, husillo de 92 mm que gira en el soporte y palanca con 2 pomos.
- Qué encontré raro:
  - Las dos placas de agarre tienen el paso «glue» (pegar) en los pasos 4 y 6. Una placa de agarre pegada a la mandíbula es dudoso para un tornillo de banco; no sé si es intencional. Lo señalo, no lo cambio.
  - Todos los pasos siguen en estado `unverified`.
  - Los tornillos son de 50 mm de alto en el modelo y llevan nombre «M6×44»: no cuadran (¿longitud real 44 mm o 50 mm?).
  - Hay un pedido pendiente de la persona sobre los agujeros de la mandíbula móvil (ver encargo 2).
- Qué cambiaría: que `project_get_state` avise de piezas pegadas y de nombres que no cuadran con las dimensiones.

## Encargo 2: atender lo que la persona pidió desde la interfaz

- Pedido de la persona (nota `n_d9a8902e`, sobre «Mandíbula móvil»): «Los agujeros de los tornillos me quedaron muy justos: agrándalos un poco».
- Pedí: `shape_info(do=holes)` sobre las piezas de la prensa; luego `shape_edit(do=edit_hole, preview=true)`.
- Llamadas: 4 consultas y 1 intento de cambio (falló por falta de `face`).
- Resultado: **no lo logré** (no toqué nada). La mandíbula móvil solo tiene un agujero (12,2 mm, eje X, el del husillo). Los tornillos M6 entran en la mandíbula fija (6,6 mm con cabeza de 10,8) y en la base (6 mm). Respondí en la nota pidiendo aclarar cuál. Dejé la nota sin resolver.
- Qué me confundió:
  - Error textual: `params_invalid: Parámetro no válido en shape_edit(do="edit_hole"): face: Field required`. Pasé `preview` y `diameter`, pero `face` es obligatorio y `shape_info` no lo indicó. Tuve que volver a mirar el esquema con `show` para ver cuál era.
  - `ag.py show` vuelca el esquema JSON entero (miles de caracteres) para una sola herramienta; cuesta mucho contexto.
- Qué cambiaría:
  - Que `edit_hole` tenga `face` opcional cuando hay un solo agujero o cuando se indica `part` + `at` (o que el error diga qué caras son válidas, con su id).
  - Que `annotations_requests` diga si la pieza del pedido tiene lo que la persona describe («no hay agujeros de tornillo en esta pieza») antes de que la IA tenga que deducirlo.
- Dato extra: `measure(do=entities)` sí lista 4 cilindros de 4 mm en las esquinas de la mandíbula móvil (f_16af0cae y otros), pero `shape_edit` los rechaza con `not_a_hole` ("Esa cara no es de un agujero redondo completo"). Son redondeos de esquina (radio 2 mm), no agujeros. Es un caso que `measure` no distingue de un agujero: lo anoto como mejora.

## Encargo 3: ¿aguanta la mandíbula móvil si aprieto unos 800 N?

- Pedí: `fea_study(create)` en p_moving (fundición gris), `set_fixture` ×2, `set_load` (800 N, −X, en la cara frontal), `fea_solve` normal y luego con `converge: true`.
- Supuestos míos (no vienen de la persona): apoyo deslizante en la cara inferior (la guía de la base); empuje fijo en el fondo del taladro del husillo (f_f07b6c84); carga sobre la cara frontal de la mandíbula. Quedó creado en el proyecto el estudio `st_ac7a3305`; puede borrarse con `fea_study(do=delete)`.
- Llamadas: 4 de estudio + 2 de cálculo = 6.
- Resultado: **a medias**.
  - Lejos de los apoyos, la tensión máxima es ~3,8–4,0 MPa. Con rotura en fundición gris de 250 MPa, el factor es ~66.
  - El pico junto al apoyo es 7,1 MPa en la malla normal y 13,2 MPa con la malla afinada. El error de malla es 139–141 %, y el pico sigue creciendo: no es fiable.
  - Equilibrio cuadra (error 0 %); reacción en el husillo = 800 N.
  - Respuesta honesta: en este modelo, con estos apoyos supuestos, no hay indicio de fallo a 800 N, pero no lo puedo certificar. Hace falta una prueba física con galga.
- Qué me confundió: el `fea_solve` solo dice «mesh_dependent: true» y no indica qué apoyo condiciona el resultado; tuve que deducir los apoyos a mano. Las fijaciones no tienen ayuda de «qué elegir para una prensa» (el tool no sabe qué es la guía).
- Qué cambiaría: en la respuesta, un resumen del valor lejos del apoyo y un aviso directo cuando el error de malla pase de 20 %, en vez de dejarlo en `warnings`.

## Encargo 4: comprobar que la prensa abre y cierra sin chocar

- Pedí: `parts_check_collisions` en la posición de montaje (16 pares, ninguno solapado); luego `joints(do=update)` para dar un motor de posición a `j_jaw` (la junta de la mandíbula, −32 a 30 mm) y `motion_simulate` abriendo (+30) y cerrando (−32).
- Llamadas: 2 de choques, 3 de juntas (+ 1 de reversión), 2 de simulación, 1 de comprobación final = 9.
- Resultado: **a medias**.
  - Abrir: llega a +30 mm (límite superior). No hay pares atravesados.
  - Cerrar: la mandíbula se queda en −28,1 mm y no llega a −32. La simulación dice que el motor llegó a su esfuerzo máximo (200 N) o que el rozamiento lo frena. Aviso: «El motor no alcanzó su objetivo de posición».
  - Al cerrar, el aviso `passed_through` dice que «Soporte del husillo» y «Husillo» se atraviesan desde −26,3 mm. No pude confirmar esa pose con una comprobación estática: la herramienta solo mide la posición actual, y no tengo forma de ponerla en −26,3 mm sin una sesión en vivo.
  - Posible causa, sin confirmar: el agujero del soporte y el de la mandíbula móvil son de 12,2 mm, y el husillo mide 20 mm de diámetro en su caja. Revisar ese diámetro en el CAD.
- Lo que dejé: el motor de `j_jaw` lo volví a desactivar (`enabled: false`, objetivo 0). El proyecto debería estar igual que al empezar, salvo el estudio del encargo 3.
- Qué me confundió: `motion_simulate` no acepta una posición objetivo; hay que poner un motor en la junta y luego quitarlo, y esa limpieza no la hace la herramienta. `parts_check_collisions` no permite fijar una pose ni un valor de junta.
- Qué cambiaría: `parts_check_collisions` con `pose` o `joints` para revisar un recorrido; y `motion_simulate` con `sweep` (abrir y cerrar en una sola llamada) que devuelva la pose donde empieza el choque.

## Encargo 5: ¿la puedo imprimir en PLA? Qué cambiaría

- Pedí: `print_make(do=check, material=pla)` sobre las 14 piezas; `print_prepare(do=profiles)` para ver perfiles PLA; `fea_study(duplicate)` + `update` a PLA + `fea_solve` para la mandíbula móvil (en una copia, el estudio original sigue en cast_iron).
- Llamadas: 1 de revisión, 1 de perfiles (fallido), 3 de estudio/cálculo = 5 (más 1 de revisión por pieza que no hizo falta).
- Resultado: **a medias**.
  - Revisión: 14 piezas: 13 necesitan soportes o reorientarse, con 10 avisos de voladizo «alto» y 10 «medio». Solo la mandíbula fija sale sin soportes. Los tornillos M6×44 son esbeltos (9× su apoyo): mejor comprarlos que imprimirlos.
  - La herramienta marca como «no imprimible» 14 de 14 piezas, porque sus materiales actuales son fundición, acero, latón o acero inoxidable. Lo que sí se puede imprimir hay que rediseñarlo en PLA, no imprimir el STEP tal cual.
  - Perfiles PLA: no pude verlos. Error textual: `slicer_missing: OrcaSlicer no está instalado.` No lo instalé: pide permiso del usuario (`print_prepare(do="install_slicer")`).
  - Mandíbula móvil en PLA (pieza maciza, 800 N): tensión lejos del apoyo 3,8 MPa, límite elástico 50 MPa, factor ~13. Junto al apoyo, 6,5 MPa, error de malla 152 %, no fiable.
  - Limitación importante: el cálculo supone pieza maciza y material isótropo. Una pieza impresa con relleno de 20–40 % y capas es mucho más débil en la dirección de las capas. Este número no sirve para decidir la impresión.
- Qué tendría que cambiar: (1) las cuatro piezas de fundición (base, fija, soporte y móvil) a un diseño de PLA con paredes gruesas, o usar PETG/ABS si van a soportar cargas; (2) orientar base y soporte para quitar voladizos o añadir soportes; (3) tornillos, placas de acero, husillo, palanca y pomos se compran, no se imprimen; (4) instalar OrcaSlicer para laminar y dar tiempos reales.
- Qué cambiaría: que `print_make(check)` no aplique PLA a todas las piezas: que pregunte o use el material real y diga qué se puede imprimir; y que la respuesta de resistencia en PLA avise de que el cálculo es sólido, no impreso.

## Encargo 6: guía corta de cómo se arma

- Pedí: `guide(do=read)` para leer la guía; `guide(do=set_intro)` con un texto corto al principio; `guide(do=get)` para comprobar lo que falta.
- Llamadas: 3.
- Resultado: **a medias**. Escribí la introducción (texto libre, 4 líneas). No pude dejar la guía sin pendientes: siguen sin decidir cómo se consigue casi todo (fundición, placas, tornillos, husillo, pomos) y falta la herramienta del paso «Enrosca el husillo». Los 12 pasos siguen «unchecked».
- Qué me confundió: `guide(do=read)` mezcla propuestas automáticas («PROPUESTA, sin confirmar: hacer de otro modo») con decisiones reales. Solo se distinguen por el texto. Además, la propuesta de «hacer de otro modo» para la fundición no dice qué proceso, y eso me obligó a leer el resto para saber que habría que mecanizarla o encargarla.
- Detalle del CAD: el paso 4 dice «Fija la placa de agarre» pero su acción es `glue` (pegar); la guía no lo aclara. Lo puse como pendiente en la introducción.
- Qué cambiaría: que `guide(do=read)` separe «decidido» de «propuesto» con un encabezado, y que los pasos con acción `glue` pidan confirmar el medio de unión.

## Encargo 7: versión con motivo y propuestas para el «+»

- Pedí: `versions(do=save)` con nombre y motivo; `annotations_suggest` con cuatro pruebas.
- Llamadas: 2.
- Resultado: **sí**. Versión `v_345055f1` «Prueba Haiku 2: antes de cambiar geometria», con motivo en la nota. Propuestas puestas en el «+» (4): revisar el diámetro del husillo, comprobar apertura y cierre, prueba de 800 N de la móvil, revisar qué piezas se pueden imprimir en PLA.
- Qué me confundió: nada grave. No sé si las propuestas del «+» quedan hechas con mi texto tal cual o si la persona las ve en otro orden.
- Qué cambiaría: que `annotations_suggest` devuelva cuáles de las cuatro propuestas dependen de una herramienta que falta (aquí, OrcaSlicer para PLA).

## Totales

- Llamadas registradas: 47 (`llamadas.jsonl`), 3 con error: `params_invalid` (falta `face`), `not_a_hole`, `slicer_missing`.
- Cosas que dejé cambiadas en el proyecto: estudio `st_ac7a3305` (800 N, fundición), copia `st_a546b8c8` (PLA), nota `n_d9a8902e` respondida y sin resolver, guía con introducción, versión `v_345055f1`, cuatro propuestas en el «+». El motor de `j_jaw` quedó desactivado.
- No instalé OrcaSlicer ni descargué nada. No toqué código ni archivos del repositorio.

## Lista priorizada de mejoras

**Skill**
1. Dejar claro qué significa cada `do` de `fea_solve` y `motion_simulate` sin pedir `help`: se gastan muchas llamadas para deducir fijaciones y motores.
2. Dar un ejemplo de estudio de fuerza en mordaza (qué caras fijar y cuál cargar), porque el cálculo de 800 N exige suposiciones que la skill no guía.
3. Añadir una regla: si `mesh_error_percent` > 20 %, no dar el pico como valor, y dar el valor lejos del apoyo.
4. Aclarar que `annotations_requests` puede llegar sin agujeros de la pieza que la persona describe: responder y preguntar, no adivinar.

**Herramientas**
1. `shape_edit(edit_hole)`: hacer `face` opcional si la pieza tiene un solo agujero, o que el error liste las caras válidas.
2. `measure(entities)` y `shape_info(holes)` no coinciden: los redondeos de 2 mm cuentan como cilindros de 4 mm, pero no son agujeros. Distinguirlos.
3. `motion_simulate`: aceptar una pose objetivo o un barrido (abrir y cerrar) y devolver el punto de choque, sin tener que tocar motores de junta a mano.
4. `parts_check_collisions`: poder fijar una pose o valores de junta para comprobar un recorrido.
5. `print_make(check)`: no aplicar PLA a todas las piezas; respetar el material real y decir qué se imprime.
6. `ag.py show` vuelca todo el esquema JSON: demasiado para leer. Un resumen corto por defecto ayudaría.
7. `guide(read)`: separar «decidido» de «propuesto» con un encabezado claro.

**Agent3D**
1. Mostrar en la interfaz la intención del pedido de la persona cuando la IA no encuentra la pieza que describe.
2. Estudios de resistencia: avisar de que la pieza en PLA se calcula como maciza, no impresa con relleno.
3. Dar una vía para instalar OrcaSlicer con permiso desde la propia interfaz, o avisar antes de que `print_prepare(profiles)` falle.
4. Revisar el diámetro del husillo (20 mm) frente a los agujeros de 12,2 mm del soporte y de la mandíbula móvil: posible interferencia en el CAD.
5. Paso «Fija la placa de agarre» con acción `glue`: pedir confirmar el medio de unión.


## Comparación con la primera vuelta (añadida después, no es de Haiku)

Según los registros de llamadas; los resultados son la nota que se puso cada vez el propio modelo.

| | Vuelta 1 | Vuelta 2 |
|---|---|---|
| Llamadas | 47 | 47 |
| Con error | 6 | 3 |
| `do="help"` | 13 | 1 |
| `batch` / `look` | 0 / 0 | 0 / 0 |
| Encargos bien / a medias / no | 3 / 3 / 1 | 2 / 4 / 1 |

Dos afirmaciones de esta vuelta que hay que corregir:

- `motion_simulate` sí acepta una posición objetivo (`targets`); la primera vuelta la usó.
- El husillo de 20 mm frente a agujeros de 12,2 mm es seguramente la cabeza, no una interferencia. Sin comprobar.

La posición del choque (−26,3 mm) sale del dato nuevo de `motion_simulate`. El aviso de piezas no imprimibles marca las 14 porque toda la prensa de ejemplo es de metal.
