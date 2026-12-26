# Arduino Nano (`componentes/arduino-nano/`)

## Resultado de verificación (3 vueltas)
- `ver-componente.mjs`: **CUMPLE** (10 680 triángulos, 19 mallas, 586 kB en bruto).
- `empaquetar.mjs`: **586 → 312 kB** (redondeo máximo 0,0003 mm) en `frontend/src/plugins/electronics/library/arduino_nano/modelo.glb`.
- `scripts/componente.py arduino_nano`: **CUMPLE** (30 pines coincidentes, 7,0 g, desviación 0,0 mm frente a `forma.forge`).
- Caja: `[[-24.02, -9.0, -8.5], [22.5, 9.0, 7.6]]`.
- Luces: `led_on` (verde), `led_l`, `led_tx` y `led_rx` (ámbar) con material propio.
- Movimiento: `boton_reset` recorre `[0, 0, -1]` de `0` a `0.25 mm` con holgura real dentro del agujero de la chapa metálica.

## Qué se modeló
- **PCB sándwich 45 × 18 × 1,6 mm**: núcleo FR-4 visible en el canto, máscara azul verdosa `#0a5866` (`roughness = 0.55`), pistas/vías inferiores y textura superior `pcb_top.rgba` (1024 × 410, 2× Lanczos; ejecutar `textura.py` antes de `modelo.mjs`).
- **Mini-USB tipo B hueco** en `-X`: chapa metálica con labio abocardado, cavidad oscura, lengüeta interior con 5 contactos dorados y pestañas soldadas.
- **ATMEGA328P-AU TQFP-32 a 45°**: cuerpo epoxi, 32 patas gull-wing sobre pads plateados y etiqueta láser `chip.rgba` (256 × 256).
- **Dos tiras macho de 15 pines soldadas hacia abajo (`out: [0, 0, -1]`)**: paso 2,54 mm, separación 15,24 mm, puntas piramidales en `z = -8,5 mm` y meniscos cóncavos de estaño en la cara superior.
- **ICSP 2 × 3** macho en `+X`, pulsador RESET en `x = 9,2` con hueco circular en la chapa, columna de 4 LEDs 0603 (`TX`, `RX`, `PWR`, `L`) en `x = 14,8` entre el botón y el ICSP, resonador cerámico, tántalo visible junto a LEDs, y en el dorso regulador SOT-223, chip USB-serie SOIC-16, diodo Schottky SMA, dos tántalos y SMD 0805.
- **Serigrafía funcional completa** (`VIN`, `GND`, `RST`, `5V`, `A0`..`A7`, `REF`, `3V3`, `D2`..`D13`, `TX1`, `RX0`, `TX`, `RX`, `PWR`, `L`, `ICSP`, `RST`), sin marcas ni logotipos.

## Qué se estima o quedó más flojo
- La textura superior (1024 × 410) lanza aviso `maxTextureSize` de `GLTFExporter` en Node, pero ya empaquetada queda en 312 kB.
- En el dorso se representa el chip USB-serie con SOIC-16 en lugar de SSOP-28 exacto (FT232RL), y la colocación de SMD secundarios y pistas es aproximada.
- Las etiquetas de pines son pequeñas por la estrechez real de la placa de 18 mm, pero todas quedan visibles y legibles en vista cenital y detalle sin solapes.
