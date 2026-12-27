# NOTAS — Centro de mecanizado vertical (tipo Haas VF-2 actual, 2020+)

Modelo 3D procedural (`haas/modelo.glb`) rehecho desde cero para parecerse a una VF-2 actual con su **cambiador de paraguas horizontal de 20 herramientas** (sin brazo doble). Sin marca, logotipo ni nombre en ninguna parte. Reutiliza `kit-impresora.mjs` y `fresadora/piezas.mjs`.

## Fotos reales descargadas y abiertas
Guardadas fuera del proyecto en `haas-ref/` (13 archivos descargados y abiertos visualmente):
- `01-vf2-front-phillips.jpg`: https://shop.phillipscorp.com/cdn/shop/files/haasvf2-front_fe1e6269-964d-423d-bbb7-09fd4910209e.jpg?v=1710228567 (frente completo, proporción asimétrica, torre central y carrusel con capota)
- `02-vf2-2022-cncbul.jpg`: https://www.cncbul.com/wp-content/uploads/2023/02/HAAS-VF-2-Year-2022-1.jpeg (tres cuartos 2022, puertas carbón, estante izquierdo, manguera helicoidal, control NGC)
- `03-vf2-kdmach.jpg`: https://www.kdmachinery.com/wp-content/uploads/2024/04/Used-Haas-VF-2-CNC-Vertical-Machining-Center-8075068-1.jpg (tres cuartos con chimenea de viruta inclinada a la izquierda)
- `04-vf2-machstation.jpg`: https://www.machinestation.us/wp-content/uploads/2025/02/HAAS-VF-2-1.jpg (frente cerrado, control NGC con caja inferior y porta-vasos inox)
- `05-vf2-premier-front.jpg`: https://premierequipment.com/wp-content/uploads/2026/04/10-vf2ss-web48010h.jpg (puertas abiertas, interior, columna alta y capota del cambiador)
- `06-vf2-yt-walk.jpg`: https://i.ytimg.com/vi/w9is5HX7bHE/maxresdefault.jpg (detalle lateral derecho, ventana lateral grande, control NGC)
- `07-vf2-interior-tux.jpg`: https://archive.tux-lab.com/assets/uploaded_files/Haas_VF-2SS_way_cover_open_inside.jpg (interior con guías y husillo de bolas Y)
- `08-vf2-doors-tux.jpg`: https://archive.tux-lab.com/assets/uploaded_files/Haas_VF-2SS_way_cover_open.jpg (puertas abiertas, tiradores tubulares, mesa y carrusel a la izquierda)
- `09-vf2-rear-premier.jpg`: https://premierequipment.com/wp-content/uploads/2026/04/15-vf2ssyt-web47110h.jpg (vista frontal de cabina abierta y consola NGC)
- `10-vf2-rear-exapro.jpg`: https://media.exapro.com/product/2026/01/P260128369/da7d29679b3daf4f0cae21b0544de2c6/haas-vf-2-p260128369_3.jpeg (interior: capota blanca del carrusel, cubiertas telescópicas Z de inox)
- `11-vf2-umbrella-yt1.jpg`: https://i.ytimg.com/vi/ml6zIAgP5g8/maxresdefault.jpg (detalle de husillo junto al panel NGC)
- `12-vf2-umbrella-yt2.jpg`: https://i.ytimg.com/vi/8-y27QcpngE/maxresdefault.jpg (carrusel paraguas entrando al husillo con mangueras azules)
- `yt-umbrella-1.jpg`: https://img.youtube.com/vi/QY31u40W2eI/hqdefault.jpg (vista inferior del carrusel paraguas, anillo negro y horquillas)
- `yt-umbrella-2.jpg`: https://img.youtube.com/vi/FRU3pPlpiF8/hqdefault.jpg (plato del carrusel y horquillas radiales)

## 15 rasgos verificados frente a las fotos reales
1. **Reparto de colores**: chapa gris muy claro satinado en mejillas y laterales + gris pizarra carbón en faldón inferior, marco de puertas, torre de columna y puertas. Verificado en `vistas.jpg` (1, 2, 5, 6).
2. **Sin aspecto de armario de cocina**: faldón inferior continuo de chapa plegada con líneas de costura y zócalo retraído, sin dos puertas con tiradores plateados. Verificado en `vistas.jpg` (1, 2).
3. **Torre vertical de columna sobresaliendo del techo**: la envolvente termina en `z = 2000` y la columna con torre carbón sube hasta `z = 2460` con un acento rojo enmarcado (sin logo). Verificado en `vistas.jpg` (1, 2, 3, 6).
4. **Proporción asimétrica**: mejilla izquierda más ancha para alojar el carrusel paraguas aparcado en `x = -690`, con pared izquierda en `x = -1090`. Verificado en `vistas.jpg` (1, 2, 3).
5. **Estantes izquierdos y manguera helicoidal**: bandejas exteriores en el canto izquierdo y bandeja inferior bajo el recorrido de `door_l`, con manguera en espiral. Verificado en `vistas.jpg` (1, 2, 6).
6. **Panel de control NGC a la derecha**: placa de acero cepillado, columna izquierda con Power On/Off, E-Stop con collar amarillo, volante MPG plateado, Cycle Start/Feed Hold, pantalla panorámica oscura (gráficos geométricos sin texto), matriz densa de teclas, caja inferior gris clara y estante/porta-vasos sujeto con soportes. Verificado en `vistas.jpg` (1, 2).
7. **Puertas correderas gris carbón con ventanas grandes**: marcos oscuros, juntas, cristal transparente (`opacity: 0.16`), tiradores cromados tubulares gruesos y vierteaguas de inox debajo. Verificado en `vistas.jpg` (1, 2) y `detalle.jpg` (4).
8. **Cubierta telescópica Z de acero inoxidable**: 7 láminas escalonadas con rascadores oscuros cubriendo la cara delantera de la columna. Verificado en `detalle.jpg` (1, 2, 4).
9. **Chapas inclinadas y sinfín de virutas**: bandejas inclinadas hacia la canaleta delantera, sinfín helicoidal y motor lateral. Verificado en `vistas.jpg` (3).
10. **Chimenea inclinada de descarga de virutas a la izquierda**: tubo inclinado y caperuza en el lateral izquierdo dentro de `x >= -1300`. Verificado en `vistas.jpg` (3, 6).
11. **Carrusel paraguas horizontal de 20 herramientas (sin brazo)**: disco horizontal sobre Z (`carousel` en `[-690, 0, 1395]`), 20 horquillas radiales en `r = 290`, #0 en `+X`, abiertas hacia fuera, abrazando la ranura en V (`z = -20`). Todo lo de `r > 95 mm` está por debajo de `z = -5`. Verificado en `vistas.jpg` (3, 4) y `detalle.jpg` (2, 3).
12. **Anillo negro inferior del carrusel**: cilindro negro bajo el cubo central con pernos, como en `yt-umbrella-1.jpg`. Verificado en `detalle.jpg` (2).
13. **Capota blanca curva y carro deslizante (`changer` + `shuttle`)**: puente fijo horizontal en X anclado a la columna con guías y husillo (`changer`), carro colgante con capota blanca curva, tapa carbón y motor de indexación (`shuttle`) que se desliza `+400 mm` hasta `x = -290`. Verificado en `vistas.jpg` (4) y `detalle.jpg` (2, 3).
14. **Nariz del husillo delgada y manguera azul**: debajo de `z = 105` solo la nariz (`r <= 53.2 mm`) y las 4 boquillas apuntando a `[0, 0, -120]` con salidas exactas en `[±64, ±64, 6]`; manguera azul flexible lateral. Verificado en `detalle.jpg` (1, 2) y poses 8–13 sin choques.
15. **Ventanas laterales, LED interior y armario eléctrico trasero**: sin techo sobre la zona de trabajo, barras LED interiores, ventanas oscuras en ambos laterales, armario eléctrico trasero con puertas, rejillas y seccionador rojo. Verificado en `vistas.jpg` (3, 5, 6).

## Vueltas de revisión
1. **Vuelta 1**: Rehízo `piezas.mjs` y `modelo.mjs` con 14 nodos del contrato actual (sin `arm` ni `pocket`), paleta VF-2 consolidada, carrusel paraguas 20T, `changer`/`shuttle` en X, torre de columna y cubiertas telescópicas Z. Primer resultado: 63 mallas (`> 60`).
2. **Vuelta 2**: Reasignación de alias de materiales en `front`, `head` y `enclosure` para bajar exactamente a **60 mallas**. `ver-maquina.mjs` detectó 6 límites/choques menores: chimenea izquierda (`-1351`), tiradores de puertas (`-840`), `shuttle` X (`110`), `shuttle`/`changer` (husillo Y), `head`/`base` (torre adelantada) y `holder`/`carousel` (horquilla en pose 4). Se corrigieron los 5 primeros y se refinó la estética del panel NGC y los soportes de los estantes.
3. **Vuelta 3**: Diagnóstico con `three-mesh-bvh` del choque `holder`/`carousel`: se detectó un lazo invertido (`Math.PI + a` en lugar de `Math.PI - a`) en el arco en U de la horquilla que cruzaba la cuerda sobre el cono. Corregido a `Math.PI - a` con radio uniforme `33.0 mm` (libra brida `31.65` y bloque `dog` `31.4`). Resultado: **`CUMPLE`**.
4. **Vuelta 4**: Ajuste visual final tras revisar `vistas.jpg` y `detalle.jpg`: refuerzo del anclaje derecho del panel NGC y elevación ligera de la chimenea de virutas izquierda (ajustada a `x >= -1294.1` dentro de `-1300`). Verificación final: **`CUMPLE`**.

## Notas sobre límites de `ficha.json`
- Con `door_l` abriendo `-480 mm` en X (`x ∈ [-993, -487]`, `y ∈ [-830, -740]`, `z ∈ [719, 1989]`), el estante/bandeja frontal izquierdo clásico de la VF-2 no puede sobresalir por delante de `y = -740` en esa franja; se ha repartido entre el canto izquierdo exterior (`x <= -1004`) y la bandeja inferior por debajo de `z = 715` para cumplir las poses sin choques.
- Igualmente, el panel NGC se monta a partir de `x >= 1030` para librar `door_r` abierta (`x <= 993`).

## Métricas finales (`node ver-maquina.mjs haas/modelo.glb`)
- Resultado: **CUMPLE** (`fallos: []`)
- Triángulos totales: **108.168** (límite 150.000)
- Mallas: **60** (límite 60)
- Materiales: **13**
- Tamaño GLB: **3.810 kB** (límite 6.000 kB)
- `holder`: **1.984 tris** (límite 3.500)
- Límites por nodo: todos dentro de `ficha.json` (`base` z=0..2594, `enclosure` x=-1294.1..939, `door_l`/`door_r` y=-827.1..-745, `shuttle` x=-326..88 z=94..554, `carousel` r<=316.8 z=-56..88, `head` x=±189 y=-184..391.5 z=0.6..754).

## Qué no se pudo probar aquí
- Solo se validó con `ver-maquina.mjs` (estático por poses); no se ha probado la animación continua en el visor completo de Agent3D con virutas y refrigerante en marcha.


## Segunda ronda (`CORRECCIONES.md`)
Rehecha la proporción, envolvente, alas, panel, torre del cabezal, carrusel, interior, salida de viruta y trasera comparando `vistas.jpg` y `detalle.jpg` contra `01-vf2-front-phillips.jpg`, `02-vf2-2022-cncbul.jpg`, `03-vf2-kdmach.jpg` y `05-vf2-premier-front.jpg`:

1. **Proporción ancha y baja**: `enclosure` y `front` a `2250 mm` de ancho y `z = 1800 mm` de altura; puertas correderas `door_l`/`door_r` bajadas a `z ∈ [783, 1747]`.
2. **Puertas ocultas tras las alas**: alas frontales claras (`x ∈ [-1125, -510]` y `[510, 1125]`) adelantadas en `y ∈ [-936, -838]`, con bolsillo interior libre (`y ∈ [-838, -732]`) para que las puertas (`y ∈ [-825.6, -746]`) entren al abrirse `480 mm` y borde inferior oscuro.
3. **Panel de mandos NGC sobre el ala derecha**: pegado a la cara del ala (`x ≈ 560..1010`, `z ≈ 1000..1750`), ligeramente inclinado hacia el operario (`yaw = -0.10`), con pantalla grande superior, teclado completo, columna izquierda (Power On/Off, E-Stop sobre amarillo, volante MPG, Cycle Start/Feed Hold), bandeja inferior con ranuras y manguera negra colgando.
4. **Ala izquierda**: chapa clara con estante estrecho superior para portaherramientas, bandeja grande a media altura con laterales trapezoidales y frente inclinado, y manguera de aire rizada negra en espiral.
5. **Torre del cabezal**: movida a `head` como una sola pieza lisa gris oscuro (`~374 mm` de ancho, `z ∈ [148, 1136]` local), naciendo sobre la nariz del husillo. Eliminados la caja con rejilla, el motor cilíndrico visto y la torre falsa de `base` (columna contenida en `z <= 1828`).
6. **Zócalo en dos tramos**: inferior retraído (`z = 2..114`), superior con esquinas en chaflán (`z = 114..518`), faldón delantero bajo las puertas y patas niveladoras visibles en `z = 0`.
7. **Salida de viruta rectangular izquierda**: tubo rectangular oscuro inclinado (`x >= -1294.6`, dentro del límite `-1300` de `enclosure`) con boca mirando hacia abajo.
8. **Tambor blanco del carrusel en `shuttle`**: radio exterior `338` / interior `326`, `z ∈ [-40, 125]` respecto a los conos, cerrado por izquierda, frente, atrás y tapa superior (`z ∈ [125, 139]`), abierto solo hacia el husillo (`x <= 90.4 <= 93`). Sin disco flotante debajo y sin choque con `carousel` ni `head`.
9. **Interior**: cubierta telescópica Z ancha (`396 mm`, 8 láminas escalonadas), paredes laterales claras inclinadas hacia el canal de viruta y faldón frontal cubriendo la bancada.
10. **Trasera**: armario eléctrico claro a la derecha con rejillas y seccionador rojo, columna oscura sobresaliendo en el centro y depósito bajo de refrigerante con bomba.
11. **Sin rectángulos rojos lisos**: sustituidos por franjas rojas finas discretas; sin marcas, logotipos ni texto.

### Vueltas de la segunda ronda
- **Vuelta 1**: Reconstrucción completa de `piezas.mjs` y `modelo.mjs` + alias `tealAccent: shellCharcoal` para bajar de 61 a **58 mallas**. Corrección de límites (`chuteTube`, `door_l/r`, `towerGeo`, `drumGeo`, `roofGeo`, `ledHousing`, `addCubiertaTelescopicaZ`). Resultado: **`CUMPLE`**.
- **Vuelta 2**: Revisión visual frente a fotos 01, 02, 03 y 05: corregidos los laterales trapezoidales invertidos de la bandeja izquierda (`extruirX` sin `rotateZ`), espiral limpia de la manguera de aire, salida de viruta más definida (`x >= -1294.6`), topes rojos más bajos y rebaje de la columna de `base` (`z <= 1828`) para dejar una sola torre protagonista (`head`). Resultado: **`CUMPLE`**.
- **Vuelta 3**: Ajuste final del faldón interior de bancada, grosor de la manguera rizada (`6.2 mm`) y avance ligero de la salida de viruta (`y = -370`). Resultado final: **`CUMPLE`**.

### Métricas finales (segunda ronda)
- Resultado: **`CUMPLE`** (`fallos: []`)
- Triángulos totales: **108.948** (límite 150.000)
- Mallas: **58** (límite 60)
- Materiales: **12**
- Tamaño GLB: **3.821 kB** (límite 6.000 kB)
- `holder`: **1.984 tris** (límite 3.500)
- Límites clave: `base` `z ∈ [0, 1948]`, `enclosure` `x ∈ [-1294.6, 1137], z ∈ [30, 1801]`, `front` `x ∈ [-1133, 1133], y ∈ [-1189.8, -560], z ∈ [2, 1822]`, `door_l/r` `y ∈ [-825.6, -746], z ∈ [775, 1758]`, `head` `x ∈ [-189, 189], z ∈ [0.6, 1136]`, `changer` `x ∈ [-1065, -256], z ∈ [1545, 1786.5]`, `shuttle` `x ∈ [-340, 90.4], z ∈ [-40, 349]`.

## Tercera ronda: detalle y uso en la aplicación
- Cubiertas telescópicas también en X e Y, boquillas con más tramos, bloque del refrigerante programable, faldón y placa del cabezal, aletas del motor y tambor de chapa fina con reborde.
- `ver-maquina.mjs`: **`CUMPLE`**, **122.540** triángulos (límite 150.000) y **59** mallas (límite 60). El `vertical.glb` de la aplicación sale de este `modelo.glb` con `empaquetar.mjs`.
- Solo parte de las mallas trae coordenadas de textura (`shellCharcoal`, ninguna). La aplicación las calcula al cargar (`boxUv` en `plugins/cnc/vertical.ts`); no hace falta añadirlas aquí.
- El carrusel enseña las herramientas del programa. Algunos huecos libres llevan un portaherramientas vacío, nunca una herramienta que el programa no usa.
- Vista en marcha en la aplicación: corte con refrigerante, viruta y cambio de herramienta.
