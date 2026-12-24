# Prueba de Agent3D con Sonnet (prensa de banco)

Condiciones: copia de prueba ya abierta; solo la skill y las herramientas vía `ag.py`. Se completa tras cada encargo.

## Encargo 1: explicar el diseño y qué está mal
- Pedí: project_get_state, parts_inspect, agent_look (iso, frente, lado), parts_check_collisions, shape_info(holes), measure(entities). Unas 6 llamadas (con batch), compartidas con el encargo 2.
- Logrado: sí.
- Hallazgos: prensa de banco de 14 piezas, 13 juntas, 12 pasos; sin choques en la pose guardada (16 contactos). Defectos: el husillo no tiene rosca ni nada que lo retenga (agujeros lisos de 12,2 mm en soporte y mandíbula móvil, 8,2 mm de encaje): girarlo no la mueve y al abrir no tiraría de ella; la mandíbula móvil abraza una guía rectangular sin retención vertical (puede levantarse); el recorrido declarado choca al cerrar (ver encargo 4); no hay requisitos ni relación giro/avance.
- Confusión: el aviso de agent_look repite en cada captura que no hay navegador (texto largo).
- Cambiaría: que project_get_state permita omitir materiales y la sección ext.notes.then (huellas internas, ruido); devolver el catálogo entero de materiales gasta mucho contexto.

## Encargo 2: atender el pedido de la interfaz
- Pedido: "Los agujeros de los tornillos me quedaron muy justos: agrándalos un poco", señalando la mandíbula móvil.
- Pedí: annotations_requests, annotations(read), shape_info(holes) en 5 piezas, shape_edit(edit_hole, preview) en la fija, annotations(edit) con respuesta. Unas 3 llamadas.
- Logrado: a medias (a propósito). La pieza señalada no tiene agujeros de tornillo; contesté preguntando y no cambié nada. El pedido queda abierto.
- Falló: annotations(do="read","id":...) dio `Paso 3: Parámetro no válido en annotations(do="read"): note: Field required`. El parámetro es `note`, pero annotations_requests devuelve `id` y la descripción de la herramienta no lo aclara en un ejemplo.
- Cambiaría: aceptar `id` como alias; que la skill diga `annotations(do="read", note=...)` y qué hacer si el pedido no encaja con la pieza señalada (preguntar en `reply` sin `resolved`). `pending_requests` sigue saliendo en todas las respuestas aunque ya contesté: distinguir "pendiente" de "esperando a la persona".

## Encargo 3: aguanta la mandíbula móvil con 800 N
- Pedí: measure(entities), fea_install(status), fea_study(create, set_fixture x3, set_load fuerza y par), fea_solve(normal, converge), fea_results(show). 3 llamadas (8 pasos en un batch).
- Logrado: sí, con supuestos.
- Resultado: 800 N en la cara de agarre (+3,6 N·m por actuar a la altura de la placa), apoyos deslizantes en asiento del husillo, fondo y guía; fundición GJL-250, malla normal. Máximo 9,4 MPa (pico en el borde de la fijación), 2,6 MPa lejos de él; desplazamiento 0,0007 mm; factor 23,8 (224 lejos del pico) frente a rotura. No calculados: husillo, soporte, tornillos, placa. Además el diseño no puede transmitir esa fuerza mientras no haya rosca.
- Confusión: `mesh_error_percent: 147.6` junto a `settled: true` y "cambia un 0.8 %" no se entiende. La guía no dice qué hacer con la fuerza que entra por una placa (hay que sumar el par a mano) ni que el asiento del husillo se modela con slide.
- Cambiaría: explicar o quitar mesh_error_percent; una carga "a través de la pieza X" que calcule el par sola.

## Encargo 4: abre y cierra sin chocar
- Pedí: checks(help add), checks(add no_clash), checks(run), joints(set_value -32 y +30), parts_check_collisions x2, agent_look, joints(reset), annotations(add). 3 llamadas (ayuda, requisito, barrido+nota).
- Logrado: sí.
- Resultado: NO cierra sin chocar. Husillo contra soporte desde -24,13 mm, palanca contra soporte desde -28,22 mm (hueco mínimo real unos 8 mm; límite declarado -32). Abre hasta +30 (unos 62 mm) sin choques. Solo se movió la junta del avance; el giro del husillo no está acoplado.
- Confusión: la descripción de checks dice `rule` "su forma exacta: do=help", lo que contradice la promesa de la skill de no necesitar ayuda. El agent_look dentro del batch con la mandíbula en -32 es útil; la captura es del servidor.
- Cambiaría: poner en la descripción de checks las formas de `rule` (o que la guía requisitos baste, ya lo hace); que checks(run) devuelva la imagen del choque.

## Encargo 5: imprimir en PLA
- Pedí: print_prepare(slicer, parts), print_make(check, material pla), fea_study(duplicate, update a PLA), fea_solve (normal falló dos veces, draft funcionó), jobs(list), fea_results(list). 6 llamadas.
- Logrado: a medias (sin laminar ni tiempo/gramos: falta OrcaSlicer).
- Permiso anotado, no concedido: descargar OrcaSlicer 2.5.4 (202134508 bytes, AGPL-3.0, github.com/OrcaSlicer).
- Resultado: cabe en camas corrientes (base 160x76x24). Voladizos altos en mandíbula móvil, soporte y husillo; medio en base. PLA a 800 N (BORRADOR, maciza): máx. 4,9 MPa, factor 10,2 (33 lejos del pico), 0,023 mm. No cuenta fluencia del PLA, capas ni relleno.
- Cambios propuestos (no aplicados): rosca real para el husillo (mejor varilla metálica M12 con tuerca, comprada); husillo 12 en agujeros 12,2 queda justo para imprimir (probar ~12,4-12,5 con probeta); agujeros de 6,0 en la base para insertos roscados o tuercas; comprar tornillos, palanca; arreglar el choque de 8 mm; chaflanes o soportes.
- Falló, textual: `Paso 6: CalculiX no pudo resolver el caso.` con `"code": 3221225773, "errors": [], "log": ""` (dentro del batch) y después `CalculiX no pudo resolver el caso. Parece que faltó memoria.` / `OpenBLAS error: Memory allocation still failed after 10 retries, giving up.`. El primer intento en borrador terminó el cliente con `Exit code 45` sin salida; al repetirlo funcionó.
- Confusión: el aviso dice que se imprime "tal como está colocada"; `print_prepare(do="parts")` marca include=true en tornillos y piezas de metal y aconseja `guide(do="assign")`, pero `guide` se describe como "Guía de construcción" (nombre nada obvio para asignar compras). El error 3221225773 no dice que es memoria. El batch que falla devuelve `id` del estudio duplicado dos veces con nombres distintos (duplicate y update), ruido.
- Cambiaría: convertir el código de salida de Windows en mensaje de memoria y reintentar solo en draft; que la skill avise de que el batch se detiene pero los pasos anteriores quedan hechos.

## Encargo 6: guía corta de armado
- Pedí: steps(verify), guide(propose, set_intro, illustrate, read). 3 llamadas.
- Logrado: sí, con reservas. 12 pasos verificados sin choques e ilustrados; introducción con herramientas y avisos. Las propuestas de compra/fabricación quedan sin aceptar (salen como "Sin decidir"). La persona la abre desde el banco Armar (no llamé a guide(show) porque no hay navegador).
- Confusión/fallos: la guía no es "corta" (lista de compra larga con el mismo motivo repetido en 9 piezas); "hacer de otro modo" para mecanizar; las dos notas pendientes (un pedido de la persona y mi aviso) salen dentro de la guía que se imprime; steps(verify) dice ok pero no ve que el paso 9 "Enrosca" no tiene rosca; "Coloca los pomos" solo pone uno. Falta opción de guía breve.
- Cambiaría: guide(read, brief=true) con solo herramientas, avisos y pasos; no meter notas de trabajo en la guía.

## Encargo 7: versión con motivo y «+»
- Pedí: versions(save, list), project_file(list_files, save), annotations_suggest (4). 2 llamadas.
- Logrado: sí. Versión v_3830cb9d "Revisada: choque al cerrar y 800 N"; proyecto guardado como copia en ...\scratchpad\home\proyectos\Prensa de banco.a3d; 4 sugerencias.
- Confusión: ninguna grave; la skill no menciona en "Cómo trabajar" que la versión necesita project_file(save) (solo la guía versiones).

## Lista priorizada de mejoras

### Skill
1. Qué hacer si un pedido no encaja con lo señalado: preguntar en `reply` sin cambiar nada; mostrar `annotations(do="read", note=...)`.
2. En "Cómo trabajar": al revisar un diseño, comprobar siempre el recorrido (`checks no_clash`), roscas/retenciones y holguras, no solo la pose actual (la pose guardada no tenía choques).
3. Esfuerzos: cómo plantear una mordaza (asiento del husillo con slide, carga por la placa y su par) y qué hacer si falta memoria (probar draft).
4. Decir que antes de imprimir piezas metálicas hay que probar otro material sin cambiar el proyecto (`material` en print_make(check) y fea_study).

### Herramientas
1. fea_solve: convertir fallos de memoria en un mensaje claro (el código 3221225773 llegó sin explicación) y caer a draft o malla limitada automáticamente.
2. annotations: aceptar `id` como alias de `note`.
3. Que la descripción de checks incluya las formas de `rule` (hoy manda a do="help").
4. project_get_state: omitir por defecto ext.notes.then y el catálogo completo de materiales.
5. Explicar o quitar `mesh_error_percent` (146-148 % con "el valor es estable").
6. guide: nombre más claro (la usa print_prepare para asignar compras) y modo breve.
7. No repetir en cada agent_look la nota larga de "no hay navegador"; `pending_requests` debería excluir lo ya contestado.

### Agent3D
1. Revisión automática de funcionamiento: husillo sin rosca/sin relación giro-avance, piezas móviles sin retención.
2. Recorrido de la junta: avisar si los límites declarados chocan (lo hace solo si se escribe el requisito).
3. Diseño de ejemplo: la prensa tiene husillo que topa con el soporte (8 mm), sin rosca, mandíbula sin retención; el pedido de ejemplo señala una pieza sin agujeros de tornillo (puede ser a propósito).
4. La guía imprimible no debería incluir pedidos ni notas de trabajo.
5. Reducir consumo de memoria del cálculo en PCs ajustados.

## Totales
25 peticiones a `call` (3 con error), sin contar `list` ni `show`. Los recuentos por encargo son aproximados. Ningún cambio de geometría; se añadieron al proyecto: 2 estudios, 1 requisito, 1 nota, 1 respuesta, introducción e imágenes de la guía, 1 versión y 4 sugerencias. No probado: vista en navegador, laminado, ensayo físico.
