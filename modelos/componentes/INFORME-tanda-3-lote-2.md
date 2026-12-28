# Informe: tanda 3, lote 2 (sensores pedidos)

Se completaron las **7 piezas** del lote 2 siguiendo `modelos/.agents/skills/componentes-electronicos/SKILL.md` y sus referencias. Todas cumplen `node modelos/ver-componente.mjs` (**CUMPLE**) y respetan los límites de `ENCARGO-tanda-3.md` (`≤ 30 000` triángulos, `≤ 12` mallas, `≤ 900 kB`).

## Resumen por pieza

| ID | Resultado | Triángulos | Mallas | Tamaño | Vueltas | Tiempo aprox. | Fuentes principales (planos/datos) | Lo más flojo que queda |
|---|---|---|---|---|---|---|---|---|
| `encoder-ky040` | CUMPLE | 9 632 | 11 | 381 kB | 3 | ~3 min | [Alps Alpine EC11E](https://tech.alpsalpine.com/e/products/detail/EC11E15244B2/), [HandsOn PDF](https://www.handsontec.com/dataspecs/module/Rotary%20Encoder.pdf), [Addicore](https://www.addicore.com/products/ky-040-rotary-encoder-module) | Una vía pequeña en el dorso toca ligeramente la `C` de `CLK`; lotes reales varían entre 20 y 30 muescas/vuelta. |
| `joystick-ky023` | CUMPLE | 11 442 | 11 | 445 kB | 3 | ~3 min | [Alps Alpine RKJXV](https://tech.alpsalpine.com/e/products/detail/RKJXV122400R/), [Joy-IT KY-023](https://sensorkit.joy-it.net/en/sensors/ky-023) | Vista cenital cubierta por el capuchón `Ø25 mm` (como el real); balancín interno oculto. |
| `celda-carga-5kg` | CUMPLE | 17 850 | 8 | 606 kB | 3 | ~2 min | SparkFun TAL220B PDF (fuente inexistente, sin verificar), [Hestore YZC-131](https://www.hestore.hu/prod_getfile.php?id=11740) | Cables acortados (`36 mm`) para encuadre; resina opaca lechosa en vez de translúcida. |
| `hx711` | CUMPLE | 7 646 | 9 | 363 kB | 3 | ~2 min | [AVIA HX711 PDF](https://cdn.sparkfun.com/datasheets/Sensors/ForceFlex/hx711_english.pdf), [TinyTronics](https://www.tinytronics.nl/en/sensors/weight-pressure-force/hx711-load-cell-amplifier-module) | En el dorso una vía coincide parcialmente con la `A` de `RATE`; tiras de pines soldadas hacia `-Z`. |
| `ina219` | CUMPLE | 6 222 | 10 | 291 kB | 3 | ~2 min | [TI INA219 PDF](https://www.ti.com/lit/ds/symlink/ina219.pdf), DataCaptureControl (fuente inexistente, sin verificar) | Borna verde de `3,5 mm` con tornillos al ras; variante azul/sin soldar no se representa. |
| `bmp280` | CUMPLE | 4 694 | 10 | 219 kB | 3 | ~2 min | [Bosch BMP280 PDF](https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bmp280-ds001.pdf), [Components101](https://components101.com/sensors/gy-bmp280-module) | Puerto barométrico ciego a escala micro; variante `3.3V` sin regulador `5V`. |
| `ds18b20` | CUMPLE | 4 240 | 7 | 110 kB | 3 | ~2 min | [Analog Devices DS18B20 PDF](https://www.analog.com/media/en/technical-documentation/data-sheets/ds18b20.pdf), [Quick-Teck PDF](https://www.quick-teck.co.uk/orderinfo/datasheet/DS18B20_probe.pdf) | Cable PVC representado recto y acortado frente a `~1 m` real. |

## Incidencias técnicas resueltas
- Se respetó no modificar `backend/`, `frontend/`, `docs/`, `library/` ni el kit común (`kit-electronica.mjs`), sin ejecutar `scripts/componente.py`, sin instalar nada y sin hacer commits.
- En `hx711` e `ina219` se pasó explícitamente `face: "top"` a `addSOIC` y `addTransistorSOT23` (que en el kit común usan `"bot"` por defecto) y las cotas `bodyLen`/`bodyWid`/`bodyH`.
- En `joystick-ky023` se montaron nodos móviles anidados `eje_x -> eje_y` y se ajustó la holgura de la cúpula respecto al aro superior (`r = 6,95 mm`) para completar el barrido `±23°` sin colisiones.
- En `encoder-ky040` (`+`) y `joystick-ky023` (`+5V`), la serigrafía reproduce el rótulo real del módulo mientras `ficha.json` usa el identificador seguro `pin_VCC` (documentado en sus `NOTAS.md`).
- En `celda-carga-5kg` se construyó la barra en tres tramos para que tanto los 4 taladros roscados verticales (`2× M5`, `2× M4`) como el alivio flexural lateral en forma de `8` sean huecos reales.
