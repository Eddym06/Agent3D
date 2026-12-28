# Informe: Tanda 4 — Lote 3

Todas las piezas del lote 3 cumplen `ver-componente.mjs` (**CUMPLE**), tienen **3 vueltas de revisión visual** con `vistas.jpg` y `detalle.jpg` inspeccionadas, y superaron `verificar.py` con **100 % de citas halladas enteras** y **0 direcciones sin abrir**.

| Pieza | Estado | Triángulos | Mallas | Peso (kB) | Vueltas | Citas `verificar.py` |
|---|---|---:|---:|---:|---:|---|
| `pca9685` | **CUMPLE** | 14 464 | 12 | 663 | 3 | 21 / 21 (4 URLs, 0 sin abrir) |
| `receptor-ir` | **CUMPLE** | 4 124 | 12 | 195 | 3 | 14 / 14 (3 URLs, 0 sin abrir) |
| `led-rgb` | **CUMPLE** | 4 290 | 12 | 203 | 3 | 11 / 11 (2 URLs, 0 sin abrir) |

---

## 1. `pca9685` — Módulo driver PWM de 16 canales y 12 bits PCA9685 (I2C)
- **Carpeta**: `modelos/componentes/pca9685/` (`ficha.json`, `modelo.mjs`, `modelo.glb`, `NOTAS.md`, `vistas.jpg`, `detalle.jpg`)
- **Datos oficiales**: `modelos/componentes/datos-oficiales/pca9685.json` (`verificar.py`: 21/21 cita entera).
- **Fuentes**:
  - Hoja NXP PCA9685 (PDF): `https://files.seeedstudio.com/wiki/Grove-16-Channel_PWM_Driver-PCA9685/res/PCA9685.pdf` (la URL de `nxp.com/docs/en/data-sheet/PCA9685.pdf` devolvió 404).
  - Dimensiones y peso: `https://www.adafruit.com/product/815`
  - Pines y resistencias serie `220 Ω`: `https://learn.adafruit.com/16-channel-pwm-servo-driver/pinouts`
  - Diámetro de taladros (`2.5 mm`): `https://learn.adafruit.com/16-channel-pwm-servo-driver/downloads`
- **No encontrado**:
  - Distancia exacta entre centros de los 4 taladros de montaje en la página HTML de Adafruit (se usó `55.88 x 19.05 mm` estimado).
  - Consumo típico en mA sin carga citado en las páginas consultadas de Adafruit.
- **Lo más flojo**:
  - Los 4 bloques de tiras 3×4 para servos son de plástico negro uniforme (`darkPlastic`) por el límite de 12 mallas, sin los colores amarillo/rojo/negro habituales en placas comerciales.
  - Solo los 16 pines `PWM0..PWM15` llevan nodo `pin_PWMx` en los cabezales de servo (los carriles `V+` y `GND` ya están expuestos en `V+`, `GND`, `V+2`, `GND2`, `V+_TERM`, `GND_TERM`).

## 2. `receptor-ir` — Módulo receptor de infrarrojos 38 kHz VS1838B (formato KY-022)
- **Carpeta**: `modelos/componentes/receptor-ir/` (`ficha.json`, `modelo.mjs`, `modelo.glb`, `NOTAS.md`, `vistas.jpg`, `detalle.jpg`)
- **Datos oficiales**: `modelos/componentes/datos-oficiales/receptor-ir.json` (`verificar.py`: 14/14 cita entera).
- **Fuentes**:
  - Especificaciones KY-022 / VS1838B: `https://sensorkit.joy-it.net/en/sensors/ky-022`
  - Protocolo NEC (cabecera `9 ms + 4.5 ms`, pulso `560 µs`, bits `1.125 ms / 2.25 ms`, repetición cada `110 ms`): `https://www.sbprojects.net/knowledge/ir/nec.php`
  - Librería habitual `IRremote`: `https://arduino-irremote.github.io/Arduino-IRremote/index.html`
- **No encontrado**:
  - PDF oficial de un único fabricante original para el VS1838B desnudo (hay múltiples fabricantes genéricos sin URL única estable).
- **Lo más flojo**:
  - Las dimensiones exactas de la PCB (`15.5 x 18.5 mm`) y los 2 taladros (`Ø 2.2 mm`) son típicas estimadas de módulos KY-022 comerciales.
  - En módulos clónicos reales los pines `-` (`GND`) y `S` (`OUT`) a veces vienen intercambiados; quedó documentado en `discrepancias` y `NOTAS.md`.

## 3. `led-rgb` — Módulo LED RGB de 5 mm de cátodo común (KY-016 / HW-479)
- **Carpeta**: `modelos/componentes/led-rgb/` (`ficha.json`, `modelo.mjs`, `modelo.glb`, `NOTAS.md`, `vistas.jpg`, `detalle.jpg`)
- **Datos oficiales**: `modelos/componentes/datos-oficiales/led-rgb.json` (`verificar.py`: 11/11 cita entera).
- **Fuentes**:
  - Tensiones directas, corriente y variante de resistencias (`180 / 100 / 100 Ω`): `https://sensorkit.joy-it.net/en/sensors/ky-016`
  - Dimensiones (`15 x 19 mm`), cátodo común (`-`) y variante `3 × 150 Ω`: `https://arduinomodules.info/ky-016-rgb-full-color-led-module/`
- **Resistencias y común**:
  - **Sí trae 3 resistencias SMD integradas** (una por canal `R`, `G`, `B`). La variante habitual HW-479 usa `3 × 150 Ω` (`151`), aunque Joy-It documenta `180 / 100 / 100 Ω` y algunos lotes montan `3 × 1 kΩ`.
  - **Cátodo común**: el pin `-` (`GND`) es común a los tres diodos; `R`, `G` y `B` son ánodos activos en alto / PWM.
- **No encontrado**:
  - Hoja de datos oficial de un fabricante único para el módulo genérico KY-016.
- **Lo más flojo**:
  - El domo translúcido (`ledDome`, `opacity: 0.44`) muestra bien los tres emisores internos (`led_r`, `led_g`, `led_b`), pero en el visor no mezcla ópticamente el haz difuso en una sola luz blanca al encender los tres canales.
  - Los valores de las resistencias integradas varían según lote comercial (`3 × 150 Ω`, `180/100/100 Ω`, `3 × 1 kΩ`).

## Alcance respetado
- Solo se tocaron las tres carpetas del lote 3 (`pca9685`, `receptor-ir`, `led-rgb`), sus tres JSON en `modelos/componentes/datos-oficiales/` y este informe.
- No se tocaron `backend/`, `frontend/`, `docs/`, el kit común ni carpetas de otras piezas.
- No se instaló nada, no se usaron subagentes, no se ejecutaron comandos de git y los informes temporales de `verificar.py` se guardaron fuera del repositorio.
