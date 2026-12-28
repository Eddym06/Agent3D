# Resumen del lote 5 — Datos oficiales de pines y cifras

Tipos cubiertos (9/9): `soil_capacitive`, `soil_resistive`, `water_level`, `gas_mq2`, `flame`, `sound_ky037`, `joystick_ky023`, `hall_a3144`, `vibration_sw420`.

Todas las URLs citadas en los 9 JSON se descargaron y leyeron directamente durante este encargo (HTTP 200). No se modificó ninguna ficha ni código del repositorio.

## Fuentes verificadas utilizadas

| Tipo | Fuente | Origen |
|---|---|---|
| `soil_capacitive` | DFRobot Wiki `sen0193` (redirige desde `Capacitive_Soil_Moisture_Sensor_SKU_SEN0193`) | placa |
| `soil_resistive` | HandsonTec `Soil Moisture Sensor.pdf` (SSR1025) y página de producto | tienda |
| `soil_resistive` | Texas Instruments `lm393.pdf` (comparador LM393) | fabricante |
| `water_level` | HandsonTec `Water Level Sensor.pdf` (SSR1037) | tienda |
| `gas_mq2` | Hanwei MQ-2 `MQ2.pdf` (vía Pololu) | fabricante |
| `flame` | Seeed Studio Wiki `Grove-Flame_Sensor/` | placa |
| `flame` | Joy-IT SensorKit `ky-026` | placa |
| `flame` | Texas Instruments `lm393.pdf` (comparador LM393) | fabricante |
| `sound_ky037` | Joy-IT SensorKit `ky-037` | placa |
| `sound_ky037` | Texas Instruments `lm393.pdf` (comparador LM393) | fabricante |
| `joystick_ky023` | Joy-IT SensorKit `ky-023` | placa |
| `hall_a3144` | Allegro MicroSystems `3141 thru 3144` (Data Sheet 27621.6*, PDF en Princeton MAE412) | fabricante |
| `hall_a3144` | Components101 `hall-effect-sensor-module` | tienda |
| `vibration_sw420` | HandsonTec `Vibration Sensor.pdf` (SSR1064) | tienda |
| `vibration_sw420` | Components101 `sw-420-vibration-sensor-module` | tienda |
| `vibration_sw420` | Texas Instruments `lm393.pdf` (comparador LM393) | fabricante |

## Hallazgos y discrepancias principales

1. **`soil_capacitive`**
   - Confirmado con DFRobot SEN0193: 3,3–5,5 VDC, salida 0–3,0 VDC, consumo 5 mA, conector PH2.0-3P, dimensiones 3,86 × 0,905 in (~98,04 × 22,99 mm) y peso 15 g.
   - Discrepancias / matices: la URL citada en la ficha redirige a `https://wiki.dfrobot.com/sen0193`; la wiki no publica los valores fijos 3,0 V (seco) / 1,2 V (empapado) sino que indica calibración `AirValue` / `WaterValue`.
2. **`soil_resistive`**
   - Confirmado con HandsonTec SSR1025 (p. 2–3): orden de pines `VCC, GND, DO, AO`, AO baja con tierra mojada y DO cae a LOW al superar el umbral del potenciómetro.
   - Discrepancias: `VCC` máx. es **5,0 Vdc** en HandsonTec (ficha: 5,5 V; el LM393 solo admite 2–30 V). El consumo de 15 mA no figura en HandsonTec (LM393 solo: 1–2,5 mA). Peso de envío listado en la web: **30 g** (ficha: 12 g). HandsonTec se contradice ligeramente entre p. 1 (PCB 3×1,5 cm, sonda 6×3 cm, cable ~21 cm) y p. 2 (PCB 32×14 mm, sonda 60×20 mm, cable 200 mm).
3. **`water_level`**
   - Confirmado con HandsonTec SSR1037 (p. 1–4): pines `S, + (VCC), - (GND)`, salida analógica dependiente de `VCC`, valor 0 en seco, zona de detección 40 × 16 mm, recomendación de no alimentar continuamente por corrosión.
   - Discrepancias: tensión **3–5 Vdc** (recomendado 3,3–5 V en p. 2; ficha: 3,3–5,5 V). Placa sola **59–60 × 20 mm** (ficha: 71,1 × 20 mm incluyendo pines).
4. **`gas_mq2`**
   - Confirmado con Hanwei/Pololu `MQ2.pdf` (p. 1–2): calentador `VH` 5,0 V ± 0,2 V, resistencia `RH` 31 Ω ± 3 Ω, potencia `PH` ≤ 900 mW (≤ 180 mA a 5 V; típ. ~161 mA), concentración 300–10 000 ppm, `Rs` 2–20 kΩ (2000 ppm C3H8), sensibilidad `S ≥ 5`, precalentamiento > 48 h.
   - Discrepancias / matices: el sensor MQ-2 desnudo es de 6 pines y no tiene comparador ni pin `DO`; `VCC, GND, DO, AO` son añadidos de la placa genérica. La ficha no modela el precalentamiento ni la curva logarítmica `Rs/Ro`.
5. **`flame`**
   - Confirmado con Seeed Grove Flame Sensor: rango espectral 760–1100 nm (típ. 940 nm, YG1006), alcance 0–1 m, respuesta 15 µs, -25 a 85 °C, `DO = 0` al detectar llama.
   - Discrepancias: **polaridad opuesta de `DO`** entre Grove (**activo LOW**) y Joy-IT KY-026 (**activo HIGH** al superar el umbral del comparador LM393). En `AO`, Joy-IT confirma que la señal está invertida (baja al subir IR). En tensión y consumo, Grove especifica **4,75–5,30 VDC y 20 mA** (ficha: 3,3–5,5 V y 15 mA). Grove usa conector de 4 hilos (`5V, GND, NC, D2`) sin `AO`.
6. **`sound_ky037`**
   - Confirmado con Joy-IT KY-037: `AO` invertida (baja al subir el ruido), `DO` del comparador LM393 sube a HIGH sobre el umbral, usable a 3,3 V y 5 V.
   - Discrepancias / matices: los valores 0,5–0,1 × `VCC` para `AO` y el consumo total de 5 mA no aparecen en Joy-IT (solo el LM393 solo consume 1–2,5 mA).
7. **`joystick_ky023`**
   - Confirmado con Joy-IT KY-023: dos potenciómetros (`VRx`, `VRy`) en el centro en reposo (`VCC/2`), pulsador (`Button`/`SW`) activo en LOW que une a `GND` y requiere pull-up, ejemplos a 3,3 V y 5 V.
   - Sin contradicciones funcionales con la ficha.
8. **`hall_a3144`**
   - Confirmado con hoja oficial Allegro MicroSystems `3141 thru 3144` (Data Sheet 27621.6*, PDF escaneado leído visualmente p. 1–4): pines vistos desde la cara marcada `1 SUPPLY, 2 GROUND, 3 OUTPUT` (colector abierto, activo en LOW con campo > `BOP`), `VOUT(SAT)` 175 mV típ. / 400 mV máx. a 20 mA, `IOUT` máx. 25 mA, `BOP` 70–350 G, `BRP` 50–330 G, `Bhys` mín. 20 / típ. 55 G.
   - Discrepancias: **tensión mínima del chip A3144 = 4,5 V** (rango **4,5–24 V**; ficha: 3,3–5,5 V; Components101 para el módulo: 5 V DC). Consumo del chip solo: **4,4 mA típ. / 9,0 mA máx.** OFF a 8 V (~4,2 mA OFF y ~6,0 mA ON a 5 V en gráfica p. 3; ficha: 8 mA). Polaridad `DO`: **activo LOW en el chip**, mientras Components101 describe el módulo con LM393 como **activo HIGH con imán**. PCB en Components101: 32 × 12 mm.
9. **`vibration_sw420`**
   - Confirmado con HandsonTec SSR1064 (p. 1–2) y Components101: pines `VCC, GND, DO`, interruptor SW-420 normalmente cerrado (NC), `DO` = LOW en reposo y HIGH al vibrar, PCB 32 × 14 mm.
   - Discrepancias: `VCC` máx. **5,0 V** (ficha: 5,5 V); consumo listado en Components101 = **15 mA** (ficha: 10 mA; LM393 solo: 1–2,5 mA).

## Qué no se encontró

- Orden físico de pines en texto para `soil_capacitive` (wiki DFRobot), `sound_ky037` y `joystick_ky023` (Joy-IT).
- Hojas de datos de fabricante original para los módulos genéricos sin marca (`soil_resistive`/FC-28, `water_level`, `sound_ky037`, `joystick_ky023`, `vibration_sw420`) y para el fototransistor `YG1006` (`flame`).
- Consumos totales exactos en mA de las placas completas `soil_resistive`, `water_level`, `gas_mq2`, `sound_ky037`, `joystick_ky023` y `hall_a3144`.
- Pesos netos exactos de los módulos genéricos (`water_level`, `gas_mq2`, `flame`, `sound_ky037`, `joystick_ky023`, `hall_a3144`, `vibration_sw420`) y peso sin embalaje de `soil_resistive`.
- Curvas exactas de salida analógica en función de la magnitud física para `soil_capacitive`, `soil_resistive`, `water_level`, `flame` y `sound_ky037`.
- Valor óhmico de los potenciómetros de `joystick_ky023` en la página oficial de Joy-IT.
