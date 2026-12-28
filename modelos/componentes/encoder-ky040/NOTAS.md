# encoder-ky040 — Módulo de encoder rotativo incremental KY-040

## Verificación
- Resultado de `node modelos/ver-componente.mjs modelos/componentes/encoder-ky040/modelo.glb`: **CUMPLE**
- Triángulos: **9 632** (tope `30 000`)
- Mallas: **11** (tope `12`)
- Tamaño: **381 kB** (tope `900 kB`)
- Caja envolvente (mm): `[-19.6, -9.25, -1.15]` a `[13.1, 9.25, 28.1]`

## Vueltas y correcciones
1. **Vuelta 1**: silueta completa (PCB negra `26,2 × 18,5 × 1,6 mm`, cuerpo EC11 con pestañas, casquillo roscado M7, eje en D `Ø6 × 15 mm`, 5 pines acodados, `R2`/`R3` pobladas y `R1` sin poblar). Defectos: `R2`/`R3` solapaban resistencias y `CLK`/`DT`; unión del codo de los pines algo brusca; pads de los agujeros grandes cerca de los pines traseros del EC11.
2. **Vuelta 2**: se añadió soldadura superior en los 5 pines, pads inferiores en las pestañas del EC11, se redujo `padR` de los agujeros a `2,05 mm` y se separaron `R2`/`R3`/`R1`. Defectos: `R3` rotada caía sobre una vía; solape mínimo de la esquina del tramo vertical con el codo; `CLK..+` quedaban cerca de las soldaduras.
3. **Vuelta 3**: se ajustó la alineación exacta del codo 90°, se rebajó el menisco superior, se recolocó la vía y se puso `R3` horizontal legible junto a `R1` y `R2`. **CUMPLE** limpio en ambas láminas.

## Medidas oficiales vs estimadas
- Oficiales/referenciadas: PCB `26,2 × 18,5 × 1,6 mm`, paso de pines `2,54 mm`, cuerpo EC11 `~11,7 × 11,7 mm`, casquillo roscado `M7 × 0,75 mm`, eje en D `Ø6,0 mm` × `15,0 mm` (Alps Alpine EC11E, Addicore).
- Estimadas (`assumed`): posición exacta de los dos agujeros de `Ø2,8 mm` en el extremo `+X`, recorrido exacto de pistas y ubicación exacta de `R1`/`R2`/`R3`.

## Serigrafía y detalle
- Cara superior: `CLK`, `DT`, `SW`, `+` (documentado como `VCC` en `ficha.json`), `GND`, `R1` (sin poblar), `R2`, `R3`, `10K`.
- Cara inferior: `CLK DT SW + GND` y meniscos de soldadura cóncavos en los 5 pines, 2 pestañas de anclaje y 5 terminales del EC11.
- Nodo móvil: `eje` gira `0..360°` en `+Z` sin colisión.
- Sin marcas ni logotipos comerciales.

## Electrónica
> **Nota sobre fabricante**: no existe un documento único de fabricante para el módulo genérico KY-040. Se cotejan la hoja de la familia EC11 ([Alps Alpine EC11E](https://tech.alpsalpine.com/e/products/detail/EC11E15244B2/)), la especificación del módulo ([HandsOn Technology PDF](https://www.handsontec.com/dataspecs/module/Rotary%20Encoder.pdf)) y la ficha técnica dimensional ([Addicore KY-040](https://www.addicore.com/products/ky-040-rotary-encoder-module)). Los datos propios del clon genérico llevan marca `assumed`.

- **Tipo**: encoder rotativo incremental **mecánico** con contactos deslizantes (EC11) y pulsador momentáneo SPST integrado en el eje.
- **Tensión de alimentación (`+` / `VCC`)**: `3,3 V – 5 V CC` (alimento para las pull-up; el EC11 es pasivo con valor nominal máx. `10 mA @ 5 V CC`).
- **Corriente**: `< 0,5 mA` por canal activo con pull-up interna de `10 kΩ` a `5 V` (`assumed`).
- **Orden de pines** (de izquierda a derecha mirando la cara de componentes con los pines saliendo hacia `-X`, o `+Y → -Y` en el modelo):
  1. `CLK` (canal **A**, salida digital con pull-up de `10 kΩ` a `VCC`).
  2. `DT` (canal **B**, salida digital con pull-up de `10 kΩ` a `VCC`).
  3. `SW` (pulsador a `GND`, normalmente **sin** pull-up poblada en `R1` en el KY-040 clásico — `assumed`: activar `INPUT_PULLUP` en el MCU).
  4. `+` (`VCC` en `ficha.json`, alimentación `3,3–5 V` de las resistencias pull-up).
  5. `GND` (común `C` del encoder y un extremo del pulsador `SW`).
- **Salida**: contactos a masa con **resistencias pull-up de `10 kΩ`** en `CLK` (`R2`) y `DT` (`R3`). No es push-pull activo sino conmutador mecánico a `GND` con pull-up externa en placa.
- **Cuadratura (desfase A / B)**: código Gray de 2 bits, desfase de **90° eléctricos**.
  - **Giro horario (CW)** visto desde la punta del eje: `CLK` (A) cambia/baja a `LOW` **antes** que `DT` (B) (A adelanta a B).
  - **Giro antihorario (CCW)** visto desde la punta del eje: `DT` (B) cambia/baja a `LOW` **antes** que `CLK` (A) (B adelanta a A).
- **Impulsos por vuelta y cuentas** (no hay reductora: relación `1:1`):
  - Variante habitual del KY-040: **20 muescas (detents) / 20 impulsos por vuelta** (`assumed` según lote; otros lotes EC11 montan **30 muescas / 15 pulsos** o **30 muescas / 30 impulsos**).
  - Para **20 impulsos/vuelta (PPR)**: decodificación `×1` = `20` cuentas/vuelta, `×2` = `40` cuentas/vuelta, `×4` = `80` cuentas/vuelta.
  - Para **15 pulsos / 30 muescas (EC11E15)**: `×1` = `15`, `×2` = `30`, `×4` = `60` cuentas/vuelta.
- **Peso aprox.**: `~9–11 g` (`assumed`).

## Lo más flojo que queda
- En el dorso (`detalle.jpg` abajo-izquierda), una vía pequeña coincide parcialmente con la letra `C` de `CLK`.
- Los lotes reales del KY-040 varían entre 20 y 30 muescas por vuelta y en ocasiones traen `R1` poblada; se ha documentado ambas posibilidades.
