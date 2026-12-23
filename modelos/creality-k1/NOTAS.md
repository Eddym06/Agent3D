# Notas técnicas — Modelo 3D tipo Creality K1

## Medidas reales (de `ficha.json`)
- **Estructura y volumen útil**: `corexy` cerrada, cama `220 × 220 × 250 mm`.
- **Envolvente objetivo**: `355 × 355 × 480 mm` en `ficha.json` (marcada como estimada en la ficha). El modelo final mide `X [-179.7, +179.7]` (`359,4 mm`), `Y [-198.8, +208.1]` (`406,9 mm` incluyendo consola inclinada de pantalla frontal, tirador de puerta y soporte compacto trasero de bobina/sensor) y `Z [0, 480.3 mm]`.
- **Saliente libre de la boquilla**: `4,0 mm` (punta exacta en `z = 0`, calcetín de silicona desde `z = 4,65 mm` con bisel `0,4 mm`, frente central despejado para ver boquilla, calcetín y aletas del disipador desde delante y desde `35°` arriba).
- **Altura mínima del puente (`beam`)**: `>= 45,0 mm` (`min.z = 49,0 mm` en el modelo).
- **Arquitectura tipo Creality K1**: bastidor oscuro redondeado de aluminio fundido con cuatro pilares en escuadra, zócalo inferior con pantalla táctil frontal inclinada y puerto USB, puerta frontal de vidrio transparente con bisagras exteriores a la izquierda y tirador vertical a la derecha, paneles laterales transparentes con juntas perimetrales y tornillería, tapa superior acrílica transparente elevada con asa frontal, tres torres Z (dos laterales y una trasera central con husillos T8 y varillas lisas), doble varilla lineal de acero pulido apilada en el eje X, varillas lineales Y con correas GT2 rectas, dos motores CoreXY colgando bajo el bastidor trasero, ventilador auxiliar lateral derecho con carcasa exterior de rejilla, cámara interior frontal izquierda, tira LED superior cálida y panel trasero sólido con ventilador de extracción de 7 aspas, soporte de bobina, sensor de filamento, toma IEC, interruptor rojo, Ethernet y USB.

## Medidas estimadas y decisiones de diseño
- **Altura de la cama arriba del todo (`F = 335,0 mm`)**: estimada dentro de la envolvente de `480 mm` para asegurar recorrido completo de `250 mm` (`335 - 250 - 18,9 = 66,1 mm`, `+8,1 mm` libres sobre el suelo interior en `58,0 mm`), despejar la línea de visión rasante de `detalle.jpg` (borde inferior del marco superior frontal en `z = 428,0 mm`, `+7,1 mm` sobre el punto más alto del cabezal en `420,9 mm`) y centrar el cabezal y la boquilla en el encuadre.
- **Cama (`plate`)**: chapa PEI texturizada de `230 × 230 mm` (cara superior exacta en `z = 0`) con lengüeta frontal hasta `y = -122,1 mm`, base magnética, cama de aluminio y bastidor en H con tres brazos en voladizo (`plateMinZ = -18,9 mm`).
- **Tolerancia para `ver.mjs` en torres Z**: como `ver.mjs` comprueba los vértices de `base` contra el AABB completo de `plate` y del barrido de `head`, los tres brazos de `plate` terminan en `X = ±139,0 mm` y `Y = +136,0 mm` con semibrida de latón, mientras que las torres Z se ubican justo por fuera (`X = ±148,5 mm`, `Y = +145,5 mm`; con cojinete superior `r = 7,4 mm` quedan `+2,1 mm` libres fuera del AABB de `plate` y `Z <= 338,6 mm < 340,0 mm` bajo el barrido de `head`).
- **Cabezal (`head`)**: envolvente compacta `X [-25,8, +25,8]`, `Y [-23,9, +21,3]`, `Z [0, 85,9]`; tapa frontal abombada (`tapaAbombada`) retrasada para que el aro biselado y la turbina de 7 aspas queden visibles con profundidad real sin quedar ocultos tras el domo.
- **Paleta y vidrios**: `crearMaterialesOscuros()` del kit (grafito neutro sin dominante azulada) y `glassClear` (`0xe6e8ea`, `opacity: 0,12`, `depthWrite: false`) para lectura nítida del interior en fondo claro y oscuro.

## Comprobación numérica de holguras (sin colisiones en todo el recorrido)
- **`plate` vs `base` (`z ∈ [0, 250]`)**: `0` impactos (muestreo de aristas y vértices).
  - Suelo cámara (`58,0`) → parte baja de cama en `z = 250` (`66,1`): **`+8,10 mm`**.
  - Brazos laterales (`139,0`) → cojinete Z (`141,1`): **`+2,10 mm`**.
  - Brazo trasero (`136,0`) → cojinete Z (`138,1`): **`+2,10 mm`**.
  - Brazo trasero (`136,0`) → cuerpo de motores traseros (`139,5`): **`+3,50 mm`**.
  - Tobera del ventilador auxiliar (`141,5`) → brazo lateral (`139,0`): **`+2,50 mm`**.
- **`head` vs `base` (`x, y ∈ [-110, 110]`)**: `0` impactos.
  - Parte superior de motores traseros (`334,0`) → `F + 5` (`340,0`): **`+6,00 mm`**.
  - Punto más alto del cabezal (`420,9`) → marco superior (`428,0`): **`+7,05 mm`**.
  - Vértices bajo `z = 3,94 mm` con `r > 6 mm`: **`0`**.
- **`beam` vs `base` (`y ∈ [-110, 110]`)**: dentro del volumen barrido solo aparecen las varillas lineales Y (`x = ±155,5, z = 398,0`) y los tramos rectos de correa GT2 (`x = ±148,0, z = 396/404`) que guían y arrastran el carro. **Cero** colisiones contra soportes, poleas, motores, paredes, marco ni torres Z:
  - Extremo frontal de `beam` (`-128,8`) → soporte delantero (`-137,0`): **`+8,20 mm`**.
  - Extremo trasero de `beam` (`+128,8`) → soporte trasero (`+137,0`): **`+8,20 mm`**.
  - Extremo frontal de `beam` (`-128,8`) → polea loca delantera (`-139,8`): **`+11,00 mm`**.
  - Extremo trasero de `beam` (`+128,8`) → polea motriz trasera (`+150,5`): **`+21,70 mm`**.
  - Cara exterior de `beam` (`±165,5`) → retorno exterior GT2 (`±167,1`): **`+1,60 mm`**.
  - Parte baja de `beam` (`384,0`) → largueros/torres Z (`338,95`): **`+45,05 mm`**.
  - Parte alta de `beam` (`415,9`) → tira LED (`427,0`) / marco (`428,0`): **`+11,12 mm` / `+12,12 mm`**.
- **Resultado validado con `ver.mjs`**: **CUMPLE** (`89.830` triángulos, `45` mallas, `22` materiales, `4.160 kB`).

## Qué quedó flojo o mejorable
- **Tubo PTFE móvil y cadena portacables**: como los cuatro nodos del simulador se trasladan de forma rígida, no se modeló el tramo flexible largo de PTFE ni la cadena portacables entre el mamparo trasero y el cabezal; se dejó un lazo corto fijo dentro de la cámara trasera y el racor superior en el cabezal.
- **Portabobina exterior**: se modeló solo el brazo corto de anclaje trasero para mantener la profundidad contenida cerca de los `355 mm` nominales.
- **Pantalla táctil y controles**: sin texto, iconos ni logotipos por requisito del catálogo.
- **Regla de `addCorreaGT2Y` del kit**: las correas de `corexy` son verticales (dientes hacia `±X`), mientras que `addCorreaGT2Y` genera dientes hacia `+Z`, por lo que las correas laterales se construyeron como bandas verticales lisas.
