# microfono

Módulo sensor de sonido con micrófono electret (tipo KY-037 / KY-038) sobre PCB roja de `15 × 35 × 1,6 mm`, con cápsula de aluminio Ø9,7 × 6,7 mm y frontal acústico oscuro mirando a `-Y`, potenciómetro multivuelta azul `3296W` con tornillo de latón, comparador `LM393` SOIC-8, 2 LED (`led_pwr`, `led_do`), taladro Ø3,0 mm (`tornillo_1`) y cabecera acodada de 4 pines (`AO`, `GND`, `VCC`, `DO`).

## Verificación del modelo
- `node modelos/ver-componente.mjs modelos/componentes/microfono/modelo.glb`: **CUMPLE** (tras 3 vueltas).
- Presupuesto: `5 250` triángulos, `12` mallas, `257 kB` (límite: `30 000` tris, `12` mallas, `900 kB`).
- Sin marcas ni logotipos comerciales; referencias técnicas (`LM393`, `SOUND SENSOR`, `MIC LM393`, `3.3-5V`, `AO`, `GND`, `VCC`, `DO`, `PWR`, `DO`).

## Vueltas y correcciones
1. **Vuelta 1**: `LM393` quedaba muy cerca del borde superior del `SOIC-8` en la vista 3/4; las 2 patas de la cápsula electret tenían holgura justa contra la trasera de la cápsula.
2. **Vuelta 2**: se subió `LM393` a `y = 5,5`, se añadió `MIC` junto a la zona del micrófono y se alargó ligeramente la entrada de las patas de la cápsula (`3,2 mm`).
3. **Vuelta 3**: verificación visual final en ambas caras (frente, dorso, fondo claro y oscuro) sin solapes ni artefactos.

## Medidas oficiales vs estimadas
- **Cotejadas (sin fabricante único)**: PCB `~35 × 15 mm`, taladro Ø3 mm, paso `2,54 mm` (electropeak.com y Joy-IT KY-037), comparador `LM393` (Texas Instruments).
- **Estimadas (`assumed`)**: espesor PCB `1,6 mm`, cápsula Ø9,7 × 6,7 mm y altura exacta del potenciómetro `3296W` (`10 mm`).

## Electrónica
- **Fuentes**: `LM393` TI (`https://www.ti.com/lit/ds/symlink/lm393.pdf`), Electropeak (`(dirección inexistente, sin verificar)`) y Joy-IT (`https://sensorkit.joy-it.net/en/sensors/ky-037`).
- **Alimentación (`VCC`)**: `3,3 V` a `5 V DC`.
- **Salidas**:
  - `AO`: señal analógica directa del micrófono electret (varía alrededor de un punto de reposo frente al ruido/palmadas).
  - `DO`: salida digital comparada por `LM393` (cambia de estado y enciende el LED `DO` al superar el umbral ajustado con el potenciómetro multivuelta `3296W`).
- **Pines (cabecera de 4 pines hacia `+Y`, izquierda a derecha vista frontal)**:
  1. `AO` — Salida analógica.
  2. `GND` (`G`) — Masa (`0 V`).
  3. `VCC` (`+`) — Alimentación (`3,3–5 V`).
  4. `DO` — Salida digital.
- **Uso típico**: detección de sonido, palmadas o umbrales acústicos (no calibrado como sonómetro en dB).

## Lo más flojo que queda
- El disco acústico frontal es liso en lugar de mostrar textura de malla/fieltro microperforado.
