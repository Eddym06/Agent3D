# Informe — Tanda 4, Lote 2

Se han completado las **4 piezas** del lote 2 cumpliendo la skill `componentes-electronicos`, las reglas de `ENCARGO-tanda-3.md` y `ENCARGO-tanda-4.md`:
- `modelos/componentes/ID/` con `ficha.json`, `modelo.mjs`, `modelo.glb`, `NOTAS.md` (con apartado **Lógica**), `vistas.jpg` y `detalle.jpg`.
- `modelos/componentes/datos-oficiales/ID.json` con citas textuales comprobadas mediante `verificar.py`.
- No se modificó `backend/`, `frontend/`, `docs/`, el kit común ni carpetas de otras piezas. No se descargó nada ni se usó git.

## Verificación global de citas (`verificar.py`)
```
tipos 4 | direcciones 7 | no abren 0
datos 54 | cita entera 54 | a medias 0 | no hallada 0
```

## Resumen por pieza

| ID | `ver-componente.mjs` | Triángulos | Mallas | kB | Citas | Fuentes principales |
|---|---|---:|---:|---:|---:|---|
| `raspberry-pi-pico` | **CUMPLE** | 14 118 | 12 | 775 | 18/18 | [pico.pinout.xyz](https://pico.pinout.xyz/), [raspberrypi.com/documentation/microcontrollers/pico-series.html](https://www.raspberrypi.com/documentation/microcontrollers/pico-series.html) |
| `esp8266-nodemcu` | **CUMPLE** | 13 016 | 12 | 708 | 14/14 | [nodemcu.readthedocs.io/en/release/modules/gpio/](https://nodemcu.readthedocs.io/en/release/modules/gpio/), [randomnerdtutorials.com/esp8266-pinout-reference-gpios/](https://randomnerdtutorials.com/esp8266-pinout-reference-gpios/) |
| `driver-tb6612` | **CUMPLE** | 7 248 | 9 | 385 | 10/10 | [pololu.com/product/713](https://www.pololu.com/product/713), [learn.sparkfun.com/tutorials/tb6612fng-hookup-guide/all](https://learn.sparkfun.com/tutorials/tb6612fng-hookup-guide/all) |
| `driver-drv8825` | **CUMPLE** | 6 088 | 10 | 296 | 12/12 | [pololu.com/product/2133](https://www.pololu.com/product/2133) |

*(Topes por pieza: 30 000 triángulos, 12 mallas, 900 kB.)*

## Detalle por pieza: lo no encontrado y lo más flojo

### 1. `raspberry-pi-pico`
- **No encontrado / no verificable automáticamente**: el PDF `pico-datasheet.pdf` (cotas mecánicas 21 × 51 × 1 mm y agujeros 11,4 × 47,0 mm) no pudo verificarse con `verificar.py` porque `pdftotext` no está instalado en el equipo. `raspberrypi.com/products/raspberry-pi-pico/` devolvió HTTP 403 al script.
- **Discrepancia**: la guía web indica `VSYS` de 2 V a 5 V, mientras que `pico.pinout.xyz` y el datasheet indican 1,8 V a 5,5 V.
- **Más flojo**: los bordes almenados (*castellated pads*) son pequeños bloques planos en lugar de semitubos cóncavos; la cara inferior usa `3V3EN` sin guion bajo por compacidad.

### 2. `esp8266-nodemcu`
- **Versión elegida**: **NodeMCU v2 (Amica)**, **25,4 × 49,0 × 1,6 mm** (separación entre filas 22,86 mm, compatible con protoboard dejando una columna libre por lado).
- **No encontrado**: plano mecánico acotado oficial del fabricante Amica en HTML verificable; las dimensiones 49,0 × 25,4 mm y los agujeros `(±10,2, ±22,0)` quedan documentados como estándar/estimados.
- **Más flojo**: para cumplir el límite de 12 mallas con dos botones móviles (`boton_rst` y `boton_flash`), se fusionaron `cavityDark` en `icBlack` y `aluminumCap` en `solderSilver`. Sin logo ni texto secundario en el blindaje RF (solo `ESP8266`).

### 3. `driver-tb6612`
- **No encontrado / no verificable automáticamente**: hoja PDF oficial de Toshiba TB6612FNG (por falta de `pdftotext`).
- **Discrepancia**: SparkFun indica `VM` de 2,2 V a 13,5 V; Pololu recomienda 4,5 V a 13,5 V (por debajo de 4,5 V con rendimiento reducido). Se documenta 4,5–13,5 V como rango prudente.
- **Más flojo**: la serigrafía de los 16 pines está en la cara inferior (`-Z`) para evitar solapes con las soldaduras; no se duplican rótulos en la cara superior.

### 4. `driver-drv8825`
- **No encontrado / no verificable automáticamente**: hoja PDF oficial de Texas Instruments DRV8825 (por falta de `pdftotext`).
- **Discrepancia**: la primera versión Pololu `md20a` llevaba resistencias de 50 mΩ; las placas moradas modernas usan `R100` (0,100 Ω), por lo que aplica `Current Limit = VREF * 2`.
- **Más flojo**: no incluye condensador electrolítico externo en `VMOT` (suele ir en la placa madre) ni rótulos de pines en la cara superior.
