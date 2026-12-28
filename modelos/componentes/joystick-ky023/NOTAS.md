# joystick-ky023 — Módulo de joystick analógico de dos ejes KY-023

## Verificación
- Resultado de `node modelos/ver-componente.mjs modelos/componentes/joystick-ky023/modelo.glb`: **CUMPLE**
- Triángulos: **11 442** (tope `30 000`)
- Mallas: **11** (tope `12`)
- Tamaño: **445 kB** (tope `900 kB`)
- Caja envolvente (mm): `[-23.4, -13.0, -1.2]` a `[17.0, 13.0, 32.95]`

## Vueltas y correcciones
1. **Vuelta 1**: PCB negra `34 × 26 × 1,6 mm`, 4 agujeros metalizados `Ø3,0 mm`, 5 pines acodados, jaula metálica hueca con abertura circular, 2 potenciómetros verdes, pulsador lateral `SW` y nodos móviles anidados `eje_x -> eje_y`. Fallo: `eje_x` y `eje_y` chocaban al `0 %` (`-23°`) contra el borde del aro y el interior.
2. **Vuelta 2**: se redujo el fondo oscuro interior, se amplió el aro superior a `r = 6,95 mm`, se ajustó el perfil de la cúpula guardapolvo (`r máx = 5,25 mm`), se añadieron cubos metálicos en los potenciómetros y se desplazó la serigrafía inferior. Resultado: **CUMPLE** sin colisiones. Defectos restantes: la serigrafía inferior seguía rozando las patas de la jaula y el hueco del aro quedaba algo holgado.
3. **Vuelta 3**: se movió la serigrafía inferior a `x = -10,4` (totalmente libre), se añadieron pads rectangulares bajo las 4 patas de anclaje y se ensanchó ligeramente la cúpula a `r = 5,45 mm`. **CUMPLE** limpio en ambas láminas.

## Medidas oficiales vs estimadas
- Oficiales/referenciadas: PCB `34,0 × 26,0 × 1,6 mm`, paso de pines `2,54 mm`, inclinación máx. `±23°` y potenciómetros lineales `10 kΩ` (`B103`) según Alps Alpine RKJXV y Joy-IT KY-023.
- Estimadas (`assumed`): posición exacta de los 4 agujeros de montaje de `Ø3,0 mm`, perfil cóncavo del capuchón `Ø25 mm` y recorrido exacto de pistas.

## Serigrafía y detalle
- Cara superior: `GND`, `+5V` (registrado como `VCC` en `ficha.json`), `VRX`, `VRY`, `SW`.
- Cara inferior: `GND +5V VRX VRY SW`, soldaduras cóncavas en los 5 pines, 2×3 pines de potenciómetro, 4 pines de `SW` y 4 patas de anclaje con pad.
- Nodos móviles: `eje_x` (gira en `X` de `-23°` a `23°`) contiene a `eje_y` (gira en `Y` de `-23°` a `23°`).
- Sin marcas ni logotipos comerciales.

## Electrónica
> **Nota sobre fabricante**: no existe un documento único de fabricante para el módulo genérico KY-023. Se cotejan el mecanismo equivalente ([Alps Alpine RKJXV122400R](https://tech.alpsalpine.com/e/products/detail/RKJXV122400R/)) y la ficha del módulo ([Joy-IT KY-023](https://sensorkit.joy-it.net/en/sensors/ky-023)).

- **Tensión de alimentación (`+5V` / `VCC`)**: `3,3 V – 5 V CC` (máx. `5 V CC` en el RKJXV).
- **Corriente**: `~0,5 mA` por eje a `5 V` (`2 × 10 kΩ` en paralelo ≈ `1 mA` en total).
- **Orden de pines** (de izquierda a derecha / `+Y → -Y`, con pines saliendo hacia `-X`):
  1. `GND`: masa (`0 V`).
  2. `+5V` (`VCC`): alimentación (`3,3–5 V CC`).
  3. `VRx`: salida analógica eje X (cursor del potenciómetro `B103`).
  4. `VRy`: salida analógica eje Y (cursor del potenciómetro `B103`).
  5. `SW`: pulsador momentáneo SPST a `GND` (activo en `LOW`; requiere pull-up externa o interna en el MCU).
- **Curva / fórmula de señal**:
  - `VRx` y `VRy` son divisores resistivos lineales `10 kΩ` (`B103`):
    `V_out ≈ VCC × (ángulo + 23°) / 46°`
  - En reposo (centrado por muelle): `V_out ≈ VCC / 2` (`~2,5 V` a `5 V`, o `~512` en ADC de 10 bits).
  - Rango útil nominal: `0 V` a `VCC` (con ligera zona muerta mecánica en los extremos según lote).
- **Ángulo de operación**: `±23°` por eje desde el centro (Alps RKJXV).
- **Peso aprox.**: `~11–13 g` (`assumed`).

## Lo más flojo que queda
- La vista cenital queda mayoritariamente cubierta por el capuchón `Ø25 mm` (como en la pieza real).
- El mecanismo interno del balancín bajo la cúpula guardapolvo no está modelado porque queda oculto.
