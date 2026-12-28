# Resumen del lote 2: datos oficiales de pines y cifras

Todos los enlaces incluidos en los 9 archivos JSON fueron descargados y verificados directamente (HTTP 200) y cada cita proviene de texto extraído literalmente en esta sesión (con número de página cuando se trata de PDF).

## Archivos generados
- [oled_ssd1306.json](oled_ssd1306.json)
- [tm1637.json](tm1637.json)
- [neopixel_ring16.json](neopixel_ring16.json)
- [rfid_rc522.json](rfid_rc522.json)
- [gps_neo6m.json](gps_neo6m.json)
- [bluetooth_hc05.json](bluetooth_hc05.json)
- [driver_a4988.json](driver_a4988.json)
- [driver_uln2003.json](driver_uln2003.json)
- [esc_30a.json](esc_30a.json)

## Qué se encontró
- **oled_ssd1306**: Hoja de datos de Solomon Systech (`SSD1306.pdf`, 65 pp.) y guía de módulo (`components101`). Confirmada dirección I2C `0x3C` (`0111100`) / `0x3D` (`0111101`), 3 modos de direccionamiento (`20h`), contraste (`81h`), desplazamiento (`26h`/`27h`) y sleep (`AEh`/`AFh`).
- **tm1637**: Hoja de datos en inglés de Titan Micro (`TM1637`, V2.4, 12 pp.) y wiki de Seeed Studio (`Grove-4-Digit_Display`). Confirmado protocolo serie de dos hilos (no es I2C, sin dirección de esclavo), ACK en el 8.º flanco de bajada, registros `C0H`–`C5H`, 8 niveles de brillo (`1/16` a `14/16`), reloj máx. 500 kHz, corriente de módulo 27 mA típica (80 mA máx., 0,2 mA mín.) y peso 7 ± 1 g.
- **neopixel_ring16**: Hoja de datos de Worldsemi (`WS2812B.pdf`, 5 pp.) y página de Adafruit (`product/1463`). Confirmados orden GRB de 24 bits MSB first, 800 kbps, tiempos `T0H/T0L/T1H/T1L/RES`, diámetro exterior 44,5 mm, espesor 6,7 mm, peso 3,03 g y ~18 mA por color.
- **rfid_rc522**: Hoja de datos de NXP (`MFRC522.pdf`, Rev. 3.9, 95 pp.) y ficha de módulo (`components101`). Confirmados 13,56 MHz, ISO/IEC 14443 A / MIFARE / NTAG, SPI hasta 10 Mbit/s, FIFO de 64 bytes (`09h`), `CommandReg` (`01h`), CRC, alimentación 2,5–3,6 V y consumo de módulo 13–26 mA.
- **gps_neo6m**: Hoja de datos de u-blox (`NEO-6_DataSheet_(GPS.G6-HW-09005).pdf`, 25 pp.) y especificación de protocolo (`u-blox6_ReceiverDescrProtSpec_(GPS.G6-SW-10018)_Public.pdf`). Confirmados NMEA 0183 v2.3 a 9600 baudios por defecto, mensajes `GSV, RMC, GSA, GGA, GLL, VTG, TXT`, tasa máx. 5 Hz y consumos (47 mA adquisición, 39 mA tracking Max Perf, 37 mA Eco, 11 mA Power Save 1 Hz, 67 mA pico).
- **bluetooth_hc05**: Ficha secundaria (`components101`, marcado `"origen": "tienda"`). Confirmados pines `EN/KEY`, `VCC`, `GND`, `TXD`, `RXD`, `STATE`, corriente 30 mA, baudios por defecto `9600 8N1` en datos y `38400 8N1` en comandos AT.
- **driver_a4988**: Hoja de datos de Allegro (`a4988_DMOS_microstepping_driver_with_translator.pdf`, 20 pp.) y página de Pololu (`product/1182`). Confirmados tabla completa de micropasos (1 a 1/16), pull-downs internos (`MS1`/`MS3` 100 kΩ, `MS2` 50 kΩ), `RST` flotante, `VDD` 3–5,5 V, `VMOT` 8–35 V, ±2 A (chip) / ~1 A sin disipador (Pololu), `IDD` máx. 8 mA y `IBB` máx. 4 mA.
- **driver_uln2003**: Hoja de datos de Texas Instruments (`uln2003a.pdf`, SLRS027, 41 pp.). Confirmados 7 canales Darlington NPN con resistencia de base de 2,7 kΩ, diodos clamp de cátodo común (`COM`), 500 mA por salida y hasta 50 V de salida.
- **esc_30a**: Dos manuales genéricos PDF (`A-OEM-30A` y `RC-Timer 30A`, marcados `"origen": "tienda"`). Confirmados 30 A continuos / 40 A pico (10 s), BEC 5 V / 2 A, 2–3S LiPo (o 6–16,8 V / 2–4S en RC-Timer), peso 25 g / 32 g, RPM máximas y calibración de acelerador.

## Discrepancias principales respecto a las fichas actuales
- **oled_ssd1306**: `pins.VCC` en ficha es 3,0–5,5 V, mientras el chip SSD1306 admite `VDD` 1,65–3,3 V (y `VCC` 7–15 V); `sensor.idle_mA` (10 mA) no coincide con el controlador sin panel (10 µA sleep, 430 µA `ICC` + 50 µA `IDD` típ.).
- **tm1637**: `pins.VCC.min` en ficha es 3,0 V, pero Titan Micro caracteriza el chip a 4,5–5,5 V y Seeed Grove especifica 3,3–5,5 V; las medidas de Grove son 42 × 24 × 14 mm frente a 47,5 × 24,0 × 11,4 mm en ficha.
- **neopixel_ring16**: `mass_g` en ficha es 6 g frente a 3,03 g en Adafruit #1463; espesor en ficha es 4,0 mm frente a 6,7 mm en Adafruit; `pins.5V.max` es 5,5 V frente a límite absoluto +5,3 V en Worldsemi; corriente por canal es 20 mA frente a ~18 mA en Adafruit.
- **rfid_rc522**: `sensor.idle_mA` es 26 mA (extremo alto del rango típico de módulo 13–26 mA), pero en reposo el chip MFRC522 consume ≤ 10 µA (soft) / ≤ 5 µA (hard) y en TX continuo hasta 60 mA típ. / 100 mA máx. en `TVDD`.
- **gps_neo6m**: `pins.VCC` en ficha es 3,3–5,5 V frente a 2,7–3,6 V del módulo u-blox NEO-6M (3,3–5 V solo aplica con regulador externo); `sensor.idle_mA` es 45 mA frente a 47 mA en adquisición / 39 mA en tracking.
- **bluetooth_hc05**: `pins.VCC.min` en ficha es 3,6 V frente a 4 V en Components101 (4–6 V, típico +5 V).
- **driver_a4988**: `stepdriver.idle_mA` (8 mA) coincide con el *máximo* de `IDD` con `fPWM < 50 kHz`, no con reposo puro (5 mA `IDD` salidas off + 2–4 mA `IBB`).
- **driver_uln2003**: `pins.VCC.max` en ficha es 12 V frente a 50 V de salida máxima del chip ULN2003A; `idle_mA` (3 mA) no proviene del chip (`ICEX ≤ 50 µA`).
- **esc_30a**: Rango de batería y peso varían según el modelo genérico (`A-OEM-30A`: 2–3S / 25 g; `RC-Timer 30A`: 6–16,8 V, 2–4S / 32 g).

## Qué no se encontró
- Pesos y dimensiones de los módulos genéricos sin fabricante (`oled_ssd1306`, `rfid_rc522`, `gps_neo6m` breakout con antena, `bluetooth_hc05`, `driver_uln2003`) y peso en texto de Pololu #1182 (`driver_a4988`).
- `sensor.idle_mA` de `neopixel_ring16` (16 mA), consumo real del panel OLED encendido de `oled_ssd1306` y `esc.idle_mA` (30 mA) de `esc_30a`.
- Tensión mínima exacta de operación normal del chip `TM1637` en la tabla de la hoja en inglés.
- Hoja de datos oficial de un fabricante único para `bluetooth_hc05`, `driver_uln2003` (placa con LEDs) y `esc_30a`.
- Tiempo exacto de armado de 0,5 s y rango explícito `1000–2000 µs` en los dos manuales PDF de `esc_30a` leídos.
