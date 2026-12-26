# Arduino Uno R4 WiFi (`componentes/arduino-uno-r4-wifi/`)

## Resultado de verificación (3 vueltas)
- `ver-componente.mjs`: **CUMPLE** (18 042 triángulos, 21 mallas, 1 019 kB en bruto).
- `empaquetar.mjs`: **1 019 → 514 kB** (redondeo máximo 0,0005 mm) en `frontend/src/plugins/electronics/library/arduino_uno_r4_wifi/modelo.glb`.
- `scripts/componente.py arduino_uno_r4_wifi`: **CUMPLE** (31 pines coincidentes, 25,0 g, desviación máxima 2,1 mm respecto a `forma.forge` por colas de soldadura).
- Caja: `[[-36.15, -26.65, -2.1], [34.3, 26.65, 12.5]]`.
- Luces: `led_on` (verde), `led_l`, `led_tx` y `led_rx` (ámbar) con material propio.
- Movimiento: `boton_reset` recorre `[0, 0, -1]` de `0` a `0.3 mm` sin colisiones.

## Qué se modeló
- **PCB sándwich 68,6 × 53,3 × 1,6 mm** con contorno escalonado Uno R3, 4 taladros M3 metalizados, núcleo FR-4 visible, máscara `#0a5866` (`roughness = 0.55`), pistas/vías en el dorso y textura `pcb_top.rgba` (896 × 696, 2× Lanczos; ejecutar `textura.py` antes de `modelo.mjs`).
- **USB-C hueco** ovalado con lengüeta interior y contactos dorados, y **jack DC negro** hueco con pin central retraído.
- **Módulo ESP32-S3-MINI-1-N8**: reubicado abajo a la izquierda junto al jack (`-24,3, -5,65`), con blindaje metálico satinado, etiqueta láser `esp.rgba` (256 × 256), zona de antena negra orientada a `-X` y castellations laterales.
- **Matriz LED 12 × 8 roja**: 96 LEDs discretos SMD rotados 45° por LED, enmarcada debajo del RA4M1 (`12,7, -7,65`).
- **Renesas RA4M1 LQFP-64**: cuerpo epoxi, 64 patas y etiqueta láser `chip.rgba` (256 × 256), con nota de límite de **8 mA/pin** en la ficha electrónica.
- **Conector Qwiic** (JST-SH de 4 pines blanco hueco con contactos dorados), **ICSP 2 × 3**, **31 pines hembra huecos** (+ NC junto a `IOREF`), regulador SOT-223, inductor SMD, 4 LEDs y pulsador `boton_reset` rojo con hueco real.
- **Serigrafía funcional completa** (`12 x 8 LED MATRIX`, `QWIIC`, `ICSP`, `POWER`, `ANALOG IN`, `DIGITAL (PWM ~)`, `ON`, `L`, `TX`, `RX`, `RESET`), sin marcas ni logotipos.

## Qué se estima o quedó más flojo
- La textura superior (896 × 696) lanza el aviso `maxTextureSize` de `GLTFExporter` en Node, pero ya empaquetada queda en 514 kB.
- Los rótulos `POWER` y `ANALOG IN` se bajaron a `y = -17,55` (y las etiquetas de pines a `y = -20,2`) para no pisar el borde inferior de la matriz LED.
- No se han añadido como pines de cableado los pines de cabecera auxiliar `VRTC`/`OFF`/`Qwiic` para mantener compatibilidad directa con los 31 pines estándar del Uno.
