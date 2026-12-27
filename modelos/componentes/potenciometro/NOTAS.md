# Potenciómetro rotativo de panel 16 mm, 10 kΩ (tipo WH148)

- **Resultado de verificación**: `CUMPLE`
- **Presupuesto**: `1 596` triángulos (tope 6 000), `5` mallas (tope 8), `73 kB` (tope 80 kB).
- **Caja**: `[-8,95, -11,90, -13,50]` a `[8,95, 8,95, 15,00]` mm.

## Medidas oficiales vs. estimadas
- **Con fuente** (hoja de datos WH148 16 mm: NZN Electronics / Handsontec / RHtec): cuerpo `Ø16,0–16,9 mm` (modelado `Ø16,5 mm`) × fondo `9,3–9,5 mm` (modelado `9,3 mm`), casquillo roscado `M7 × 0,75` de `6,5–7,0 mm` (modelado `6,5 mm`), eje `Ø6,0 mm` de `15,0 mm` totales desde el plano de montaje, paso de pines `5,0 mm`, giro total `300° ± 5°`.
- **Pines**: `pin_1` en `[-5,0, -10,8, -13,5]`, `pin_2` (cursor/wiper) en `[0, -10,8, -13,5]`, `pin_3` en `[5,0, -10,8, -13,5]`.
- **Movimiento**: nodo `eje` gira `[0, 0, 1]` de `-150°` a `+150°` (`300°`), verificado sin colisiones en todo el recorrido (`0..100 %`).
- **Estimado**: tuerca hexagonal M7 (10 mm entre caras, `2,1 mm` de grosor) y arandela (`Ø11,8 × 0,5 mm`), posición de pestañas de engarce y tetón antirrotación, ranura central de `1,0 mm` del eje partido y saliente de la placa fenólica con puntas hasta `z = -13,5 mm`.

## Evolución en 3 vueltas
1. **Vuelta 1**: caja metálica con 4 pestañas, tetón antirrotación, casquillo M7 con anillos de rosca, arandela, tuerca hexagonal, placa fenólica, 3 patas y eje giratorio partido (`1 608` tris, `74 kB`). Falló la distancia del metal de los pines (`0,60 mm` en la esquina de la pata de `1,15 mm` de ancho) y se detectó Z-fighting en el fondo metálico/fenólico y solape de las pestañas inferiores contra la placa fenólica.
2. **Vuelta 2**: se estrechó cada pata a `0,92 mm`, se remetió la tapa metálica trasera (`z = -H_BODY + 0,52`) para eliminar el Z-fighting, se reubicaron las pestañas laterales en `0, 90°, 180°` (despejando la placa fenólica) y se oscureció ligeramente `caja_metal` (`0xa8b0ba`) para contrastar mejor con la tuerca/arandela (`1 596` tris, `73 kB`, `CUMPLE`).
3. **Vuelta 3**: se separó el tetón antirrotación hasta `y = -7,55 mm` (con ancho `2,4 × 0,85 mm`) para dejar holgura visual clara respecto a la tuerca hexagonal M7.

## Qué quedó más flojo
- El eje partido no lleva estriado fino (knurling) de 18 dientes para no rebasar `80 kB`; las patas son tiras rectangulares sin el taladro típico de terminal para soldar cable.
