# Arduino Mega 2560 R3 (`componentes/arduino-mega/`)

## Resultado de verificación (4 vueltas)
- `ver-componente.mjs`: **CUMPLE** (30 358 triángulos, 19 mallas, 1 676 kB en bruto).
- `empaquetar.mjs`: **1 676 → 830 kB** (redondeo máximo 0,0008 mm) en `frontend/src/plugins/electronics/library/arduino_mega/modelo.glb`.
- `scripts/componente.py arduino_mega`: **CUMPLE** (85 pines coincidentes, 37,0 g, desviación máxima 2,1 mm respecto a `forma.forge` por las colas de soldadura bajo placa).
- Caja: `[[-56.83, -26.65, -2.1], [50.76, 26.65, 12.85]]`.
- Luces: `led_on` (verde), `led_l`, `led_tx` y `led_rx` (ámbar) con material propio.
- Movimiento: `boton_reset` recorre `[0, 0, -1]` de `0` a `0.3 mm` sin colisiones.

## Qué se modeló
- **PCB sándwich 101,52 × 53,3 × 1,6 mm**: 6 taladros M3 (Ø 3,2 mm) metalizados (4 exteriores y 2 interiores en `[15,28, -19,03]` y `[15,28, 8,91]`), núcleo FR-4 visible en el canto, máscara azul verdosa `#0a5866` (`roughness = 0.55`), pistas y vías en el dorso, y textura superior `pcb_top.rgba` (896 × 470, 2× Lanczos; ejecutar `textura.py` antes de `modelo.mjs`).
- **USB tipo B hueco** y **jack DC negro** con boca cilíndrica y pin central retraído en `-X`.
- **ATMEGA2560-16AU TQFP-100** centrado en `(0.24, 2.0)` (51,0 mm desde el borde izquierdo `-50.76` en el lado USB, despejando `tornillo_6` en `[15.28, 8.91]`) con 100 patas gull-wing y etiqueta láser `chip.rgba` (256 × 256). El resonador cerámico (`[-11.8, 2.0]`), los condensadores de desacoplo vecinos (`[-8.5, 12.2]`, `[10.2, 11.2]`, `[10.2, -7.2]`) y las pistas decorativas de `pcb_top.rgba` acompañan la nueva posición.
- **85 pines en tiras hembra** (incluyendo casilla NC junto a `IOREF` y doble fila `2 × 18` en `+X`): bocas cuadradas huecas con 4 paredes `BoxGeometry`, fondo oscuro, pinzas metálicas interiores y soldaduras inferiores (`segs: 8`).
- **Dos ICSP 2 × 3** macho, **QFN-32**, **SOIC-8**, **SOT-223**, **cristal HC-49S**, **2 electrolíticos SMD** con media luna de polaridad, **fusible verde**, **diodo SMA**, resonador cerámico, SMD 0805 y pulsador `boton_reset` rojo con hueco real.
- **Serigrafía funcional completa** (`POWER`, `ANALOG IN`, `DIGITAL`, `PWM (~)`, `COMMUNICATION`, `22..53`, `ON`, `L`, `TX`, `RX`, `ICSP`, `RESET`), sin marcas ni logotipos.

## Qué se estima o quedó más flojo
- El peso ya empaquetado (830 kB) cumple el límite de 900 kB, pero queda relativamente cerca del tope debido a los 85 pines hembra y sus meniscos de soldadura.
- La textura superior (896 × 470) dispara el aviso `maxTextureSize` de `GLTFExporter` en Node.
- En la esquina inferior derecha (`+X, -Y`), el rótulo `GND` y `52` del bloque `2 × 18` queda muy ajustado junto al agujero M3 inferior (`tornillo_4`) y la tira `A15`.
- La colocación exacta de SMD secundarios y pistas es aproximada respecto al trazado R3 oficial.
