# Notas: mg90s

## Verificación
- **Estado**: `CUMPLE` (con `ver-componente.mjs`).
- **Triángulos**: 8 600 (máximo: 30 000).
- **Mallas**: 14 (máximo: 16).
- **Peso**: 439 kB en bruto / 204 kB empaquetado (tope 900 kB).
- **Caja**: `[-10.85, -6.24, -22.60]` a `[21.65, 6.24, 8.25]` mm.
- **Movimiento**: `eje` y `brazo` giran de `-90°` a `+90°` en Z sin colisiones.

## Medidas usadas (de `ficha.json`)
- Cuerpo: 22,8 × 12,2 × 22,5 mm (`z` de `-22,5` a `0`), centrado en `x = 5,4`.
- Orejas: largo 32,5 mm, `z` de `-6,5` a `-4,0`, agujeros ranurados de Ø 2,08 mm en `[-8,5, 0]` y `[19,3, 0]`.
- Torreta doble: eje principal en `(0, 0)` hasta `z = 4,0`, engranaje secundario en `x = 5,9` hasta `z = 3,05`.
- Eje estriado de latón: Ø 4,8 mm, 21 dientes, `z` de `4,06` a `6,0`.
- Brazo blanco de un lado: 19,0 mm desde el eje, 5 agujeros pasantes y tornillo superior Phillips en `z = 8,2`.
- Pines `GND`, `VCC`, `SIG` en `x = -7,5`, `z = -19,0`, con muñones marrón, rojo y naranja y puntas metálicas a `0,0 mm`.

## Medidas estimadas
- Separación entre los tres tramos de carcasa (`z = -4,0` y `-18,2`).
- Cartelas triangulares bajo las orejas y costillas laterales de refuerzo.
- Posición de los 4 tornillos inferiores y salida de goma del cable.
- Geometría interna (motor cilíndrico y engranajes de latón) bajo la carcasa negro/humo translúcido (`bodyBlack`, opacidad `0,78`).

## Qué quedó flojo
- La sombra proyectada del cuerpo negro/humo translúcido sale algo pálida/recortada a la silueta del bloque interno porque `ver-componente.mjs` desactiva `castShadow` en materiales transparentes.
- El estriado de latón se ve bien en lateral pero queda muy oculto bajo el cubo del brazo en la vista cenital.
