# NodeMCU v2 (ESP8266 / ESP-12E)

## Verificación
- `node modelos/ver-componente.mjs modelos/componentes/esp8266-nodemcu/modelo.glb`: **CUMPLE** (`fallos: []`).
- Presupuesto: **13 016 triángulos**, **12 mallas**, **708 kB** (topes: 30 000 / 12 / 900 kB).
- `verificar.py` sobre `datos-oficiales/esp8266-nodemcu.json`: **14/14 citas enteras** (0 a medias, 0 no halladas, 0 direcciones sin abrir).
- Caja envolvente: `[-12.7, -26.0, -8.5]` a `[12.7, 24.5, 4.8]` mm.

## Versión y medidas
- **Versión modelada**: **NodeMCU v2 (Amica)**, **25,4 mm de ancho × 49,0 mm de largo × 1,6 mm** (separación entre filas: **22,86 mm**, 0,9"), que deja una columna libre por lado en una protoboard estándar. *(A diferencia de la versión v3 LoLin, de ~31 mm de ancho, que tapa toda la protoboard).*
- **Fuentes**:
  - Mapeo `D0..D10` ↔ `GPIO`: [NodeMCU GPIO docs](https://nodemcu.readthedocs.io/en/release/modules/gpio/).
  - Comportamiento de arranque y `A0`: [Random Nerd Tutorials ESP8266 pinout](https://randomnerdtutorials.com/esp8266-pinout-reference-gpios/).
- **Estimado**: no se encontró plano mecánico oficial de Amica en HTML verificable; las dimensiones 49,0 × 25,4 × 1,6 mm, agujeros de esquina `(±10,2, ±22,0)` y SMD auxiliares son estándar/estimados.

## Mapeo de pines `D0..D8` y orden físico (30 pines, paso 2,54 mm)
- **Fila izquierda** (`X = -11,43`, desde la antena `+Y` hacia Micro-USB `-Y`): `A0`, `RSV`, `RSV2`, `SD3` (GPIO10), `SD2` (GPIO9), `SD1` (GPIO8), `CMD` (GPIO11), `SD0` (GPIO7), `CLK` (GPIO6), `GND`, `3V3`, `EN`, `RST`, `GND2`, `VIN`.
- **Fila derecha** (`X = +11,43`, desde la antena `+Y` hacia Micro-USB `-Y`):
  - `D0` = **GPIO16** (solo E/S digital y despertar de Deep Sleep; sin PWM/I2C/interrupciones).
  - `D1` = **GPIO5** (SCL I2C habitual).
  - `D2` = **GPIO4** (SDA I2C habitual).
  - `D3` = **GPIO0** (botón `FLASH`; debe estar alto al arrancar).
  - `D4` = **GPIO2** (LED azul integrado `led_esp`, activo a nivel bajo).
  - `3V32`, `GND3`
  - `D5` = **GPIO14** (HSPI CLK).
  - `D6` = **GPIO12** (HSPI MISO).
  - `D7` = **GPIO13** (HSPI MOSI).
  - `D8` = **GPIO15** (HSPI CS; debe estar bajo al arrancar).
  - `RX` = **GPIO3** (UART0 RX), `TX` = **GPIO1** (UART0 TX), `GND4`, `3V33`.

## Serigrafía y detalles incluidos
- Cara superior (`+Z`): blindaje RF con `ESP8266`, antena de pista meandro dorada, LED azul `led_esp`, `AMS1117-3.3` (SOT-223), puente USB-UART `CP2102` (QFN-28), dos transistores SOT-23 de auto-reset, `RST` y `FLASH` junto a sus pulsadores móviles (`boton_rst`, `boton_flash`), Micro-USB hueco en `-Y`. Sin marcas comerciales.
- Cara inferior (`-Z`): rótulos de los 30 pines legibles.

## Lógica
- **Alimentación**: 5 V por Micro-USB o `VIN` alimentan el regulador `AMS1117-3.3` hacia `3V3`. Todos los GPIO operan a **3,3 V** (no toleran 5 V).
- **LED integrado (`led_esp`)**: conectado a `D4` (`GPIO2`) en modo **activo a nivel bajo** (escribir `LOW` lo enciende).
- **Botones**: `boton_rst` lleva `RST` a `GND` (reinicia); `boton_flash` lleva `D3` (`GPIO0`) a `GND` (modo bootloader si se pulsa al reiniciar).
- **Restricciones de arranque (strapping pins)**: `D3` (`GPIO0`) y `D4` (`GPIO2`) deben estar en alto para arranque normal; `D8` (`GPIO15`) debe estar en bajo.
- **Restricciones de `D0` (`GPIO16`)**: sin soporte para PWM, I2C, OneWire, interrupciones ni drenador abierto.
- **Pines `SD0..SD3`, `CMD`, `CLK`**: conectados internamente a la memoria Flash SPI; no deben usarse como GPIO normales.
- **Entrada analógica `A0`**: divisor resistivo interno en NodeMCU para leer `0..3,3 V` sobre el `ADC0` de `0..1,0 V` del chip (10 bits, `0..1023`).
- **Librerías habituales**: `ESP8266 Arduino Core` (`ESP8266WiFi.h`, `Wire.h`, `SPI.h`), firmware `NodeMCU` (Lua) o `MicroPython`.
- **Casos a probar (incluidos fallos)**:
  - Encendido por `VIN` (5 V) → carril `3V3` regulado a ~3,3 V.
  - Escribir `LOW` en `D4` (`GPIO2`) enciende `led_esp`; escribir `HIGH` lo apaga.
  - Pulsar `boton_rst` reinicia la ejecución; pulsar `boton_flash` + `boton_rst` entra en modo carga.
  - Intentar PWM o interrupción en `D0` (`GPIO16`) debe advertir/no funcionar.
  - Mantener `D8` (`GPIO15`) alto o `D3` (`GPIO0`) bajo al arrancar impide el arranque normal.
  - Aplicar 5 V a cualquier GPIO o a `A0` (>3,3 V) debe marcar sobretensión.

## Qué quedó más flojo y vueltas de mejora
- **Vuelta 1**: 14 mallas (>12) por los dos botones móviles; agujeros de esquina inferiores rozaban las esquinas de `RST`/`FLASH`.
- **Vuelta 2**: fusionados `cavityDark` en `icBlack` y `aluminumCap` en `solderSilver` (12 mallas exactas), agujeros inferiores movidos a `(±10,2, -22,0)`: **708 kB, 13 016 tris, CUMPLE**.
- **Más flojo**: no se incluyó el blindaje láser detallado con logo ni las dos líneas de advertencia inferiores del ESP-12E (para no meter marcas ni pasarnos de mallas).
