# Informe: tanda 3, lote 4 (humedad y ambiente)

Se completaron las **8 piezas** del lote 4 siguiendo `modelos/.agents/skills/componentes-electronicos/SKILL.md` y sus referencias. Todas cumplen `node modelos/ver-componente.mjs` (**CUMPLE**) tras un mínimo de **3 vueltas** cada una y respetan los límites de `ENCARGO-tanda-3.md` (`≤ 30 000` triángulos, `≤ 12` mallas, `≤ 900 kB`).

## Resumen por pieza

| ID | Resultado | Triángulos | Mallas | Tamaño | Vueltas | Tiempo aprox. | Fuentes principales (planos/datos) | Lo más flojo que queda |
|---|---|---|---|---|---|---|---|---|
| `humedad-suelo-capacitivo` | CUMPLE | 4 882 | 10 | 275 kB | 3 | ~4 min | [DFRobot SEN0193](https://wiki.dfrobot.com/Capacitive_Soil_Moisture_Sensor_SKU_SEN0193), TI TL555 (fuente inexistente, sin verificar), [How2Electronics v1.2](https://how2electronics.com/interface-capacitive-soil-moisture-sensor-arduino/) | Sin cable/arnés JST-PH 3 hilos conectado ni valores serigrafiados en los SMD. |
| `humedad-suelo-resistivo` | CUMPLE | 7 556 | 12 | 378 kB | 3 | ~4 min | [TI LM393](https://www.ti.com/lit/ds/symlink/lm393.pdf), [Electropeak FC-28](https://electropeak.com/learn/interfacing-soil-moisture-sensor-with-arduino/), Components101 FC-28 (fuente inexistente, sin verificar) | No incluye los 2 cables puente hembra-hembra entre horquilla y placa comparadora. |
| `dht11` | CUMPLE | 5 658 | 12 | 297 kB | 3 | ~3 min | [Mouser DHT11 PDF](https://www.mouser.com/datasheet/2/758/DHT11-Technical-Data-Sheet-Translated-Version-1143054.pdf), HandsOn DHT11 PDF (fuente inexistente, sin verificar) | Sin espacio frontal bajo la carcasa para los 3 rótulos completos (`VCC DAT GND` van en el dorso). |
| `sht31` | CUMPLE | 6 128 | 10 | 260 kB | 3 | ~3 min | Sensirion SHT3x-DIS PDF (fuente inexistente, sin verificar), [Adafruit SHT31-D Pinouts](https://learn.adafruit.com/adafruit-sht31-d-temperature-and-humidity-sensor-breakout/pinouts) | Sin conectores laterales STEMMA QT/Qwiic presentes en algunas revisiones. |
| `gas-mq2` | CUMPLE | 9 630 | 12 | 401 kB | 3 | ~3 min | [Pololu MQ-2 PDF](https://www.pololu.com/file/0J309/MQ2.pdf), HandsOn MQ-2 PDF (fuente inexistente, sin verificar), [TI LM393](https://www.ti.com/lit/ds/symlink/lm393.pdf) | La malla cilíndrica usa varillas y aros en lugar de tejido trenzado real. |
| `nivel-agua` | CUMPLE | 3 232 | 9 | 167 kB | 3 | ~2 min | [DigiKey Tutorial](https://www.digikey.es/es/maker/tutorials/2023/how-to-interface-a-water-level-sensor-with-arduino), [Especificaciones comerciales 62×20 mm](https://www.ebay.com/itm/254791848050) | Las marcas de graduación laterales no llevan cifras numéricas (`0..4`). |
| `llama` | CUMPLE | 4 902 | 11 | 243 kB | 3 | ~2 min | [TI LM393](https://www.ti.com/lit/ds/symlink/lm393.pdf), [Seeed Grove Flame Sensor](https://wiki.seeedstudio.com/Grove-Flame_Sensor/), DatasheetHub LM393 Flame (fuente inexistente, sin verificar) | Los codos de las 2 patas del fototransistor IR usan prismas a 90° en vez de arco curvo. |
| `microfono` | CUMPLE | 5 250 | 12 | 257 kB | 3 | ~3 min | [TI LM393](https://www.ti.com/lit/ds/symlink/lm393.pdf), Electropeak KY-037 (fuente inexistente, sin verificar), [Joy-IT KY-037](https://sensorkit.joy-it.net/en/sensors/ky-037) | El disco acústico frontal es liso sin textura de fieltro microperforado. |

## Notas de cumplimiento
- Se respetó tocar únicamente `modelos/componentes/<ID>/` de las 8 piezas del lote 4 y este informe (`INFORME-tanda-3-lote-4.md`). No se modificaron `backend/`, `frontend/`, `docs/`, `library/` ni el kit común (`kit-electronica.mjs`), no se ejecutó `scripts/componente.py`, no se usaron subagentes, no se instalaron dependencias y no se hicieron commits.
- Ningún modelo incluye marcas comerciales, logotipos ni nombres comerciales; únicamente referencias técnicas de chip/sensor (`TL555C`, `YL-69`, `FC-28`, `LM393`, `DHT11`, `SHT31`, `MQ-2`, `YG1006`) y serigrafía funcional de pines.
- Materiales de iluminación verificados en `ficha.json`: `led_pwr` y `led_do` (`humedad-suelo-resistivo`, `gas-mq2`, `llama`, `microfono`), y `led_pwr` (`dht11`, `nivel-agua`).
- En los módulos genéricos sin hoja oficial de fabricante único se documentó explícitamente en cada `NOTAS.md`, cotejando al menos dos fuentes independientes y marcando los datos como `assumed`.
- Todos los `modelo.glb` quedaron entre `167 kB` y `401 kB`, muy por debajo del tope de `900 kB`.
