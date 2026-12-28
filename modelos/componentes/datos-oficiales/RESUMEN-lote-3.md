# Resumen Lote 3: datos oficiales de pines y cifras

Se han investigado y documentado los 9 tipos del lote 3 en `modelos/componentes/datos-oficiales/`, usando únicamente URLs abiertas (HTTP 200) y leídas literalmente (texto e imágenes de PDF cuando el contenido no era texto extraíble). No se ha modificado ninguna `ficha.json`, código ni estado de git.

## Archivos entregados
- `stepper_28byj48.json`
- `stepper_nema17.json`
- `motor_brushless_2212.json`
- `motor_n20_encoder.json`
- `motor_jgb37_520.json`
- `solenoid_jf0530b.json`
- `water_pump.json`
- `fan_4010.json`
- `encoder_ky040.json`

## Qué se encontró por tipo

| Tipo | Origen principal | Qué se confirmó |
|---|---|---|
| `stepper_28byj48` | Hoja PDF 28BYJ-48 (Kiatronics), manual Joy-IT SBC-Moto1 (PDF), despiece Cookie Robotics | Pines 1-5 (`Blue`, `Pink`, `Yellow`, `Orange`, `Red` común), 5 V DC, 50 Ω ±7 %, par >34,3 mN·m, >600 Hz in-traction / >1000 Hz out-traction, relación 1/64 (2048 pasos enteros / 4096 medios pasos), dimensiones mecánicas y secuencia antihoraria. |
| `stepper_nema17` | Catálogo MotionKing `MK1106 Rev.04` (17HS4401) y hoja HandsonTec (17HS4401S) | Pares de bobina (`BLK`/`GRN` y `RED`/`BLU`), 1,8° (200 pasos/vuelta), 1,5 Ω, 40 N·cm mín. (43 N·cm en 17HS4401S), 1,7 A/fase, 2,8 mH, 2,6 V DC, inercia 54 g·cm², 280 g, 42,3 × 42,3 × 40 mm. |
| `motor_brushless_2212` | Hoja PDF `BLDC_A2212_13T.pdf` (RhydoLabz) y tienda Hub360 | 3 fases con conectores banana de 3,5 mm, 2–3S LiPo, 1000 RPM/V, 0,090 Ω, 0,5 A @10 V (p. 1), 52,7 g, 28 × 28 mm campana, eje 3,2 mm, 14 polos, 13 A máx. (60 s), 150 W máx. |
| `motor_n20_encoder` | Páginas oficiales Pololu `#5164` y `#4761` | Pinout JST SH 6 pines de Pololu, tabla exacta de `HPCB 6V 100:1` (`#5190`: 330 rpm, 150 mA, 1,5 A, 1,6 kg·cm) y `HP 6V 100:1` (`#5164`: 310 rpm, 100 mA, 1,6 A, 1,7 kg·cm), relación exacta 100,37:1, encoder 12 CPR, VCC 2,7–18 V, pull-ups 10 kΩ. |
| `motor_jgb37_520` | Página del fabricante ASLONG (`JGB37-520B`) | Colores de los 6 hilos (rojo/blanco motor, azul/negro encoder, amarillo/verde señales), 12 V (6–15 V), 120 mA vacío, 1 A bloqueado, 11 PPR en motor, 180 g (30:1). |
| `solenoid_jf0530b` | Tienda Makers Electronics | 2 cables desnudos (18 cm), 12 V DC, 300 mA (40 Ω implícitos), carrera 10 mm, fuerza 5 N, cuerpo 30 × 13 × 15 mm, émbolo Ø6 × 60 mm, aviso de uso intermitente. |
| `water_pump` | Tienda Voltaat | Interfaz de 2 cables, 2,5–6 V DC, 130–220 mA, 0,4–1,5 W, 80–120 L/h, altura 40–110 cm, Ø24 × 45 × 33 mm, salida Ø7,5/4,7 mm, uso solo sumergido, motor brushless magnético. |
| `fan_4010` | Hoja oficial Delta Electronics `AFB0405MA-A.pdf` | Cables rojo (+) / negro (-), 5 V DC (4,5–5,5 V), 5000 rpm, 0,05 A típ. / 0,10 A máx. (0,25 / 0,50 W), 14,0 g, 40 × 40 × 10 mm, protección contra inversión de polaridad y corte por rotor bloqueado. |
| `encoder_ky040` | Hoja PDF HandsonTec (`Rotary Encoder.pdf`) | Pines `CLK`, `DT`, `SW`, `+` (5 V), `GND`; pull-ups `R2`/`R3` de 10 kΩ en `CLK` y `DT`, ninguna en `SW`; sentido CW cambia antes `CLK`; 30 × 18 × 30 mm. |

## Discrepancias principales respecto a las fichas actuales
- **`stepper_28byj48`**: La ficha menciona relación real `63,68`, pero ni la hoja de Kiatronics ni `cookierobotics.com/042/` recogen `63,68` (ambas dan `1/64`). Además, el orden de `stepper.order` en la ficha no coincide con la numeración física del conector JST XHP-5 (`1=Blue, 2=Pink, 3=Yellow, 4=Orange, 5=Red`).
- **`stepper_nema17`**: Faltan en la ficha la corriente nominal (`1,7 A`), inductancia (`2,8 mH`), tensión de fase (`2,6 V`) e inercia (`54 g·cm²`). HandsonTec (17HS4401S) da `43 N·cm` frente a los `40 N·cm` mín. de MotionKing (17HS4401). El orden físico `A+, B+, A-, B-` del conector no está fijado en ninguno de los dos PDF.
- **`motor_brushless_2212`**: La propia hoja PDF `BLDC_A2212_13T.pdf` se contradice en la corriente en vacío a 10 V (`0.5A @10V` en p. 1 vs `0.75A @10V` en `IO TEST DATA` en p. 3). Peso `52,7 g` vs `52 g` en la ficha.
- **`motor_n20_encoder`**: Las cifras de la ficha (`330 rpm`, `150 mA`, `1,5 A`) coinciden con **Pololu HPCB 6V 100:1 (`#5190`)**, no con `HP 6V` (`#5164`: `310 rpm`, `100 mA`, `1,6 A`). El orden de pines de la ficha (`M1, GND, A, B, VCC, M2`) difiere del de Pololu (`1:GND, 2:B, 3:A, 4:VCC, 5:M2, 6:M1`). El encoder Pololu es `12 CPR` (3 PPR/canal, ~1204 flancos/vuelta con `100,37:1`) y acepta `2,7–18 V`, frente a los `7 PPR` (2800 flancos) y `3,3–5,5 V` de la ficha.
- **`motor_jgb37_520`**: En la tabla de ASLONG (la misma URL citada en la ficha), **30:1 corresponde a 333 rpm (180 g)** y **178 rpm corresponde a 56:1 (188 g)**; la ficha mezcla `178 rpm` con `30:1`. Además `motor.min_V` es `3.0 V` en el objeto pero `6 a 15 V` en `figures` y en ASLONG.
- **`solenoid_jf0530b`**: Coinciden 12 V, 300 mA, 10 mm y 5 N. El cuerpo en la tienda es `30 × 13 × 15 mm` frente a `size[0] = 16.0 mm` en la ficha.
- **`water_pump`**: Rango `2,5–6 V` y `130–220 mA` en Voltaat (ficha dice `3 a 6 V` y `100 a 220 mA` en `figures`), motor interno brushless magnético, largo `45 mm` vs `size[0] = 60.5 mm`.
- **`fan_4010`**: El Delta `AFB0405MA-A` (40×40×10 mm, 5 V, 5000 rpm) consume `50 mA` típ. / `100 mA` máx. (la ficha asume `130 mA` / `350 mA`), corta la corriente en rotor bloqueado, opera de `4,5 a 5,5 V` (ficha desde `3,5 V`) y pesa `14 g` (ficha `12 g`).
- **`encoder_ky040`**: El PDF de HandsonTec se contradice entre `20` pulsos/vuelta (p. 1) y `thirty` posiciones (p. 2), solo especifica `5 V` (ficha `3,3–5,5 V`), y cada clic alterna ambos interruptores abiertos/cerrados (medio ciclo por clic, no un ciclo completo).

## Datos no encontrados
- **`stepper_28byj48`**: `mass_g` (`34 g`) y relación exacta `63,68:1`.
- **`stepper_nema17`**: `stepper.max_hz` (`3000 pasos/s`), orden físico exacto del conector de 4 vías.
- **`motor_brushless_2212`**: fabricante original único del A2212 genérico e inercia (`120 g·cm²`).
- **`motor_n20_encoder`**: `motor.min_V` (`1,5 V`), `motor.max_V` (`9,0 V`), `motor.encoder.idle_mA` (`10 mA`), `motor.inertia_gcm2` (`500 g·cm²`) y `mass_g` (`12 g`).
- **`motor_jgb37_520`**: asignación exacta de amarillo/verde a canal A/B, consumo del encoder (`10 mA`) e inercia (`300 g·cm²`).
- **`solenoid_jf0530b`**: hoja oficial del fabricante, `mass_g` (`35 g`), `pull_V` (`9 V`) y tensión de soltado (`3,6 V`).
- **`water_pump`**: hoja oficial del fabricante (el PDF de Soldered 101844 en `mouser.lt` devolvió HTML antibots), `rpm` (`6000`), `stall_mA` (`500 mA`), inercia (`2 g·cm²`) y `mass_g` (`25 g`).
- **`fan_4010`**: inercia (`20 g·cm²`) y pico de corriente antes del corte por rotor bloqueado.
- **`encoder_ky040`**: hoja oficial del encoder mecánico original, `sensor.idle_mA` (`1 mA`) y `mass_g` (`10 g`).

## URLs comprobadas (14 únicas, todas HTTP 200)
- `https://components101.com/sites/default/files/component_datasheet/28byj48-step-motor-datasheet.pdf`
- `https://cookierobotics.com/042/`
- `https://hub360.cc/shop/0592-brushless-motor-a2212-1000kv-12400`
- `https://makerselectronics.com/product/jf-0530b-linear-solenoid-push-type-12v-300ma-10mm-5n/`
- `https://www.aslongdcmotor.com/sale-14416958-aslong-jgb37-520b-encoder-geared-motor-industrial-dc-geared-motors-960rpm.html`
- `https://www.delta-fan.com/Download/Spec/AFB0405MA-A.pdf`
- `https://www.gotronic.fr/pj2-manuel-utilisateur-4140.pdf`
- `https://www.handsontec.com/dataspecs/17HS4401S.pdf`
- `https://www.handsontec.com/dataspecs/module/Rotary%20Encoder.pdf`
- `https://www.laskakit.cz/user/related_files/17hsxxxx-motionking.pdf`
- `https://www.pololu.com/product/4761`
- `https://www.pololu.com/product/5164`
- `https://www.rhydolabz.com/documents/26/BLDC_A2212_13T.pdf`
- `https://www.voltaat.com/products/mini-submersible-water-pump`
