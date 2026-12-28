# neopixel-anillo

Anillo circular de **16 LED RGB direccionables 5050** (tipo **WS2812B**), `Ø 44.5 mm` exterior / `Ø 31.7 mm` interior, PCB negra mate en sándwich FR-4 con 4 pads pasantes (`5V`, `GND`, `DIN`, `DOUT`), condensadores SMD de desacoplo traseros y **un material propio `led_0`..`led_15` para cada LED**.

## Verificación
- Comando: `node modelos/ver-componente.mjs modelos/componentes/neopixel-anillo/modelo.glb` → **CUMPLE** (tras 3 vueltas).
- Triángulos: **6 526** (máx. 30 000).
- Mallas: **22** (excepción documentada en `ficha.json` con `maximos.mallas = 24`: `ENCARGO-tanda-3.md` exige un material `led_N` independiente por cada uno de los 16 LED).
- Tamaño: **375 kB** (máx. 900 kB).
- Caja envolvente: `[-22.25, -22.25, -0.83]` a `[22.25, 22.25, 3.20]` mm.

## Vueltas realizadas
1. **Vuelta 1**: anillo en sándwich FR-4 con `addLed5050` de `kit-electronica.mjs` y 8 condensadores SMD traseros. Defectos: `1145 kB` (>900 kB), un condensador pisaba el pad `GND` y otro la leyenda trasera, y `pin_5V`/`pin_DOUT` diferían `0.06 mm` respecto a `ficha.json`.
2. **Vuelta 2**: sustituido `addLed5050` por helper ligero `addLed5050Ligero` (`361 kB`, `6 334 tris`), recolocados los condensadores traseros en ángulos libres y sincronizadas las coordenadas de `pin_5V`/`pin_DOUT` y `limites.z`. Resultado: **CUMPLE**.
3. **Vuelta 3**: añadida la muesca/chaflán de orientación pin 1 en cada LED 5050 y saturación mejorada en los 16 tonos `led_0..led_15`. Resultado: **CUMPLE**.

## Medidas oficiales vs. estimadas
- Hoja de datos del fabricante del LED integrado: [WS2812B Datasheet PDF](https://cdn-shop.adafruit.com/datasheets/WS2812B.pdf).
- Dimensiones estándar del anillo de 16 LED (`OD 44.5 mm`, `ID 31.7 mm`): [PiShop 16x5050 RGB LED Ring](https://www.pishop.us/product/neopixel-ring-16-x-5050-rgb-led-with-integrated-drivers/).
- Módulo genérico sin plano mecánico único de fabricante universal (`assumed`): disposición exacta de los 4 pads pasantes entre LEDs del arco `-Y` y cantidad de condensadores traseros de desacoplo.

## Electrónica
- **Protocolo**: bus serie de un hilo **NZR a `800 kHz`** (`24 bits/LED`, orden **`GRB`**: `8` bits verde, `8` rojo, `8` azul).
  - Bit `0`: `T0H ≈ 0.40 µs`, `T0L ≈ 0.85 µs`.
  - Bit `1`: `T1H ≈ 0.80 µs`, `T1L ≈ 0.45 µs`.
  - Latch / Reset: nivel bajo `> 50 µs` (en revisiones nuevas tipo V5 `> 280 µs`).
- **Alimentación (`5V` / `GND`)**: `5.0 V` DC nominal (típico `3.5–5.3 V`).
- **Consumo**: hasta `~60 mA` por LED en blanco al `100 %` (`~960 mA` totales para los 16 LED; reposo `~1 mA/LED`).
- **Orden de pines** (4 pads pasantes en el arco `-Y`):
  - `5V` (`[-10.58, -15.84, 1.65]`): alimentación `+5 V` DC.
  - `GND` (`[-3.72, -18.68, 1.65]`): masa (`0 V`).
  - `DIN` (`[+3.72, -18.68, 1.65]`, serigrafiado `DI`): entrada de datos desde microcontrolador (se recomienda resistencia serie `330–470 Ω`).
  - `DOUT` (`[+10.58, -15.84, 1.65]`, serigrafiado `DO`): salida de datos en cascada al siguiente anillo/tira.
- **Materiales de iluminación**: `led_0` a `led_15` en sentido horario empezando en `+Y`.
- **Peso aproximado**: `~4–5 g` (`assumed`).

## Lo más flojo que queda
- Las lentes circulares son lisas (sin los tres pequeños dados RGB internos visibles en primer plano extremo, omitidos para mantener el archivo en `375 kB`).
