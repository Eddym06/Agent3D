# Informe de parecido — 13 componentes (+ 1 extra)

Revisión y ajuste geométrico de los 13 componentes pedidos en `ENCARGO-parecido.md` más el extra `pir-hc-sr501`. Todos generan `modelo.glb`, `vistas.jpg` y `detalle.jpg` con `CUMPLE` en `ver-componente.mjs`, respetan origen, ejes, tamaño de placa y posición/nombre de pines, y quedan por debajo de 80 000 triángulos y 900 kB una vez empaquetados con `modelos/empaquetar.mjs` (probado hacia una carpeta temporal fuera del repositorio para no tocar nada fuera de `modelos/componentes/`).

## Resumen de pesos y verificación

| ID | Triángulos | Mallas | GLB crudo | GLB empaquetado | Estado |
|---|---:|---:|---:|---:|---|
| `arduino-leonardo` | 15 208 | 19 | 869 kB | 441 kB | CUMPLE |
| `arduino-uno-r4-wifi` | 18 042 | 21 | 1 022 kB | 517 kB | CUMPLE |
| `arduino-nano` | 10 680 | 19 | 586 kB | 312 kB | CUMPLE |
| `arduino-mega` | 30 358 | 19 | 1 665 kB | 819 kB | CUMPLE |
| `esp32-c3-supermini` | 10 652 | 17 | 568 kB | 274 kB | CUMPLE |
| `esp32-cam` | 7 244 | 18 | 382 kB | 204 kB | CUMPLE |
| `esp32-devkit-v1` | 16 142 | 18 | 828 kB | 432 kB | CUMPLE |
| `esp32-s3-devkitc` | 16 986 | 19 | 872 kB | 435 kB | CUMPLE |
| `ir-obstacle-fc51` | 4 644 | 12 | 215 kB | 105 kB | CUMPLE |
| `line-tcrt5000` | 4 968 | 11 | 224 kB | 109 kB | CUMPLE |
| `light-ldr` | 4 128 | 11 | 201 kB | 97 kB | CUMPLE |
| `l298n` | 12 888 | 15 | 526 kB | 254 kB | CUMPLE |
| `mg90s` | 8 600 | 14 | 439 kB | 204 kB | CUMPLE |
| `pir-hc-sr501` (extra) | 6 420 | 11 | 281 kB | 135 kB | CUMPLE |

---

## Detalle por componente

### 1. `arduino-leonardo`
- **Qué cambió**: ATMEGA32U4-AU recto (0°, no 45°) movido a `(12.7, -9.65)` (x 47, y 17 sobre foto); un solo condensador electrolítico en `(-10.3, -17.65)`; retirado cristal grande HC-49 y puesto cristal SMD pequeño en `(13.7, 1.35)`; regulador SOT-223 en `(-18.3, -9.65)`; chip pequeño SOIC-8 en `(-13.3, 7.35)`; columna de 4 LED (`L`, `TX`, `RX`, `ON`) en `x = -25.3`, `y` de `-9.65` a `2.35`; ICSP 2×3 vertical en `(30.7, 1.35)`; serigrafía en `textura.py` actualizada para no taparse. Micro-USB se mantuvo en `y = 11.4` (`y = 38` sobre foto).
- **Referencia consultada**: https://docs.arduino.cc/hardware/leonardo/
- **Agujeros movidos/añadidos**: ninguno.
- **Qué sigue flojo**: las pistas decorativas de fondo en `pcb_top.rgba` siguen convergiendo ligeramente hacia la zona central antigua.

### 2. `arduino-uno-r4-wifi`
- **Qué cambió**: módulo ESP32-S3-MINI-1 reubicado abajo a la izquierda junto al jack (`x = -24.3, y = -5.65`), con zona de antena negra orientada hacia el borde izquierdo (`-X`); Renesas RA4M1 recto arriba a la derecha `(19.7, 9.35)`; matriz de 12×8 LED rojos inclinados (45° por LED) debajo en `(12.7, -7.65)`, ~28×18 mm; bobina gris en `(-5.3, -9.65)`; conector blanco Qwiic en `(31.7, -12.65)` con rótulo `QWIIC` despejado arriba; ICSP derecho en `(30.7, 1.35)`; tira 2×3 tumbada en `(-16.3, 14.35)` con pines apuntando a `-Y`; tira visual de 3 pines en `(-15.3, -23.65)` sin alterar `ficha.json`; botón RESET blanco en `(-28.3, 23.35)`. USB-C se mantuvo en `y = 11.4`.
- **Referencia consultada**: https://docs.arduino.cc/hardware/uno-r4-wifi/
- **Agujeros movidos/añadidos**: ninguno.
- **Qué sigue flojo**: la inclinación de la matriz se modeló rotando cada LED SMD 45°; en las fotos la rejilla global sigue ortogonal y algunos reflejos del encapsulado rojo se ven algo duros.

### 3. `arduino-nano`
- **Qué cambió**: ATMEGA328P (girado 45°) acercado al Mini-USB (`x = -2.2`); botón RESET ajustado a `x = 9.2`; los cuatro LED (`TX`, `RX`, `PWR`, `L`) colocados en columna en `x = 14.8` **entre el botón y el ICSP**, con sus rótulos en `textura.py` actualizados.
- **Referencia consultada**: https://docs.arduino.cc/hardware/nano/
- **Agujeros movidos/añadidos**: ninguno.
- **Qué sigue flojo**: los rótulos de los LED quedan muy pegados al contorno del pulsador RESET, aunque siguen legibles en la vista cenital.

### 4. `arduino-mega`
- **Qué cambió**: añadidos los dos agujeros de montaje interiores comprobados en el plano de referencia (`(66.04, 7.62)` y `(66.04, 35.56)` desde la esquina inferior izquierda → `[15.28, -19.03]` y `[15.28, 8.91]` en origen centrado); añadido el escalón/chaflán en el borde superior derecho (`megaShape()`); desplazado el texto `ANALOG IN` en `textura.py` para no quedar pisado por el agujero interior inferior.
- **Referencia consultada**: https://docs.arduino.cc/hardware/mega-2560-rev3/ (y coordenadas del plano Eagle documentadas en referencias comunitarias de `66.04 × 7.62` / `35.56 mm`).
- **Agujeros añadidos** (para ajustar `forma.forge`):
  - `tornillo_5`: `[15.28, -19.03, 1.6]` (Ø 3,2 mm)
  - `tornillo_6`: `[15.28, 8.91, 1.6]` (Ø 3,2 mm)
- **Qué sigue flojo**: el escalón del borde derecho es discreto (`1.6 mm`) para no invadir los pads de la doble fila `2×18`; las pistas de `pcb_top.rgba` son decorativas.

### 5. `esp32-c3-supermini`
- **Qué cambió**: chip ESP32-C3 QFN-32 girado 45° a `x = 4.5` (~16 mm del borde USB); botones `RST` y `BOOT` movidos a `x = -2.26` (~9 mm del borde USB), uno a cada lado (`y = ±4.2`); cristal dorado SMD colocado junto al chip en el lado del pin 21 (`x = 4.5, y = -4.6`); antena cerámica roja centrada y algo más marcada en el extremo `+X`; añadidas medias lunas doradas (castellations) al ras del canto (`y = ±9.0`, sin salirse del límite de `ficha.json`).
- **Referencia consultada**: https://www.studiopieters.nl/esp32-c3-supermini/ y https://lastminuteengineers.com/esp32-c3-supermini-pinout-reference/
- **Agujeros movidos/añadidos**: ninguno.
- **Qué sigue flojo**: las medias lunas doradas son macizas al ras del canto (sin vaciado semicircular en el núcleo FR-4).

### 6. `esp32-cam`
- **Qué cambió**: eliminada la antena dorada de la cara delantera (`+Z`); colocado el módulo ESP32-S en el dorso (`-Z`) hacia el extremo `+X` (contrario a la ranura microSD de `-X`), con su antena dorada de pista meander en ese borde del dorso; movido el LED flash blanco (`led_l`) a la esquina delantera `(15.8, -9.2)`.
- **Referencia consultada**: https://randomnerdtutorials.com/esp32-cam-ai-thinker-pinout/ y https://microcontrollerslab.com/esp32-cam-pinout-getting-started/
- **Agujeros movidos/añadidos**: ninguno.
- **Qué sigue flojo**: el conector coaxial u.FL se conserva en la cara delantera; la serigrafía del dorso no está texturizada con imagen propia aparte del grabado del blindaje.

### 7. `esp32-devkit-v1`
- **Qué cambió**: añadidos los cuatro agujeros de montaje en las esquinas (`Ø 2,0 mm`) con aro metalizado arriba y abajo y registrados en `marcas` de `ficha.json`; sustituida la antena dorada del módulo ESP-WROOM-32 por una antena oscura en zigzag sobre una zona de despeje gris oscuro (`antKeepout` + `antennaDark`).
- **Nota sobre fotos**: algunas revisiones/clones del DOIT ESP32 DevKit V1 (30 pines) no traen agujeros de montaje en las esquinas; se han añadido tal como pide el encargo dejando un margen limpio respecto a las tiras de 15 pines.
- **Referencia consultada**: https://www.espressif.com/sites/default/files/documentation/esp32-wroom-32_datasheet_en.pdf
- **Agujeros añadidos** (para ajustar `forma.forge`):
  - `tornillo_1`: `[-23.6, -11.6, 1.6]` (Ø 2,0 mm)
  - `tornillo_2`: `[-23.6,  11.6, 1.6]` (Ø 2,0 mm)
  - `tornillo_3`: `[ 23.4, -11.6, 1.6]` (Ø 2,0 mm)
  - `tornillo_4`: `[ 23.4,  11.6, 1.6]` (Ø 2,0 mm)
- **Qué sigue flojo**: el contraste de la antena oscura sobre fondo negro es sutil en la vista con fondo oscuro.

### 8. `esp32-s3-devkitc`
- **Qué cambió**: sustituida la antena dorada del módulo ESP32-S3-WROOM-1 por una antena oscura en zigzag sobre zona de despeje (`antKeepout` + `antennaDark`).
- **Referencia consultada**: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/esp32-s3-devkitc-1/user_guide.html
- **Agujeros movidos/añadidos**: ninguno.
- **Qué sigue flojo**: mismo detalle de contraste sutil de la antena oscura en la vista con fondo oscuro.

### 9. `ir-obstacle-fc51`, 10. `line-tcrt5000`, 11. `light-ldr`
- **Qué cambió (los tres comparten la misma disposición base)**:
  - Agujero de montaje movido junto a los pines, a ~7 mm del borde `-X`: `HOLE_X = -8.5` (`fc51`, `tcrt5000`) y `-8.55` (`ldr`), añadido como marca `tornillo_1` en `ficha.json` y `modelo.mjs`.
  - Un LED indicador a cada lado del agujero (`x = HOLE_X`, `y = ±4.6`).
  - Potenciómetro azul (`6,0 × 6,0 mm`) y comparador LM393 (`SOIC-8`) colocados **uno al lado del otro** a ~16 mm del borde (`x = 1.0`), cada uno ocupando una mitad del ancho (`y = +3.3` y `y = -3.3`).
  - Resistencias SMD y serigrafía (`PWR`, `DO`/`OUT`, `LM393`) reubicadas para no solapar.
- **Referencias consultadas**:
  - `ir-obstacle-fc51`: https://docs.sunfounder.com/projects/umsk/en/latest/01_components_basic/08-component_ir_obstacle.html
  - `line-tcrt5000`: https://www.vishay.com/docs/83760/tcrt5000.pdf
  - `light-ldr`: https://openkits-wiki.easyeda.com/en/coloreasyduino/module/sensor/photoresistance-sensor.html y https://lcsc.com/product-detail/Photoresistors_GL5528_C125627.html
- **Agujeros movidos** (para ajustar `forma.forge`):
  - `ir-obstacle-fc51` → `tornillo_1`: `[-8.5, 0, 1.6]` (antes en `[1.0, 0]`)
  - `line-tcrt5000` → `tornillo_1`: `[-8.5, 0, 1.6]` (antes en `[0.6, 0]`)
  - `light-ldr` → `tornillo_1`: `[-8.55, 0, 1.6]` (antes en `[0.6, 0]`)
- **Qué sigue flojo**: el potenciómetro se redujo ligeramente de `6,8` a `6,0 mm` para entrar holgado en la mitad de la placa de 14 mm de ancho.

### 12. `l298n`
- **Qué cambió**: dos condensadores electrolíticos grandes de Ø 8,4 mm (`r = 4.2, h = 10.5`) colocados entre el integrado L298N y las bornas inferiores de alimentación (`(-10.4, -6.4)` y `(-0.6, -6.4)`); reubicado el regulador SOT-223 (`78M05`) a `(8.6, -6.8)`; los 8 diodos de rueda libre redistribuidos en dos columnas de **4 a cada lado** del chip/disipador (`x = ±15.4`, `y = 6.6..15.0`).
- **Referencia consultada**: https://pinouthub.com/l298n-motor-driver-module-pinout/ (módulo rojo estándar con L298N, dos condensadores de filtro y 8 diodos rectificadores).
- **Agujeros movidos/añadidos**: ninguno.
- **Qué sigue flojo**: no se añadió banda blanca de polaridad vertical en los dos condensadores grandes (solo tapa de aluminio superior).

### 13. `mg90s`
- **Qué cambió**: carcasa cambiada de azul translúcido (`0x102e5e`) a negro/humo translúcido (`0x1a1c20`, opacidad `0.78`, material renombrado a `bodyBlack`), dejando ver el motor y los engranajes de latón internos.
- **Referencia consultada**: https://servodatabase.com/servo/towerpro/mg90s
- **Agujeros movidos/añadidos**: ninguno.
- **Qué sigue flojo**: los engranajes internos siguen siendo cilindros simplificados (no dentados).

### Extra: `pir-hc-sr501`
- **Qué cambió**: añadidos cuatro condensadores electrolíticos SMD en las esquinas del dorso (`(-12.2, 8.6)`, `(12.2, 8.6)`, `(-11.8, -7.8)`, `(13.4, -7.2)`).
- **Referencia consultada**: https://lastminuteengineers.com/pir-sensor-arduino-tutorial/
- **Agujeros movidos/añadidos**: ninguno.
- **Qué sigue flojo**: las cápsulas cilíndricas son de tamaño uniforme simplificado.

---

## Remate (`ENCARGO-parecido-2.md`)

### Punto 3 — Rótulos
- **`arduino-uno-r4-wifi`**: en `textura.py` se bajaron `POWER` y `ANALOG IN` a `y = -17.55` (y `bot_labels` a `y = -20.2`, fuentes `f_pin`/`f_grp` a `22 px`) para despejar por completo el marco inferior de la matriz 12×8 (`y = -16.65`).
- **`l298n`**: se reubicaron `OUT1`–`OUT4` en el canal rojo entre la borna azul y el L298N (`x = ±11.3`, `y = 2.05` / `-1.45`, `h = 0.64`, `stroke = 0.085`), evitando el recorte por el disipador y el condensador izquierdo.
- **`esp32-c3-supermini`**: se ajustó el cristal dorado SMD a `(5.15, -4.45)` con tamaño `2.5 × 1.9 mm` y se bajó la etiqueta `10` en `textura.py` a `y = -6.28` (`0.72 mm`) para eliminar el solape.
- **`line-tcrt5000`**: los cuatro rótulos del dorso (`AO`, `DO`, `GND`, `VCC`) se movieron de `x = -9.4` a `x = -4.2` para quedar completamente libres respecto al agujero `[-8.5, 0]`.
- **`pir-hc-sr501`**: revisado en `detalle.jpg` (vista inferior); `BISS0001` sale al derecho y legible, sin espejo.

### Punto 4 — Regeneración y láminas (`ver-componente.mjs`)
- `arduino-uno-r4-wifi`: **CUMPLE** (18 042 triángulos, 21 mallas, 1 019 kB bruto); rótulos `POWER` y `ANALOG IN` despejados en `vistas.jpg`.
- `l298n`: **CUMPLE** (12 888 triángulos, 15 mallas, 526 kB bruto); `OUT1`–`OUT4` visibles y separados en `vistas.jpg`.
- `esp32-c3-supermini`: **CUMPLE** (10 652 triángulos, 17 mallas, 568 kB bruto); `10` totalmente legible bajo el cristal en `vistas.jpg`.
- `line-tcrt5000`: **CUMPLE** (4 968 triángulos, 11 mallas, 224 kB bruto); `AO`, `DO`, `GND`, `VCC` despejados en el dorso de `vistas.jpg`.
- `pir-hc-sr501`: **CUMPLE** (6 420 triángulos, 11 mallas, 281 kB bruto); `BISS0001` correcto en `detalle.jpg`.
- Además se elevó la altura del potenciómetro en `ir-obstacle-fc51` (`4.4 → 4.9 mm`) y su `forma.forge` tras el aviso de altura de `componente.py`, volviendo a pasar `ver-componente.mjs` en **CUMPLE** (4 644 triángulos, 12 mallas, 215 kB bruto).

### Puntos 5 y 6 — Empaquetado en `frontend/src/plugins/electronics/library/` y `scripts/componente.py`

| Componente | GLB empaquetado | Redondeo máx. | `scripts/componente.py` | Notas |
|---|---:|---:|---|---|
| `arduino_leonardo` | 441 kB | 0.0005 mm | **CUMPLE** | 31 pines, 20.0 g, desvío máx. 2.1 mm |
| `arduino_uno_r4_wifi` | 514 kB | 0.0005 mm | **CUMPLE** | 31 pines, 25.0 g, desvío máx. 2.1 mm |
| `arduino_nano` | 312 kB | 0.0003 mm | **CUMPLE** | 30 pines, 7.0 g, desvío máx. 0.0 mm |
| `arduino_mega` | 819 kB | 0.0008 mm | **CUMPLE** | 85 pines, 37.0 g, desvío máx. 2.1 mm, 6 taladros en `forma.forge` |
| `esp32_c3_supermini` | 274 kB | 0.0002 mm | **CUMPLE** | 16 pines, 2.4 g, desvío máx. 0.1 mm |
| `esp32_cam` | 204 kB | 0.0003 mm | **CUMPLE** | 16 pines, 10.0 g, desvío máx. 0.7 mm |
| `esp32_devkit_v1` | 432 kB | 0.0004 mm | **CUMPLE** | 30 pines, 10.5 g, desvío máx. 0.1 mm, 4 taladros en `forma.forge` |
| `esp32_s3_devkitc` | 435 kB | 0.0005 mm | **CUMPLE** | 44 pines, 11.0 g, desvío máx. 0.1 mm |
| `ir_obstacle_fc51` | 105 kB | 0.0003 mm | **CUMPLE** | 3 pines, 3.0 g, 31.0 × 14.0 × 7.5 mm, desvío máx. 1.0 mm |
| `line_tcrt5000` | 109 kB | 0.0002 mm | **CUMPLE** | 4 pines, 3.0 g, desvío máx. 0.5 mm |
| `light_ldr` | 97 kB | 0.0002 mm | **CUMPLE** | 4 pines, 3.0 g, desvío máx. 0.5 mm |
| `driver_l298n` | 254 kB | 0.0003 mm | **CUMPLE** | 13 pines, 26.0 g, desvío máx. 1.0 mm |
| `servo_mg90s` | 204 kB | 0.0002 mm | **CUMPLE** | 3 pines, 13.4 g, eje articulado, desvío máx. 0.1 mm |
| `pir_hc_sr501` | 135 kB | 0.0002 mm | **CUMPLE** | 3 pines, 6.0 g, desvío máx. 0.0 mm |

Todos los 14 componentes quedaron empaquetados y verificados en **CUMPLE**.
