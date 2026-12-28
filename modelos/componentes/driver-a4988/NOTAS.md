# driver-a4988

Módulo driver de motor paso a paso A4988 (formato StepStick `15,24 × 20,32 mm`) con potenciómetro de ajuste `VREF`, dos tiras macho de 8 pines y disipador de aluminio.

## Verificación
- Comando: `node modelos/ver-componente.mjs modelos/componentes/driver-a4988/modelo.glb`
- Resultado: **CUMPLE**
- Triángulos: `11884` (límite `30000`)
- Mallas: `10` (límite `12`)
- Tamaño: `525 kB` (límite `900 kB`)
- Caja: `[[-7.62, -10.16, -8.52], [7.62, 10.16, 8.05]]` mm

## Vueltas de revisión
1. **Vuelta 1**: `CUMPLE` desde la primera pasada (`11332` tris, `10` mallas, `502 kB`), pero se detectaron tres mejoras en las láminas: dos SMD inferiores (`[0, -7.4]` y `[0, -8.8]`) se solapaban; la serigrafía inferior `VMOT` y `GND` rozaba el borde de los cabezales plásticos; las puntas piramidales inferiores de los pines mostraban reflejo oscuro al estar indexadas.
2. **Vuelta 2**: se separaron el condensador y la resistencia inferiores (`[-1.3, -8.2]` y `[1.3, -8.2]`), se redujo y centró la serigrafía de pines (`height: 0.78`, margen limpio) y se pasaron las puntas piramidales a geometría no indexada con normales recalculadas.
3. **Vuelta 3**: se biseló la base del disipador de aluminio, se ajustó el centrado del potenciómetro (`y = 6.35`) y se añadieron vías metalizadas y pistas de cobre discretas en la cara inferior (`-Z`).

## Medidas y fuentes
- Placa `15,24 × 20,32 mm` (`0,6" × 0,8"`), paso `2,54 mm`, separación entre filas `12,7 mm` (`0,5"`), orden de los 16 pines: [Pololu 1182](https://www.pololu.com/product/1182).
- Estimado: dimensiones del disipador adhesivo (`9 × 9 × 5,2 mm`), posición exacta de las resistencias de derivación `R100` y condensadores SMD auxiliares.

## Serigrafía
- Cara superior (`+Z`): `VREF` junto al potenciómetro.
- Cara inferior (`-Z`): `EN`, `MS1`, `MS2`, `MS3`, `RST`, `SLP`, `STEP`, `DIR` (izquierda); `VMOT`, `GND`, `2B`, `2A`, `1A`, `1B`, `VDD`, `GND` (derecha); `A4988` en el centro (sin marcas comerciales).

## Electrónica
- **Alimentación lógica (`VDD`, `GND2`)**: 3,0–5,5 V DC (típico 3,3 V o 5 V).
- **Alimentación motor (`VMOT`, `GND`)**: 8–35 V DC (requiere condensador electrolítico de desacoplo `≥ 47 µF` cerca de `VMOT`/`GND`).
- **Corriente por bobina**: hasta `1,0 A` continuos sin refrigeración adicional y hasta `2,0 A` pico/con disipador y ventilación (fuente: [Pololu 1182](https://www.pololu.com/product/1182)).
- **Orden de pines (visto desde arriba, filas de 8)**:
  - Izquierda (`+Y → -Y`): `EN`, `MS1`, `MS2`, `MS3`, `RST`, `SLP`, `STEP`, `DIR`.
  - Derecha (`+Y → -Y`): `VMOT`, `GND`, `2B`, `2A`, `1A`, `1B`, `VDD`, `GND2`.
- **Fórmula de ajuste de corriente**: `I_max = V_ref / (8 × R_sense)`.
  - Con `R100` (`0,10 Ω`): `V_ref = 0,8 × I_max`.
  - Con `R068` (`0,068 Ω`): `V_ref = 0,544 × I_max`.
- **Micropasos (`MS1, MS2, MS3`)**: `LLL = 1`, `HLL = 1/2`, `LHL = 1/4`, `HHL = 1/8`, `HHH = 1/16`.
- **Peso**: `~1,3 g` sin tiras ni disipador; `~2,5–3,5 g` completo con pines y disipador.

## Lo más flojo que queda
- Las resistencias `R100` no llevan texto serigrafiado individual debido a su tamaño (`2,0 × 1,15 mm`).
- El chip `A4988` queda parcialmente oculto bajo el disipador adhesivo, tal como en la pieza real montada.
