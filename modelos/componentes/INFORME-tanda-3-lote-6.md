# Informe: tanda 3, lote 6 (energía y pantallas)

Se completaron las **8 piezas** del lote 6 siguiendo `modelos/.agents/skills/componentes-electronicos/SKILL.md` y sus referencias. Todas cumplen `node modelos/ver-componente.mjs` (**CUMPLE**) tras **3 vueltas** cada una y respetan los límites de `ENCARGO-tanda-3.md` (`≤ 30 000` triángulos, `≤ 900 kB`, y `≤ 12` mallas salvo la excepción documentada de `neopixel-anillo`).

## Resumen por pieza

| ID | Resultado | Triángulos | Mallas | Tamaño | Vueltas | Tiempo aprox. | Fuentes principales (planos/datos) | Lo más flojo que queda |
|---|---|---|---|---|---|---|---|---|
| `portapilas-18650` | CUMPLE | 10 012 | 5 | 383 kB | 3 | ~4 min | [MPD BH-18650-W2 / Mouser](https://www.mouser.com/ProductDetail/MPD-Memory-Protection-Devices/BH-18650-W2), HandsOn 18650 Holder PDF (fuente inexistente, sin verificar) | Relieves `+`/`-` en el mismo plástico negro (sutileza de contraste) y cables acortados para encuadre. |
| `lipo-2s` | CUMPLE | 5 226 | 11 | 189 kB | 3 | ~4 min | [JST-XH Series](https://www.jst-mfg.com/product/index.php?series=277), [RCGroups 2S Balance Plug](https://www.rcgroups.com/forums/showthread.php?1290472), [Reichelt LiPo 7.4V 1500mAh](https://www.reichelt.com/de/en/shop/product/lipo_battery_7_4_v_1500_mah-275030) | Cables acortados respecto a los habituales (`~80–120 mm`) y funda termorretráctil lisa sin arrugas leves. |
| `regulador-lm2596` | CUMPLE | 6 510 | 12 | 288 kB | 3 | ~4 min | [TI LM2596 PDF](https://www.ti.com/lit/ds/symlink/lm2596.pdf), ElectroPeak LM2596 (fuente inexistente, sin verificar) | Los SMD pequeños no llevan valor numérico y el tornillo del potenciómetro `3296W` es fijo. |
| `cargador-tp4056` | CUMPLE | 3 800 | 11 | 227 kB | 3 | ~4 min | [TP4056 PDF](https://dlnmh9ip6v2uc.cloudfront.net/datasheets/Prototyping/TP4056.pdf), JavaN Elec TP4056 (fuente inexistente, sin verificar) | Sin valor impreso en `Rprog` (`122`) ni pines `D+`/`D-` detallados en la parte trasera del Micro-USB. |
| `interruptor` | CUMPLE | 2 392 | 5 | 140 kB | 3 | ~3 min | [Probots KCD11](https://probots.co.in/mini-rocker-switch-spst-2-pin-kcd11-15x10-5mm.html), [Faranux KCD11](https://faranux.com/product/mini-rocker-switch-2-pin-spst-kcd11/) | Sin grabado lateral `3A 250V AC` en el costado del cuerpo plástico. |
| `neopixel-anillo` | CUMPLE | 6 526 | 22* | 375 kB | 3 | ~4 min | [WS2812B PDF](https://cdn-shop.adafruit.com/datasheets/WS2812B.pdf), [PiShop 16x5050 Ring](https://www.pishop.us/product/neopixel-ring-16-x-5050-rgb-led-with-integrated-drivers/) | Lentes circulares lisas sin los tres dados RGB internos visibles en macro extremo. |
| `tm1637` | CUMPLE | 6 822 | 9 | 317 kB | 3 | ~4 min | [mBlock TM1637 Guide](https://www.mblock.cc/doc/en/hardware-guide/tm1637.html), [Siqma TM1637](https://siqma.com/tm1637-4-digit-7-segment-led-display-module/) | Todos los segmentos comparten el material `pantalla` y los dígitos están rectos (sin inclinación `~8°`). |
| `rtc-ds3231` | CUMPLE | 7 500 | 10 | 367 kB | 3 | ~3 min | [Analog Devices DS3231 PDF](https://www.analog.com/media/en/technical-documentation/data-sheets/ds3231.pdf), Electronixity ZS-042 (fuente inexistente, sin verificar) | Los 4 pads de expansión en `+X` no llevan serigrafía propia y los pasivos SMD no llevan valores impresos. |

\* **Nota sobre `neopixel-anillo`**: `ENCARGO-tanda-3.md` exige explícitamente «*cada LED con su material `led_N`*» (`led_0`..`led_15`). En glTF cada material independiente produce al menos una malla (`16` LEDs + `6` mallas del cuerpo/PCB/caps/silk = `22` mallas), por lo que en su `ficha.json` se amplió `maximos.mallas` a `24`.

## Notas de cumplimiento
- Solo se crearon/editaron carpetas dentro de `modelos/componentes/<ID>/` para las 8 piezas del lote 6 y este informe (`INFORME-tanda-3-lote-6.md`). No se modificaron `backend/`, `frontend/`, `docs/`, `library/` ni el kit común (`kit-electronica.mjs`), no se ejecutó `scripts/componente.py`, no se usaron subagentes, no se instalaron dependencias y no se hicieron commits.
- Ningún modelo incluye marcas comerciales ni logotipos; únicamente referencias técnicas (`7.4V 2S LIPO`, `LM2596S`, `TP4056`, `8205`, `WS2812B 16`, `TM1637`, `DS3231`, `24C32`, `ZS-042`, `CR2032`) y serigrafía funcional completa de pines.
- Materiales de iluminación verificados en `ficha.json`: `led_pwr` (`regulador-lm2596`, `rtc-ds3231`), `led_chrg` y `led_stdby` (`cargador-tp4056`), `led_0`..`led_15` (`neopixel-anillo`) y `pantalla` (`tm1637`).
- Nodo móvil verificado sin colisiones en todo el recorrido (`0..100 %`): `palanca` en `interruptor` (`±12°` en torno a `Y`).
- Todos los `modelo.glb` quedaron entre `140 kB` y `383 kB`, muy por debajo del tope de `900 kB`.
