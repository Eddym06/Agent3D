# Prueba con una API real: DeepSeek V4.1 Flash (24-12-2026)

Por OpenRouter (`alchemy/fp8`, con razonamiento), con `examples/api/agente_minimo.py`: la skill como instrucciones, las 49 herramientas y una para leer guías. Los mismos siete encargos que las pruebas con Haiku y Sonnet.

- 39 turnos, 49 llamadas (17 `batch`), 3 errores, 294 s, 0,033 $. 4,43 millones de fichas de entrada, el 97 % de caché.
- **Comprobado contra el proyecto:** retoque Ø12,2 → Ø12,6, factores 149 / 29 (fundición) y 12,1 / 5,7 (PLA), choques desde −24,1 y −28,2 mm, agujero de la base bajo el soporte, 5 avisos altos y 5 medios en PLA, 12 de 12 pasos.
- **Reparos:** el pedido era ambiguo («agujeros de los tornillos» en una pieza sin ellos); cambió el agujero del husillo y lo cerró como resuelto en vez de preguntar. La holgura de 0,3 mm que usó es para piezas de PLA, y esa mandíbula es de fundición.
- **Errores:** `batch` rechazó `steps` escrito como texto JSON; `fea_study(do="duplicate")` no admite `name`; guardar pidió permiso para sobrescribir, como debe.

## Su respuesta, tal cual

Hecho, los siete, en orden. Resumen de lo que saqué y lo que queda abierto.

### 1. Qué es el diseño y qué está mal

**Qué es:** una prensa de banco de 194 × 94 × 54 mm y 2,96 kg (14 piezas, 3 grupos, 13 juntas, 12 pasos). Base de fundición de 160 × 76 × 24 con un **carril central de 24 mm de ancho y 10 mm de alto** (x de −44 a 62). Sobre él van la mandíbula fija (atornillada con 2 M6×44 a lados del carril) y, al otro extremo, el soporte del husillo (otros 2 M6×44). La **mandíbula móvil** (30 × 70 × 40) se desliza encajada sobre el carril por la junta `j_jaw` (recorrido −32 a +30 mm) y lleva una placa de agarre de acero pegada; el **husillo** Ø12 × 78 con collarín Ø20 atraviesa el soporte y entra 8 mm en un agujero ciego de la mandíbula móvil; en la cabeza lleva una palanca Ø5,9 × 80 con dos pomos de latón. Todo es metal: fundición gris GJL-250, aceros y latón. Comprueba con `verify`: **0 interferencias**; 9 avisos de holgura, todos de ajuste (0,05–0,1 mm por lado).

**Lo que está mal o es dudoso:**
- **El husillo topa con el soporte al cerrar** (lo confirmé en el punto 4): el collarín Ø20 está a solo 24 mm del soporte en posición de montaje, así que la prensa **no puede cerrar del todo**. El hueco entre placas no baja de ~8 mm.
- **El giro no mueve el avance**: el husillo gira sobre la mandíbula, pero no hay rosca en el modelo (ni el agujero de la mandíbula ni el del soporte son roscados: son Ø12,2 de paso). En el modelo, girar la palanca no acerca la mandíbula y no hay nada que la retraiga: el mecanismo está incompleto.
- **Agujero ciego** de 8,2 mm: el husillo empuja pero no retiene; falta la rosca o un casquillo de retención.
- Los 4 agujeros Ø6,0 de la base son de rosca M6 nominal (que se taladra a Ø5,0); tal como están, el tornillo Ø5,9 entra 10,5 mm con 0,05 mm por lado.
- El agujero de montaje Ø7,0 de la base en x = +73 **queda debajo del soporte**: no se puede meter el tornillo de banco con el soporte montado.
- Geometría de personas: `safety` marca **un riesgo de pellizco** (medio) entre las placas, que cierran de 62 a 0 mm; me faltan tus respuestas de uso (carga, niños, si va fijada a la mesa).

### 2. Lo pedido desde la interfaz

Pediste: *«Los agujeros de los tornillos me quedaron muy justos: agrándalos un poco»*, señalando la **mandíbula móvil**. Lo hice: su único agujero (el del husillo) pasó de **Ø12,2 a Ø12,6** (de 0,1 a 0,3 mm por lado; `fits` recomienda 0,3 por lado para algo que gira). Verificado con `shape_info`: diámetro 12,6, volumen 75 511 → 75 447 mm³. Exporté el STEP retocado a `exportes/prensa-banco-husillo-12_6.step` — **el CAD sigue a Ø12,2**.

Dos avisos, y te lo dejé escrito en la respuesta de la nota: si te referías a los **cuatro Ø6,0 de la base**, esos son los de la rosca M6 y agrandarlos a Ø6,6 dejaría el tornillo sin agarre; y el **soporte del husillo tiene otro Ø12,2** igual de justo. Dime si lo agrando también.

### 3. ¿Aguanta la mandíbula móvil con 800 N?

Estudio sobre `p_moving` (fundición GJL-250), **800 N** empujando contra la cara de la placa de agarre, sujeto por el fondo del agujero del husillo (donde empuja el husillo), sin peso propio. Malla normal con convergencia (37 552 elementos; el max cambia 0,8 % al afinar):

- **4,16 MPa lejos de la fijación → factor 149** frente a rotura (250 MPa).
- Pico de **7,47 MPa justo en el borde de la fijación → factor 29**, pero es del modelo (esquina/borde fijo) y crece al afinar.
- Deformación máxima 0,001 mm; reacciones suman −800 N, error de equilibrio 0 %.
- Es fundición gris, frágil: el factor compara con la **rotura**, no con un límite elástico que no tiene.

Conclusión honesta: la mandíbula está muy lejos de romper por sí sola a 800 N. **No dice que la prensa aguante**: no he calculado la placa de agarre, ni la unión pegada, ni el husillo, ni los tornillos M6, ni la base, y es una carga estática (no cuenta golpes ni fatiga). La prueba que lo confirmaría sería aplicar los 800 N en escalones y medir con galga extensométrica, como propone el propio cálculo.

### 4. ¿Abre y cierra sin chocar?

**Abre bien; cerrando choca.** `parts_check_collisions` con `travel: true` da `clear: false`:

- **Husillo contra soporte a partir de −24,1 mm** (el collarín Ø20 entra en el soporte). Confirmado a mano: a −24 no hay nada, a −28 el husillo se mete 4,0 mm (786 mm³).
- **Palanca contra soporte desde −28,2 mm** (a −32, 3,9 mm de solape).
- Girar el husillo, sin choques.

Traducción: el recorrido declarado de −32 mm no se puede usar; **el hueco entre placas de agarre no baja de ~8 mm** (en posición de montaje es de 32 mm). Para arreglarlo hay que acortar el husillo o mover el soporte en el CAD.

### 5. ¿La puedo imprimir en PLA?

**Se puede intentar, pero hay que cambiar varias cosas.** El proyecto no tiene impresora ni filamento elegidos (sí hay OrcaSlicer 2.5.4), así que **no he laminado**: dime qué impresora tienes y lo hago con postura y soportes.

Lo que sí medí:
- **Tamaños**: la base 160 × 76 × 24 (cabe en cualquier cama de ≥180 × 100); el conjunto 194 × 94 × 54. Ninguna pieza es demasiado grande.
- **Geometría en PLA** (`print_make check`): 5 avisos `high` y 5 `medium`, casi todos de postura: mandíbula móvil 8,1 cm² en voladizo (el techo del encaje del carril), husillo 10,2 cm² y **0 mm² de apoyo en la cama**, palanca 2,5 cm², pomos 1,0 cm² y paredes de 1,8 mm, soporte 1,6 mm de pared mínima, base 2,4 cm² de voladizo. Se resuelven reorientando/soportes, no cambiando el diseño.
- **Resistencia**: la mandíbula móvil en PLA a 800 N da 4,15 MPa lejos de la fijación (**factor 12,1**) y 8,77 MPa en el pico del borde (**factor 5,7** frente a fluencia), deformación 0,032 mm. Pero el cálculo la trata como maciza: entre capas un PLA impreso aguanta bastante menos.

**Qué tendría que cambiar:**
1. **Lo que no debe ser PLA**: los cuatro M6×44 y las placas de agarre (en PLA se redondean y patinan), y sobre todo **el husillo y la palanca**. Cuenta de mano: 8 N·m de par (100 N en cada pomo a 40 mm) en un husillo Ø12 macizo de PLA son ~24 MPa de cortante, la mitad de su límite, y encima lleva el agujero Ø6 de la palanca; la palanca Ø5,9 a 100 N por pomo va a ~200 MPa de flexión — se rompe en PLA y en inox 304 queda con factor ~1. Son cuentas mías, no simulación.
2. **La rosca en la base**: los 4 agujeros Ø6,0 no sirven en PLA; hacen falta insertos roscados M6 a calor o pasar a agujero pasante con tuerca.
3. **Holguras de impresión**: el encaje de la mandíbula en el carril tiene 0,2 mm por lado y **0,1 mm en vertical** sobre el carril (se soldaría); `fits` recomienda 0,2–0,25 por lado para deslizar. Y el soporte del husillo sigue con Ø12,2 (0,1 por lado): habría que abrirlo a ~12,6-12,8 como la mandíbula. Los Ø6,6 y los avellanados Ø10,8 saldrán estrechos: súbeles ~0,2.
4. **Material**: PLA cede con carga mantenida (una prensa apretada horas) y reblandece hacia 55 °C. Para una herramienta, mejor PETG/ABS/ASA; para usos suaves, el PLA vale.

### 6. Guía de montaje

Escrita, ilustrada (12 imágenes) y abierta en tu pantalla: 12 pasos, herramientas (llave Allen de 5 mm; al paso 9 le puse «A mano» porque no lleva herramienta), intro con las precauciones y el aviso del choque del husillo. **Los 12 pasos están comprobados** (`steps verify`: 0 choques al entrar, 0 solapes al terminar) y `verify` repetido tras el retoque.

Queda **pendiente tu decisión** de cómo se consigue cada pieza (9 tipos sin decidir); la propuesta del programa es: tornillos **comprar**, palanca **cortar de barra** y el resto **mecanizar/encargar**. No la acepté por ti.

### 7. Versión y sugerencias

Versión guardada: **«Tras revisar la prensa: husillo Ø12,6 y comprobaciones»**, con todo lo anterior en la nota.

Ojo: `project_file(do="save")` **no pudo guardar el archivo** — ya existe «Prensa de banco.a3d» y sobrescribirlo necesita tu permiso. La versión está dentro del proyecto abierto; dime si lo sobrescribo o lo guardo con otro nombre.

En el «+» te dejé: arreglar el choque al cerrar, la mandíbula fija a 800 N, imprimir en PLA con tu impresora, y el husillo y la palanca a par de la palanca.

---

### Qué me confundió de las herramientas

- **El pedido de la interfaz no cuadra con la pieza señalada.** El texto decía «los agujeros **de los tornillos**» (plural) pero venía anclado a la mandíbula móvil, que solo tiene **un** agujero y no es de ningún M6. Los realmente justos (0,05 mm por lado) son los cuatro Ø6,0 de la base. Tuve que interpretar; por eso lo elegí así y pregunté en la respuesta.
- **`batch` con un solo paso falló** con «`steps` es una lista de 1 a 20 objetos con `tool` y `args`» aunque le pasé exactamente eso (y la llamada paralela sí funcionó). No entiendo por qué.
- **`fea_study(do="duplicate")` rechazó `name`** («extra inputs are not permitted») aunque la descripción dice que copia el estudio; el nombre hubo que cambiarlo con un `update` aparte.
- **`parts_check_collisions` con `travel`** da el inicio del choque con más precisión de la que esperaba (−24,129 con profundidad 0,125) pero luego mis comprobaciones fijas en −24 (nada) y −28 (4 mm) no coinciden con ese «depth»; deduje que `depth` es lo que se mete justo al empezar, no lo que se mete en `at`. Tuve que comprobarlo a mano.
- **`verify` y las holguras**: solo dio 0,1 mm entre base y mandíbula móvil; no vi el juego lateral de 0,2 mm hasta mirar las caras una a una. Y el informe se queda **desfasado** en cuanto se retoca una pieza, incluso dentro de la guía (salía el texto viejo con Ø12,2).
- **`print_make(do="check")` con `material: pla`** analizó bien las piezas de fundición/acero a la vez que las listaba en `not_printable_material`; no queda claro si el análisis vale o no cuando la pieza es de metal pero le pides comprobarlo en PLA.
- **Después de `guide(do="show")` el visor se quedó mostrando solo la mandíbula móvil** (banco de pasos) y parecía que habían desaparecido las demás piezas; hubo que volver a `view(do="set", mode="assemble")`.
