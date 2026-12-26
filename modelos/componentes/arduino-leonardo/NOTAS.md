# Arduino Leonardo (`componentes/arduino-leonardo/`)

## Resultado de verificación (3 vueltas)
- `ver-componente.mjs`: **CUMPLE** (15 208 triángulos, 19 mallas, 869 kB en bruto).
- `empaquetar.mjs`: **869 → 441 kB** (redondeo máximo 0,0005 mm) en `frontend/src/plugins/electronics/library/arduino_leonardo/modelo.glb`.
- `scripts/componente.py arduino_leonardo`: **CUMPLE** (31 pines coincidentes, 20,0 g, desviación máxima 2,1 mm respecto a `forma.forge` por colas de soldadura).
- Caja: `[[-36.15, -26.65, -2.1], [34.3, 26.65, 12.5]]`.
- Luces: `led_on` (verde), `led_l`, `led_tx` y `led_rx` (ámbar) con material propio.
- Movimiento: `boton_reset` recorre `[0, 0, -1]` de `0` a `0.3 mm` sin colisiones.

## Qué se modeló
- **PCB sándwich 68,6 × 53,3 × 1,6 mm** con el contorno escalonado real del Uno/Leonardo, 4 taladros M3 (Ø 3,2 mm) metalizados, núcleo FR-4 visible, máscara `#0a5866` (`roughness = 0.55`), pistas/vías en el dorso y textura `pcb_top.rgba` (896 × 696, 2× Lanczos; ejecutar `textura.py` antes de `modelo.mjs`).
- **Micro-USB hueco** en `-X` (`y = 11,4 mm`) con cavidad oscura, lengüeta y 5 contactos dorados, y **jack DC negro** hueco con pin central retraído.
- **ATMEGA32U4-AU TQFP-44 recto (0°)** en `(12,7, -9,65)` con 44 patas gull-wing (pie + codo), pads plateados y etiqueta láser `chip.rgba` (256 × 256).
- **31 pines en tiras hembra** (más casilla NC junto a `IOREF`): bocas cuadradas huecas con 4 paredes `BoxGeometry`, pinzas metálicas y meniscos de soldadura debajo.
- **Un único ICSP 2 × 3** macho en `+X` (diferencia clave frente al Uno), 1 condensador electrolítico SMD, regulador SOT-223, comparador SOIC-8, cristal SMD pequeño en `(13,7, 1,35)` (sin cristal HC-49S), fusible verde, diodo SMA, SMD 0805 y pulsador `boton_reset` rojo con hueco real.
- **Serigrafía funcional completa** con I2C en `D2`/`D3`, PWM real (`~13, ~11, ~10, ~9, ~6, ~5, ~3`), `POWER`, `ANALOG IN`, `DIGITAL (PWM ~)`, `ON`, `L`, `TX`, `RX`, `ICSP` y `RESET`, sin marcas ni logotipos.

## Qué se estima o quedó más flojo
- La textura superior (896 × 696) lanza el aviso `maxTextureSize` de `GLTFExporter` en Node, pero ya empaquetada queda en 441 kB.
- La posición de SMD secundarios, pistas inferiores y agujeros M3 es aproximada (huella compatible Uno R3).
- El interior del Micro-USB es de perfil muy bajo (3,0 mm), por lo que la lengüeta interior se aprecia mejor en vista frontal/3/4 cercana.
