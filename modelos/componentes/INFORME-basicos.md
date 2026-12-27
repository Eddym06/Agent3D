# Informe: ocho piezas básicas

Las ocho piezas se generaron en `modelos/componentes/ID/` con `ficha.json`, `modelo.mjs`, `modelo.glb`, `NOTAS.md`, `vistas.jpg` y `detalle.jpg`. Todas pasan `node modelos/ver-componente.mjs modelos/componentes/ID/modelo.glb` en **`CUMPLE`**, con 3 vueltas de revisión visual por pieza. No se tocó `backend/`, ni se crearon `forma.forge`, ni se ejecutó `scripts/componente.py`, ni se hizo commit.

> Nota sobre direcciones web: las búsquedas de hojas de datos y planos se consultaron vía búsqueda web; no se descargó ni guardó nada de internet y no se inventó ninguna URL directa. Se citan las referencias exactas de fabricante/hoja de datos consultadas.

## Resumen numérico

| ID | Triángulos (tope) | Mallas (tope) | kB (tope) | Estado |
|---|---:|---:|---:|---|
| `resistencia` | 2 160 (6 000) | 6 (8) | 63 (80) | `CUMPLE` |
| `condensador` | 1 200 (4 000) | 5 (6) | 44 (80) | `CUMPLE` |
| `led` | 1 384 (4 000) | 3 (6) | 54 (80) | `CUMPLE` |
| `diodo` | 1 152 (4 000) | 3 (6) | 35 (80) | `CUMPLE` |
| `transistor` | 444 (4 000) | 3 (6) | 32 (80) | `CUMPLE` |
| `mosfet` | 708 (4 000) | 3 (6) | 47 (80) | `CUMPLE` |
| `boton` | 1 196 (4 000) | 4 (6) | 66 (80) | `CUMPLE` |
| `potenciometro` | 1 596 (6 000) | 5 (8) | 73 (80) | `CUMPLE` |

---

## Detalle por pieza

### 1. `resistencia` (axial 1/4 W, 220 Ω ±5 %)
- **Fuentes consultadas**: hoja de datos **Yageo CFR Series (CFR-25 normal 1/4 W)** (`L = 6,3 ± 0,5 mm`, `D = 2,4 ± 0,2 mm`, `d = 0,55 ± 0,05 mm`, paso formado M-type `P = 10,0 ± 1,0 mm`, consultada en resultados de SparkFun/DigiKey/Mouser) y norma **IEC 60062** (rojo, rojo, marrón, dorado).
- **Vuelta 1**: cuerpo en forma de hueso, 4 bandas separadas (`banda_1`..`banda_4`) y patas curvas (`4 216` tris, `106 kB` → falló por peso).
- **Vuelta 2**: reducción de segmentos radiales y axiales, reposición simétrica de `banda_1` y `banda_4` sobre los bulbos y mayor radio de curvatura (`2 160` tris, `60 kB`, `CUMPLE`).
- **Vuelta 3**: patas divididas en rectas de 1 segmento + curva Bezier de 8 segmentos para suavizar el codo a 90°, chaflán de corte en puntas y tono epoxi beis más cálido (`2 160` tris, `63 kB`).
- **Lo más flojo**: cuerpo de color liso sin textura de barniz; ligero facetado en el borde curvo de la banda dorada en primer plano.

### 2. `condensador` (electrolítico radial 100 µF 25 V)
- **Fuentes consultadas**: dimensiones estándar radial Ø6,3 × 11 mm 100 µF 25 V (Nichicon / Rubycon / Panasonic / Keltron, consultadas vía Mouser/Keltron): `D = 6,3 ± 0,5 mm`, `L = 11,0 ± 1,0 mm`, `P = 2,5 ± 0,5 mm`, `d = 0,5 ± 0,05 mm`.
- **Vuelta 1**: funda oscura con garganta inferior, tapa de aluminio, franja clara, 3 signos «−», junta de goma y patas desiguales (`1 164` tris, `41 kB`). Fallos visuales: tapa de aluminio con normales invertidas y franja clara en `-X` (opuesta a los «−»).
- **Vuelta 2**: tapa cerrada con `CylinderGeometry` y cruz de alivio visible; seguía invertido el signo de `rotateZ` de la franja (`1 160` tris, `43 kB`).
- **Vuelta 3**: corregido `rotateZ(Math.PI / 2)` para alinear franja clara, signos «−» y `pin_2` (cátodo) en `+X`, más tramos cónicos continuos en la garganta (`1 200` tris, `44 kB`).
- **Lo más flojo**: sin serigrafía `100µF 25V` en la funda (evitando texturas para no exceder `80 kB`); signos «−» como barras en relieve.

### 3. `led` (5 mm T-1 3/4 rojo difuso)
- **Fuentes consultadas**: dimensiones estándar de LED 5 mm T-1 3/4 (RS Online / Kingbright / Vishay / Leocom): cuerpo `Ø5,0 mm`, pestaña `Ø5,9 mm` con lado plano en cátodo, altura `8,6 mm`, paso `2,54 mm`, patas `0,5 × 0,5 mm`.
- **Vuelta 1**: lente translúcida `led_on`, pestaña con lado plano en `+X`, poste/yunque/dado interiores y patas desiguales (`1 360` tris, `55 kB`). Puntas cónicas invertidas/abiertas y dado algo elevado sobre el yunque.
- **Vuelta 2**: patas cuadradas cerradas con `BoxGeometry`, dado asentado en la repisa del yunque y mayor difusión/contraste apagado-encendido de `led_on` (`1 328` tris, `53 kB`).
- **Vuelta 3**: cilindro arrancando en `z = H_FLANGE` con faldón de `0,06 mm` (`1 384` tris, `54 kB`).
- **Lo más flojo**: leve anillo brillante en la costura entre cilindro y pestaña por solape de transparencia; sin hilo de oro interno.

### 4. `diodo` (rectificador axial DO-41 / 1N4007)
- **Fuentes consultadas**: **JEDEC DO-204AL / DO-41** (Vishay / onsemi 1N4007): `L = 4,10–5,21 mm`, `D = 2,00–2,70 mm`, `d = 0,71–0,86 mm`, montaje estándar `10,16 mm`.
- **Vuelta 1**: cuerpo epoxi negro con chaflanes, banda plateada en `+X` y patas gruesas dobladas (`960` tris, `31 kB`).
- **Vuelta 2**: banda del cátodo ensanchada (`0,80 mm`), desplazada hacia `+X` y más metálica (`metalness: 0.62`).
- **Vuelta 3**: cuellos de moldeo en salida de patas y orientación corregida del chaflán de punta (`1 152` tris, `35 kB`).
- **Lo más flojo**: sin marcado láser `1N4007` sobre el cuerpo negro.

### 5. `transistor` (NPN TO-92, P2N2222A)
- **Fuentes consultadas**: hoja de datos **onsemi P2N2222A** (Case 29-11 / JEDEC TO-226AA, **Style 17**): mirando cara plana (`-Y`) con patas hacia abajo (`-Z`), orden **`1=C`, `2=B`, `3=E`** de izquierda a derecha. Dimensiones: ancho `4,45–5,20 mm`, alto `4,32–5,33 mm`, fondo `3,18–4,19 mm`, pata `0,40–0,54 mm`.
- **Vuelta 1**: cuerpo en D con bisel, 3 patas C–B–E y rótulo `P2N / 2222A` desbordado en X (`±3,15 mm` > `±2,6 mm`) por usar `size` en lugar de `height` en `addSerigrafia`.
- **Vuelta 2**: ajuste fallido (aún usando `size`).
- **Vuelta 3**: corregido a `height` (`0,88` y `0,64 mm`), texto nítido y centrado en la cara plana (`444` tris, `32 kB`, `CUMPLE`).
- **Lo más flojo**: ligero facetado vertical en el dorso curvo extruido en primer plano.

### 6. `mosfet` (canal N TO-220AB, IRLZ44N)
- **Fuentes consultadas**: hoja de datos **Infineon (IR) IRLZ44N** (TO-220AB): mirando el frente marcado (`-Y`) con lengüeta arriba, orden **`1=G`, `2=D` (unido a lengüeta), `3=S`**. Dimensiones: ancho `10,29–10,54 mm`, espesor `4,20–4,69 mm`, altura total `14,84–15,24 mm`, lengüeta `1,14–1,40 mm`, agujero `Ø3,54–3,78 mm`, paso `2,54 mm`.
- **Vuelta 1**: cuerpo con muescas laterales, lengüeta con agujero Ø3,65 mm, patas escalonadas y rótulo `IRLZ44N / G D S` (`504` tris, `33 kB`). Escalón trasero de `backStep` visible y `G D S` mal espaciados respecto a las patas.
- **Vuelta 2**: eliminado `backStep` y alineados `G`, `D`, `S` exactamente en `x = -2,54, 0, +2,54 mm` (`492` tris, `33 kB`).
- **Vuelta 3**: descontado el bisel del ancho del cuerpo y de la lengüeta (`±5,20 mm` exactos) y añadido bisel de `0,06 mm` en la lengüeta y su agujero (`708` tris, `47 kB`).
- **Lo más flojo**: transiciones rectas (no redondeadas) en los hombros de las patas.

### 7. `boton` (pulsador táctil 6 × 6 mm, tipo Omron B3F-1000)
- **Fuentes consultadas**: hoja de datos **Omron B3F-1000**: base `6,0 × 6,0 mm`, altura `4,3 ± 0,2 mm`, recorrido `0,25 mm`, paso `6,5 × 4,5 mm`; **conexión interna SPST-NO**: `1–2` unidos y `3–4` unidos.
- **Vuelta 1**: base con `cajaRedondeada`, tapa metálica con cuello y 4 remaches, 4 patas en gancho y tecla móvil (`2 092` tris, `110 kB` → falló por peso).
- **Vuelta 2**: base con `ExtrudeGeometry` sin bisel y menos segmentos en tapa/cuello/remaches (`1 420` tris, `79 kB`, `CUMPLE`).
- **Vuelta 3**: ajuste de `curveSegments` para ganar margen de peso y remaches de 10 segmentos (`1 196` tris, `66 kB`).
- **Lo más flojo**: facetas visibles en el cuello metálico y remaches en primer plano.

### 8. `potenciometro` (rotativo de panel 16 mm, 10 kΩ, tipo WH148)
- **Fuentes consultadas**: hoja de datos **WH148** (NZN Electronics / Handsontec / RHtec): cuerpo `Ø16,0–16,9 mm × 9,3–9,5 mm`, rosca `M7 × 0,75` de `6,5–7,0 mm`, eje `Ø6,0 mm` de `15 mm`, paso `5,0 mm`, giro `300° ± 5°`. `pin_2` es el cursor.
- **Vuelta 1**: caja metálica con 4 pestañas, tetón antirrotación, casquillo M7 con filetes, arandela, tuerca hexagonal, placa fenólica, 3 patas y eje partido móvil (`1 608` tris, `74 kB`). Falló distancia del metal de pines (`0,60 mm`), Z-fighting en fondo metálico/fenólico y solape de pestañas inferiores.
- **Vuelta 2**: patas a `0,92 mm`, tapa trasera remetida (sin Z-fighting), pestañas laterales en `0, 90°, 180°` y contraste mejorado entre `caja_metal` y `rosca_metal` (`1 596` tris, `73 kB`, `CUMPLE`).
- **Vuelta 3**: tetón antirrotación desplazado a `y = -7,55 mm` (`2,4 × 0,85 mm`) para separarlo de la tuerca hexagonal M7.
- **Lo más flojo**: eje partido sin estriado fino (knurling) de 18 dientes y patas sin agujero de ojal.
