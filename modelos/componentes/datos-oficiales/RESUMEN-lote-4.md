# Resumen del lote 4 — Datos oficiales de pines y cifras

Tipos cubiertos (9/9): `relay_module`, `buzzer_ky006`, `keypad_4x4`, `regulator_lm2596`, `charger_tp4056`, `rocker_switch`, `battery_18650_2`, `battery_lipo_2s`, `dht11`.

Todas las URLs citadas en los 9 JSON se descargaron y leyeron directamente durante este encargo (HTTP 200). No se modificó ninguna ficha ni código del repositorio.

## Fuentes verificadas utilizadas

| Tipo | Fuente | Origen |
|---|---|---|
| `relay_module` | Songle `SRD-05VDC-SL-C.pdf` (vía HandsonTec) | fabricante |
| `relay_module` | HandsonTec `1Ch-relay.pdf` (MDU1091) | tienda |
| `buzzer_ky006` | Joy-IT SensorKit `ky-006` | placa |
| `buzzer_ky006` | HandsonTec `passive buzzer.pdf` (MDU1126) | tienda |
| `keypad_4x4` | Parallax #27899 `DS-16038.pdf` (vía SparkFun) | fabricante |
| `keypad_4x4` | Adafruit `matrix-keypad.pdf` (PID 3844) | placa |
| `keypad_4x4` | HandsonTec `4x4-matrix-membrance-keypad` | tienda |
| `regulator_lm2596` | Texas Instruments `lm2596.pdf` (SNVS124G, mar. 2023) | fabricante |
| `regulator_lm2596` | Reichelt `ME134.pdf` (módulo reductor LM2596) | tienda |
| `charger_tp4056` | NanJing Top Power ASIC `TP4056.pdf` (vía SparkFun CDN) | fabricante |
| `charger_tp4056` | HandsonTec `18650-Lithium charger.pdf` (TP4056 + DW01A + FS8205A) | tienda |
| `rocker_switch` | NCR `KCD1-101F.pdf` | fabricante |
| `battery_18650_2` | Samsung SDI `ICR18650-26F.pdf` (vía BatterySpace) | fabricante |
| `battery_18650_2` | SparkFun `battery-holder-2x18650-wire-leads.html` (PRT-12900) | placa |
| `battery_18650_2` | HandsonTec `18650 x2 holder.pdf` (ASS-1053) | tienda |
| `battery_lipo_2s` | SparkFun `PRT-11855_Web.pdf` (vía DigiKey) | placa |
| `dht11` | Aosong `DHT11_20180119.pdf` (V1.3, vía Akizuki Denshi) | fabricante |
| `dht11` | Aosong `DHT11_Aosong.pdf` (versión clásica, vía ElectronicosCaldas) | fabricante |

## Hallazgos y discrepancias principales

1. **`relay_module`**
   - Confirmado: bobina Songle SRD-05VDC-SL-C de 70 Ω (±10 %), 0,36 W, activa en bajo en el módulo con optoacoplador.
   - Discrepancias: `coil_mA` = 72 mA vs **71,4 mA** en hoja Songle; `min_V` = 4,0 V vs **3,75 VDC** (75 % de 5 V) de pull-in; resistencia de contactos = 0,05 Ω vs **100 mΩ máx.**; capacidad nominal en Form C (NC+NO) es **7 A 28 VDC / 10 A 125 VAC / 7 A 240 VAC** (10 A 250 VAC solo se anuncia en el módulo o en Form A).
2. **`buzzer_ky006`**
   - Confirmado: 3–5 V (HandsonTec) / 3,3–5 V (Joy-IT), dimensiones 18,5 × 15 mm, frecuencia 1,5–2,5 kHz, paso 2,54 mm.
   - Discrepancia: el pin central se llama `NC` en la ficha, mientras Joy-IT y HandsonTec lo rotulan **`+V`** (sin uso en el código de ejemplo Arduino).
3. **`keypad_4x4`**
   - Confirmado: 24 VDC / 30 mA máx., 0–50 °C, teclado 69 × 76 mm, cable 20 × 88 mm. En Parallax #27899 (`DS-16038.pdf`, p. 2) de izquierda a derecha visto de frente el orden es `R1, R2, R3, R4, C1, C2, C3, C4` (coincide con la ficha).
   - Discrepancias: **Adafruit PID 3844** usa el orden inverso por bloques (`C1, C2, C3, C4, R1, R2, R3, R4`). El peso de envío listado en HandsonTec es 30 g frente a 8 g estimados en la ficha.
4. **`regulator_lm2596`**
   - Confirmado: frecuencia 150 kHz, `IQ` típico 5 mA (máx. 10 mA), rango de entrada del módulo 4–40 V y salida 1,25–35 V (Reichelt ME134).
   - Discrepancias: el chip TI indica **`VIN` mín. 4,5 V** (no 4,0 V) y salida hasta **37 V**; `dropout_V` = 1,5 V en la ficha vs **2,0 V mín.** en la hoja del módulo ME134 (en gráfica TI Fig. 7-6, ~0,9 V a 1 A y ~1,25 V a 3 A a 25 °C); rendimiento típico de TI varía entre **73 % (3,3 V), 80 % (5 V) y 90 % (12 V)** a 3 A frente al 82 % fijo de la ficha.
5. **`charger_tp4056`**
   - Confirmado: carga a 4,2 V (±1,5 %), corriente 1 A (950–1050 mA) con `RPROG = 1,2 kΩ`, entrada recomendada del módulo 4,5–5,5 V, terminación C/10 y carga lenta (trickle) de 130 mA bajo 2,9 V.
   - Discrepancias: `idle_mA` = 3 mA en la ficha vs **150 µA típ. (500 µA máx.)** en carga y **55 µA típ.** en standby/apagado para el chip TP4056 solo; rango de entrada del chip **4,0–8,0 V**; la simplificación `B-` unido a `OUT-` omite el MOSFET doble FS8205A + DW01A (ya advertido en la ficha).
6. **`rocker_switch`**
   - Confirmado: SPST ON-OFF de 2 patas, vida útil ≥10 000 ciclos, aislamiento ≥100 MΩ.
   - Discrepancias: en NCR KCD1-101F la corriente nominal es **6 A 250 VAC / 10 A 125 VAC** (los 3 A 250 VAC de la ficha corresponden a la serie KCD5). Resistencia de contacto: **≤30 mΩ** (con posible errata `≤50MΩ` en la columna derecha de la misma página). Medidas NCR: 15,0 × 10,5 × 16,3 mm frente a 16,0 × 10,8 × 15,8 mm en la ficha.
7. **`battery_18650_2`**
   - Confirmado: celda Samsung SDI ICR18650-26F: 3,7 V nominal, carga 4,2 ±0,05 V, 2600 mAh nominal (2550 mAh mín.), descarga máx. 5,2 A, carga estándar 1,3 A.
   - Discrepancias: tensión de corte de descarga **2,75 V** (no 3,0 V); impedancia interna inicial **≤100 mΩ** (AC 1 kHz, frente a 70 mΩ / 150 mΩ en la ficha); los portapilas comerciales consultados (SparkFun PRT-12900 y HandsonTec ASS-1053) vienen cableados **solo en serie**, no con opción paralelo; medidas SparkFun: 74,5 × 40,8 × 17,7 mm (ficha: 84,2 × 40,2 × 20,9 mm).
8. **`battery_lipo_2s`**
   - Confirmado: paquete 2S 7,4 V 1000 mAh, 25C continua, conector de equilibrado JST-XH y descarga Dean's (SparkFun PRT-11855), sin protección integrada.
   - Discrepancias: peso **85 g** en PRT-11855 (ficha: 55 g); medidas **70 × 35 × 18 mm** (ficha: 99,5 × 35,3 × 15,1 mm); en la ficha `B1` no da tensión, mientras en una 2S real es el punto medio entre celdas (~3,7–4,2 V).
9. **`dht11`**
   - Confirmado: alimentación 3,3–5,5 V, protocolo Aosong 1-wire (40 bits, incompatible con Dallas 1-Wire), pull-up externa 4,7 kΩ, pulso de inicio ≥18 ms (10/20/50 ms en Tabla 10 V1.3).
   - Discrepancias: `every_ms` = 1000 ms en la ficha vs **>2000 ms (2 s)** en **ambas** revisiones oficiales de Aosong; `idle_mA` = 1,5 mA en la ficha corresponde al consumo **máximo en medición** de la hoja clásica (1,0 mA máx. en V1.3), mientras el **standby** es 40–60 µA. La revisión V1.3 (2017-03-31) amplía los rangos a 5–95 %RH y -20–60 °C (la celda máx. quedó en blanco en la Tabla 2, p. 4).

## Qué no se encontró

- Pesos exactos de los módulos genéricos sin fabricante (`relay_module` completo, `buzzer_ky006`, `regulator_lm2596`, `charger_tp4056`, `rocker_switch`, `dht11` módulo 3 pines) y del portapilas `battery_18650_2` vacío.
- Curva OCV vs SoC completa oficial para ICR18650-26F ni para celda LiPo 2S 1000 mAh.
- Resistencia interna exacta de la celda LiPo 2S 1000 mAh.
- Pinout oficial de JST-XH (`jst-mfg.com/.../eXH.pdf` devolvió HTTP 403, por lo que no se citó).
