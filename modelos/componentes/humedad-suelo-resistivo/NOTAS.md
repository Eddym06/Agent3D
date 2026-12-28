# humedad-suelo-resistivo

Sensor resistivo de humedad de suelo compuesto por la sonda de horquilla (`YL-69`, `60 × 20 × 1,6 mm`) y la placa comparadora con `LM393` (`FC-28` / `YL-38`, `30 × 14 × 1,6 mm`), potenciómetro de ajuste y dos LED indicadores (`led_pwr` y `led_do`).

## Verificación del modelo
- `node modelos/ver-componente.mjs modelos/componentes/humedad-suelo-resistivo/modelo.glb`: **CUMPLE** (tras 3 vueltas).
- Presupuesto: `7 556` triángulos, `12` mallas, `378 kB` (límite: `30 000` tris, `12` mallas, `900 kB`).
- Sin marcas ni logotipos comerciales; referencias técnicas (`YL-69`, `FC-28`, `LM393`, `SOIL PROBE`, `SOIL SENSOR`, `VCC`, `GND`, `DO`, `AO`, `PWR`, `DO`).

## Vueltas y correcciones
1. **Vuelta 1**: las franjas metálicas traseras de la horquilla se voltearon en `Y` (`rotateX(Math.PI)`) sobresaliendo hacia `+Y`; la cabecera de 2 pines de la sonda miraba hacia atrás con `addTiraPinesAcodada`; los cables puente añadían ruido visual.
2. **Vuelta 2**: se corrigió la normal trasera con `rotateY(Math.PI)` y se simetrizaron las puntas metálicas; se creó `addHeaderPosY` para ambas cabeceras superiores (`+Y`); se dejaron ambas placas limpias lado a lado; se reubicaron las vías junto a `VCC`/`AO`.
3. **Vuelta 3**: se añadieron meniscos de soldadura en el dorso de la cabecera de 2 pines del `FC-28` y vías en los hombros de la horquilla `YL-69`.

## Medidas oficiales vs estimadas
- **Cotejadas (sin fabricante único)**: sonda `60 × 20 mm`, placa comparadora `30 × 14 mm` (electropeak.com y components101.com, `assumed`), comparador `LM393` SOIC-8 (Texas Instruments).
- **Estimadas (`assumed`)**: espesor PCB `1,6 mm`, separación entre ambas placas en la vista conjunta, posición exacta de los SMD y agujeros de montaje Ø3 mm (`tornillo_1` y `tornillo_2`).

## Electrónica
> **Nota:** no existe hoja de datos oficial de un fabricante único para el conjunto genérico YL-69/FC-28; se cotejan dos fuentes independientes (electropeak.com y components101.com) y la hoja oficial de Texas Instruments para el `LM393`.

- **Alimentación (`VCC`)**: `3,3 V` a `5 V DC` (rango interno del `LM393`: `2 V` a `36 V`, TI `https://www.ti.com/lit/ds/symlink/lm393.pdf`).
- **Consumo**: `~15 mA` a `35 mA` según humedad y LED encendidos (`assumed`).
- **Salida analógica (`AO`)**: `0` a `VCC` (tensión alta con suelo seco / baja resistencia de conductividad; tensión baja con suelo húmedo).
- **Salida digital (`DO`)**: salida del comparador `LM393` en colector abierto con resistencia pull-up a `VCC` (nivel alto `VCC` cuando supera el umbral seco, nivel bajo `~0 V` al detectar humedad según el potenciómetro).
- **Pines (cabecera de 4 pines hacia `+Y`, izquierda a derecha vista frontal)**:
  1. `VCC` — Alimentación (`3,3–5 V`).
  2. `GND` — Masa (`0 V`).
  3. `DO` — Salida digital comparada.
  4. `AO` — Salida analógica.
- **Pines de sonda (2 pines hacia `-Y`)**: sin polaridad (resistencia entre las dos puntas).

## Lo más flojo que queda
- No incluye los 2 cables Dupont hembra-hembra que unen físicamente la horquilla con la placa comparadora.
