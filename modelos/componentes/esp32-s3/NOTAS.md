# ESP32-S3 (forma DevKitC-1): notas del modelo

`node ver-componente.mjs componentes/esp32-s3/modelo.glb` → **CUMPLE**. Unos 21 000 triángulos, 12 mallas, 1,1 MB. Los botones BOOT y RST se mueven 0,25 mm sin chocar.

**Medidas con fuente.** Placa de 25,40 × 62,74 mm (plano de Espressif). Filas a 22,86 mm y paso de 2,54 mm. Módulo de 18 × 25,5 × 3,1 mm con 40 contactos a 1,27 mm: 14 + 12 + 14 (hoja de datos del módulo). Orden de los 44 pines y de las piezas, guía de Espressif v1.1: LED de color en IO38.

**Estimado.** Cuánto sobresale la antena (6 mm), distancia de los pines al borde (1,4 y 8 mm), sitio exacto de cada pieza, chapa del módulo, antena y pistas.

**Serigrafía.** Cada pin en las dos caras, BOOT, RST, UART, USB y RGB IO38. En la chapa, «WIFI + BLE 2.4 GHZ» y un código de puntos sin contenido; nada de marca ni nombre comercial.

**Nodos.** Los repetidos llevan número: `pin_3V3_2`, `pin_GND_2`, `pin_GND_3`, `pin_GND_4`.

**Flojo.** Muchas placas compatibles traen USB-C, 25,4 mm entre filas o el LED en IO48. Es la forma de la placa oficial, no la de cada clon. El canto usa el mismo color que los condensadores para no pasar de 12 mallas.
