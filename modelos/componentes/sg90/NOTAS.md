# Notas: sg90

## Verificación
- **Estado**: `CUMPLE` con `ver-componente.mjs` y con `scripts/componente.py servo_sg90`.
- **Triángulos**: 10 580 (máximo: 30 000).
- **Mallas**: 16 (máximo: 16).
- **Peso**: 559 kB en bruto / 257 kB empaquetado (tope 700 kB en `componente.py`).
- **Caja**: `[-10.85, -6.23, -22.60]` a `[21.65, 6.23, 8.75]` mm.
- **Movimiento**: `eje` y `brazo` giran de `-90°` a `+90°` en Z sin colisiones.

## Medidas usadas (de `ficha.json`)
- Cuerpo: 23,0 × 12,2 × 22,5 mm (`z` de `-22,5` a `0`), centrado en `x = 5,4`.
- Alto total sin brazo: 29,0 mm (`z` de `-22,5` a `6,5`).
- Orejas: largo 32,5 mm, `z` de `-6,5` a `-4,0`, agujeros ranurados de Ø 2,08 mm en `[-8,5, 0]` y `[19,3, 0]`.
- Torreta doble: eje principal en `(0, 0)` hasta `z = 4,0`, engranaje secundario en `x = 5,9` hasta `z = 3,05`, sin casquillo ni rodamiento de latón.
- Eje estriado de plástico blanco: Ø 4,8 mm, 21 dientes, `z` de `4,06` a `6,5`.
- Brazo blanco de un lado: 19,0 mm desde el eje, 5 agujeros pasantes y tornillo Phillips en `z = 8,7`.
- Pines `GND`, `VCC`, `SIG` en `x = -7,5`, `z = -19,0`, con muñones marrón, rojo y naranja y puntas metálicas exactas.
- Bloque `servo` en `library/servo_sg90/ficha.json` pasado al formato de dos tensiones `[4.8, 6.0]`; para 6 V se repiten las cifras de 4,8 V (`0,1765 N·m` y `600 °/s`) y se marca en `figures` como supuesto prudente.

## Medidas estimadas
- Separación entre los tres tramos de carcasa (`z = -4,0` y `-18,2`).
- Cartelas triangulares bajo las orejas y costillas laterales de refuerzo.
- Posición de los 4 tornillos inferiores y salida de goma del cable.
- Geometría interna (motor metálico con eje, potenciómetro, PCB verde inferior y tres engranajes dentados de plástico blanco) bajo la carcasa azul translúcida (`bodyBlue`, opacidad `0,62`).

## Qué quedó flojo
- La sombra proyectada del cuerpo azul translúcido se recorta a los sólidos internos porque `ver-componente.mjs` y `library.ts` desactivan `castShadow` en materiales transparentes.
- El estriado blanco se distingue bien de lado pero queda parcialmente tapado por el cubo del brazo en la vista cenital.
