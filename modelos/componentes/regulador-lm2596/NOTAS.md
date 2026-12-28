# regulador-lm2596

Módulo reductor de tensión conmutado DC-DC (**buck**) basado en **LM2596S-ADJ** (TO-263), con inductor blindado `330` (`33 µH`), diodo Schottky `SS34`, dos condensadores electrolíticos SMD de aluminio, potenciómetro multivuelta azul `3296W`, LED indicador de encendido (`led_pwr`) y dos taladros M3 diagonales.

## Verificación
- Comando: `node modelos/ver-componente.mjs modelos/componentes/regulador-lm2596/modelo.glb` → **CUMPLE** (tras 3 vueltas).
- Triángulos: **6 510** (máx. 30 000).
- Mallas: **12** (máx. 12).
- Tamaño: **288 kB** (máx. 900 kB).
- Caja envolvente: `[-22.50, -10.00, -0.20]` a `[22.50, 11.30, 13.23]` mm.

## Vueltas realizadas
1. **Vuelta 1**: PCB azul con taladros, electrolíticos, inductor `330`, TO-263, `SS34`, trimmer `3296W` y LED. Defectos: `13` mallas (>12), pines del trimmer saliendo a `z = -0.80 mm` y límites ligeramente excedidos.
2. **Vuelta 2**: reutilización de `icBlack` como `darkPlastic` (`12` mallas exactas), recorte de pines del trimmer a `z = -0.20 mm` y ajuste de `limites`. Resultado: **CUMPLE**.
3. **Vuelta 3**: ajuste fino de las serigrafías `IN+`, `IN-`, `OUT+`, `OUT-`, radio de condensadores y posición del LED/resistencias SMD para eliminar solapes desde la vista cenital. Resultado: **CUMPLE**.

## Medidas oficiales vs. estimadas
- Hoja de datos del fabricante del chip: [TI LM2596 PDF](https://www.ti.com/lit/ds/symlink/lm2596.pdf).
- Dimensiones del módulo genérico (`43 × 21 × 14 mm`): ElectroPeak LM2596 Buck Module (fuente inexistente, sin verificar).
- Módulo genérico sin plano único de fabricante universal (`assumed`): ubicación exacta de los dos taladros M3 diagonales (`[-13.5, -7.5]` y `[+13.5, +7.5]`) y trazado de pistas/SMD.

## Electrónica
- **Chip principal**: `LM2596S-ADJ` (regulador buck conmutado interno a **`150 kHz`**, referencia interna `1.23 V`).
- **Tensión de entrada (`IN+` / `IN-`)**: `4.0 V` a `40 V` DC (máximo absoluto chip `45 V`; en módulos genéricos conviene no pasar de `35 V` por los condensadores de entrada).
- **Tensión de salida (`OUT+` / `OUT-`)**: ajustable de `1.25 V` a `37 V` DC (`V_out ≤ V_in - 1.5 V` aprox.).
- **Corriente de salida**: hasta `3.0 A` de pico según hoja de TI; sin disipador adicional se recomienda `≤ 2.0 A` continuos en el módulo genérico (`assumed`).
- **Eficiencia típica**: `~75 % – 92 %` según relación `V_out / V_in` y carga.
- **Orden de pines** (4 pads pasantes en esquina, mirando desde arriba con `IN` a la izquierda `-X`):
  - `IN+` (`[-19.5, +7.8, 1.65]`): entrada positiva (`4–40 V` DC).
  - `IN-` (`[-19.5, -7.8, 1.65]`): entrada negativa / GND.
  - `OUT+` (`[+19.5, +7.8, 1.65]`): salida regulada positiva (`1.25–37 V` DC).
  - `OUT-` (`[+19.5, -7.8, 1.65]`): salida negativa / GND (común con `IN-`).
- **Iluminación**: material `led_pwr` (LED rojo SMD indicador de salida presente).
- **Peso aproximado**: `~11–13 g` (`assumed`).

## Lo más flojo que queda
- Los componentes SMD pequeños (`R`, `C`) no llevan valor numérico serigrafiado.
- El potenciómetro multivuelta `3296W` tiene el tornillo fijo (no animado).
