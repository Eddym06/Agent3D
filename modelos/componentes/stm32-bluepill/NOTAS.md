# STM32 Blue Pill (F103C8) — Notas del modelo 3D

## Verificación
- Orden: `node modelos/ver-componente.mjs modelos/componentes/stm32-bluepill/modelo.glb`
- Resultado: **`CUMPLE`** (`fallos: []`)
- Triángulos: **21 552** (máximo `40 000`)
- Mallas: **16** (máximo `20`)
- Tamaño GLB: **893 kB** (máximo `900 kB`)
- Caja envolvente: `[-27.49, -11.4, -8.5]` a `[30.62, 11.4, 7.53]` mm
- Nodos: `body`, `boton_rst` y los 40 nodos vacíos `pin_NOMBRE` exactos de `ficha.json`.
- Materiales de luz: `led_on` (rojo, PWR) y `led_l` (verde, PC13).

## Medidas: fuente real vs estimadas
| Elemento | Medida usada (mm) | Estado / Fuente |
|---|---|---|
| PCB (`L × W × T`) | `53,0 × 22,8 × 1,6` | Contrato de `ficha.json` (coincide con ~53 × 23 mm típico en electronixity.com / stm32-base.org) |
| Tiras 2×20 pines | Paso `2,54`, separación `15,24` (600 mil), longitud `-8,5` | Contrato de `ficha.json` y plano típico Blue Pill |
| Voladizo micro-USB | `0,95` hacia `-X` (boca en `x = -27,45`) | Típico `0,8–1,0 mm` (electronixity.com) |
| Carcasa micro-USB | `7,6 × 5,05 × 2,56`, chapa `0,24`, paso `0,65` (5 patas) | Chapa `0,20–0,25 mm`, paso `0,65 mm` (documentación mecánica Micro-USB Type-B SMD); ancho/alto exteriores estimados |
| Lengüeta micro-USB | `3,55 × 3,35 × 0,56` | Ancho `~3,50–3,65 mm` típico; largo y grosor ajustados a cavidad (estimado) |
| LQFP48 (`STM32F103C8T6`) | Cuerpo `7,0 × 7,0 × 1,40`, standoff `0,10`, span `9,0`, paso `0,50`, pata `0,22 × 0,145` | Hoja de datos STMicroelectronics STM32F103xx (LQFP48) |
| Regulador 3,3 V inferior | SOT-23-5 (`U1`) + condensadores MLCC `0805`/`0603` | Disposición típica en cara inferior según `stm32-base.org` (RT9193-33 / ME6211 / TX6211B) |
| Cristal 8 MHz (HC-49S) | `10,2 × 3,9 × 3,55`, paso patas `4,88` | Estimado según encapsulado HC-49S estándar |
| Cristal 32,768 kHz | Cilindro `Ø2,04 × 6,0` | Estimado según encapsulado tubular 2×6 mm estándar |
| SWD 4 pines acodado | Paso `2,54`, pines dorados `0,64 × 0,64` | Estándar 2,54 mm; longitud horizontal estimada |
| Puentes BOOT0 / BOOT1 | Tira `2×3` paso `2,54`, capuchones amarillos huecos | Estándar 2,54 mm; alturas estimadas |
| Pulsador RESET | `3,6 × 3,0 × 1,5`, nodo móvil `boton_rst` | Estimado |

## Serigrafía incluida (sin marcas ni logotipos)
- **Cara superior**: los 40 pines (`B12–B15`, `A8–A12`, `A15`, `B3–B9`, `5V`, `G`, `3.3`, `R`, `B11`, `B10`, `B1`, `B0`, `A7–A0`, `C15–C13`, `VB`), `BOOT`, `RESET`, `PWR`, `PC13`, `8.000` (cristal) y referencia del chip `STM32F103` / `C8T6`.
- **Cara inferior**: los 40 pines (espejados correctamente para leerse al voltear), `3V3`, `DIO`, `CLK`, `GND` (SWD), `U1 3V3`, `STM32F103C8`, `REV 2` y marco central.

## Qué quedó más flojo
- El peso (`893 kB`) está cerca del límite de `900 kB`; quitar parte de las etiquetas repetidas en la cara inferior o simplificar ligeramente los trazos de serigrafía daría más margen sin afectar la vista principal.
- Los biseles internos de la carcasa del micro-USB tienen pocas segmentaciones (`curveSegments: 2`) para mantener el peso bajo `900 kB`; en un macro extremo se notan ligeras facetas en las curvas de las esquinas.
- La línea de junta central del techo del micro-USB es un plano oscuro enrasado en lugar de un encaje geométrico en cola de milano.
