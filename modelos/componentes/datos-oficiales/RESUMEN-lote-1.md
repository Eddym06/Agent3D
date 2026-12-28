# Resumen del lote 1 — Datos oficiales de pines y cifras

Componentes verificados (9/9): `bmp280`, `sht31`, `ina219`, `tcs34725`, `ds3231`, `vl53l0x`, `ds18b20`, `hx711`, `load_cell_5kg`.

Todas las direcciones incluidas en los JSON fueron descargadas y leídas directamente en esta sesión (respuesta HTTP 200). No se modificó ninguna `ficha.json`, ni código, ni git.

## Fuentes verificadas (HTTP 200)

- **bmp280**
  - Bosch Sensortec `BST-BMP280-DS001-26` (rev. 1.26, oct. 2021): https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bmp280-ds001.pdf
  - Placa Adafruit BMP280 pinouts: https://learn.adafruit.com/adafruit-bmp280-barometric-pressure-plus-temperature-sensor-breakout/pinouts
- **sht31**
  - Sensirion `Datasheet SHT3x-DIS` (v0.93, may. 2015, CDN Adafruit): https://cdn-shop.adafruit.com/product-files/2857/Sensirion_Humidity_SHT3x_Datasheet_digital-767294.pdf
  - Placa Adafruit SHT31-D pinouts: https://learn.adafruit.com/adafruit-sht31-d-temperature-and-humidity-sensor-breakout/pinouts
- **ina219**
  - Texas Instruments `SBOS448G` (rev. dic. 2015): https://www.ti.com/lit/ds/symlink/ina219.pdf
  - Placa Adafruit INA219 pinouts: https://learn.adafruit.com/adafruit-ina219-current-sensor-breakout/pinouts
- **tcs34725**
  - ams OSRAM `TCS3472-DS000390` (v1-04, abr. 2020): https://look.ams-osram.com/m/7ec5bcc3e40679be/original/TCS3472-DS000390.pdf
  - Guía Adafruit Color Sensors: https://learn.adafruit.com/adafruit-color-sensors/assembly-and-wiring
- **ds3231**
  - Maxim Integrated `19-5170; Rev 10; 3/15` (CDN Adafruit): https://cdn-shop.adafruit.com/product-files/3013/DS3231.pdf
  - Placa Adafruit DS3231 pinouts: https://learn.adafruit.com/adafruit-ds3231-precision-rtc-breakout/pinouts
- **vl53l0x**
  - STMicroelectronics `DS11555` (rev. 6, jun. 2024): https://www.st.com/resource/en/datasheet/vl53l0x.pdf
  - Portadora Pololu #2490: https://www.pololu.com/product/2490
- **ds18b20**
  - Maxim Integrated `REV: 042208` (CDN Adafruit): https://cdn-shop.adafruit.com/datasheets/DS18B20.pdf
- **hx711**
  - Avia Semiconductor `HX711` (CDN SparkFun): https://cdn.sparkfun.com/datasheets/Sensors/ForceFlex/hx711_english.pdf
  - Placa SparkFun SEN-13879: https://www.sparkfun.com/products/13879
- **load_cell_5kg**
  - HTC Sensor `TAL220B` (CDN SparkFun): https://cdn.sparkfun.com/assets/e/5/f/5/6/TAL220B.pdf
  - Ficha SparkFun SEN-14729: https://www.sparkfun.com/products/14729

## Qué se encontró

- Todos los pines, direcciones I2C, registros principales, comandos, CRC y fórmulas de conversión de los 9 componentes quedaron respaldados con citas textuales y número de página del PDF (cuando la fuente es un PDF).
- Para `load_cell_5kg`, la hoja de HTC Sensor `TAL220B` confirma `1.0 ± 0.1 mV/V`, excitación `3~10 Vdc`, resistencia de entrada `1000 ± 10 Ω`, salida `1090 ± 10 Ω`, protección IP65 y código de colores `Red E+`, `Black E-`, `Green A+`, `White A-`.
- Para `hx711`, la hoja de Avia confirma 24 bits en complemento a 2, 25/26/27 pulsos `PD_SCK` para canales A/B y ganancias 128/32/64, tasas de 10 y 80 Hz y tiempo de estabilización de 400 ms (10 Hz) / 50 ms (80 Hz).
- Para `ds18b20`, la hoja de Maxim confirma el código de familia `28h`, todos los comandos ROM y de función, los tiempos de conversión (93,75 / 187,5 / 375 / 750 ms), el CRC-8 `X^8 + X^5 + X^4 + 1` y la temporización 1-Wire (reset >= 480 µs, presencia 60–240 µs).

## Discrepancias detectadas respecto a `ficha.json`

1. **`sensor.idle_mA` confundido con corriente activa o máxima en 7 fichas:**
   - **bmp280**: ficha `0.8 mA`; real en reposo (sleep) `0.1 µA` typ (`0.3 µA` max), a 1 Hz LP `2.8 µA` typ (`4.2 µA` max); `0.8 mA` está cerca del pico activo de presión (`0.72` typ / `1.12` max mA).
   - **sht31**: ficha `0.8 mA`; real `800 µA` es la corriente típica *midiendo*; en reposo single shot es `0.2 µA` typ (`0.7 µA` max) y en media a 1 meas/s `2 µA` typ.
   - **ina219**: ficha `1.0 mA`; corresponde al *máximo* de corriente en reposo (`0.7 mA` typ / `1 mA` max).
   - **tcs34725**: ficha `0.4 mA`; incluso en activo el chip consume `0.235 mA` typ (`0.33 mA` max), en wait `0.065 mA` y en sleep `0.0025 mA` (sin contar el LED blanco).
   - **ds3231**: ficha `0.2 mA`; corresponde al *máximo* activo I2C a 3,63 V (`200 µA`), frente a `110–170 µA` max en standby y `575–650 µA` max en conversión de temperatura.
   - **vl53l0x**: ficha `19 mA`; `19 mA` es la media *midiendo activamente* (con VCSEL; pico hasta `40 mA`). En reposo real consume `5 µA` (HW standby) o `6 µA` (SW standby 2V8).
   - **ds18b20**: ficha `1.0 mA`; `1 mA` typ (`1.5 mA` max) es corriente *activa* de conversión o escritura EEPROM; en standby consume `750 nA` typ (`1000 nA` max).
2. **Rangos de alimentación (`min` / `max`) chip vs. placa:**
   - **bmp280**: ficha `3.0–5.5 V`; el chip admite VDD `1.71–3.6 V` (abs max `4.25 V`) y VDDIO `1.2–3.6 V` (solo placas con regulador admiten 3–5 V).
   - **tcs34725**: ficha `3.0–5.5 V`; el chip solo admite VDD `2.7–3.6 V` (abs max `3.8 V`).
   - **vl53l0x**: ficha `3.0–5.5 V`; el chip solo admite AVDD `2.6–3.5 V` (abs max `3.6 V`). En Pololu #2490 `VIN` admite `2.8–5.5 V`, pero `XSHUT` y `GPIO1` NO son tolerantes a 5 V.
   - **sht31**: ficha `min 3.0 V`; Sensirion especifica VDD `2.4–5.5 V` (Adafruit `2.5–5 VDC`).
   - **ds3231**: ficha `min 3.0 V`; Maxim especifica VCC `2.3–5.5 V`.
   - **ina219**: ficha `3.0–5.5 V` coincide con TI (`3–5.5 V`), aunque la guía de Adafruit indica `2.7–5.5 V`.
   - **hx711**: ficha `2.7–5.5 V`; la propia hoja de Avia varía entre `2.7~5.5 V` (Tabla 1, `VSUP`) y `2.6~5.5 V` (Tabla 2, `AVDD/DVDD/VSUP`).
3. **Rango de temperatura (`sht31`):** ficha `-40 a 85 °C`; Sensirion especifica `-40 a 125 °C` (rango recomendado de operación normal `5–60 °C`).
4. **Notación de dirección I2C (`vl53l0x`):** la hoja de ST escribe `0x52` (dirección de escritura de 8 bits), mientras que la ficha y librerías usan `0x29` (41, notación de 7 bits).
5. **Medidas de `load_cell_5kg`:** la ficha dice `80 × 12,7 × 12,7 mm` en `figures` (y `size [116.0, 12.9, 14.0]`), mientras que la hoja oficial del `TAL220B` indica `55 × 12,7 × 12,7 mm` (`80 mm` suele corresponder a `TAL220`).
6. **Nomenclatura de pines (`hx711`):** el chip de Avia usa `INA-/INA+`, `INB-/INB+`, `DOUT`, `PD_SCK`, `AVDD/DVDD/VSUP`, `AGND`; la ficha usa los rótulos de placa breakout (`E+`, `E-`, `A-`, `A+`, `B-`, `B+`, `DT`, `SCK`, `VCC`, `GND`).

## Qué no se encontró

- **`mass_g`** (peso del módulo completo o de la sonda con cable) no aparece en ninguna de las hojas de datos ni en las páginas de placa consultadas para los 9 componentes.
- **`ina219`**: el ohmiaje exacto de la resistencia shunt externa (`0.1 Ω`) no forma parte del chip (la guía de Adafruit solo cita `±3.2A Max`).
- **`vl53l0x`**: el código de fuera de rango `8190` y el mapa completo de registros no están en la hoja `DS11555` de ST (ST remite a la API `STSW-IMG005` / `UM2039`).
- **`ds18b20`**: las dimensiones de la sonda estanca con cable (`108 × 6,8 × 6,8 mm`) no figuran en la hoja de Maxim (que solo documenta encapsulados TO-92, SO y µSOP).
