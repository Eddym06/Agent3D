# motor-tt

## Verificación
- `node componentes/motor-tt/modelo.mjs` → OK
- `node ver-componente.mjs componentes/motor-tt/modelo.glb` → **CUMPLE** (`fallos: []`)
- Triángulos: **14 084** (máx. 25 000)
- Mallas: **11** (máx. 12: 10 en `body`, 1 en `eje`)
- Peso: **761 kB** (máx. 1 000 kB)
- Caja: `x [-16.5, 53.5]`, `y [-11.22, 11.22]`, `z [-27.3, 9.3]` (dentro de `limites`)
- Giro del nodo `eje` (0–360° en Z): sin colisiones.

## Medidas del plano (`ficha.json`)
Reductora (`x -11.7..25.3`, `y ±11.22`, `z -18.6..0`, radio `3 mm` solo en el lado de la oreja), junta en `z = -9.3`, oreja (`x -16.5..-11.7`, `y ±2.5`, `z -10.7..-7.9`, agujero `Ø3` en `[-14, 0]`), cuello amarillo (`x 25.3..36.5`, `Ø22.4` en Y, planos en `z = -17.0` y `-1.6`), motor (`x 36.5..50.5`, `y 20.38`, `15.1` entre planos, tapa negra hasta `53.5`), dos agujeros pasantes M3 en `[19.85, ±8.8]`, dos tornillos hundidos en `[22.55, ±6.37]`, tope trasero `Ø4 × 1.92` en `[11.25, 0]`, eje blanco `Ø5.4` con planos `3.7` y agujero central `Ø1.95` en ambas puntas (`z -27.3..9.3`), pines `M1` `[52, -7, -9.3]` y `M2` `[52, 7, -9.3]`.

## Estimado
- Textura de grano sutil (`32×32`) en `roughnessMap` para el plástico amarillo satinado.
- Forma de la tapa trasera negra, nervio central y ranuras de ventilación del motor (basado en `motor-130`).
- Geometría exacta del fleje transparente en U (dos alas traseras que rodean el resalte central) y de los salientes de retención del cuello.
- Longitud y curvatura de los muñones de cable (negro en `M1`, rojo en `M2`) y gotas de soldadura.
- Biseles de carcasa (`0.28 mm`), cuello (`0.22 mm`), oreja (`0.14 mm`) y extremos del eje (`0.14 mm`).

## Qué quedó flojo
- El puente trasero del fleje transparente se divide en dos alas rectas con un escalón visible junto al nervio central de la tapa negra, en lugar de una sola tira continua moldeada al contorno.
- Los dos alojamientos hexagonales traseros de los tornillos de cierre son cavidades oscuras simples sin tuerca metálica en el fondo.
- Los muñones de cable son muy cortos para respetar el límite `x <= 53.6` de la ficha.
