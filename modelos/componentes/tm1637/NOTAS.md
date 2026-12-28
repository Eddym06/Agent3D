# tm1637

Módulo de pantalla de **4 dígitos de 7 segmentos** (`0.36"`) con dos puntos centrales de reloj (`:`), basado en el controlador **TM1637** (`SOP-20` en el dorso), PCB azul `42.0 × 24.0 mm` con 4 taladros M2 y tira acodada de 4 pines (`GND`, `VCC`, `DIO`, `CLK`).

## Verificación
- Comando: `node modelos/ver-componente.mjs modelos/componentes/tm1637/modelo.glb` → **CUMPLE** (tras 3 vueltas).
- Triángulos: **6 822** (máx. 30 000).
- Mallas: **9** (máx. 12).
- Tamaño: **317 kB** (máx. 900 kB).
- Caja envolvente: `[-26.50, -12.00, -2.46]` a `[21.00, 12.00, 8.91]` mm.

## Vueltas realizadas
1. **Vuelta 1**: PCB azul con taladros M2, display `88:88` rojo (`pantalla`), `TM1637` SOP-20 y SMD traseros. Defectos: `addTiraPinesAcodada` salía hacia `-Y` pisando el taladro inferior izquierdo y el rótulo trasero `TM1637` quedaba bajo la cara del chip.
2. **Vuelta 2**: tira acodada propia de 4 pines saliendo por `-X`, `TM1637` elevado a `z = -2.42 mm` (perfectamente legible) y `GND`/`VCC`/`DIO`/`CLK` ajustados. Resultado: **CUMPLE**.
3. **Vuelta 3**: tira acodada bajada a `pinZ = 2.87 mm` para apoyar a ras sobre la PCB (`z = 1.60 mm`) y rótulos ligeramente ajustados hacia la derecha. Resultado: **CUMPLE**.

## Medidas oficiales vs. estimadas
- Controlador Titan Micro TM1637 (guía/datos): [mBlock TM1637 Hardware Guide](https://www.mblock.cc/doc/en/hardware-guide/tm1637.html).
- Dimensiones del módulo (`42 × 24 × 12 mm`): [Siqma TM1637 4-Digit Display](https://siqma.com/tm1637-4-digit-7-segment-led-display-module/).
- Módulo genérico sin plano mecánico único de fabricante universal (`assumed`): ubicación exacta de los 4 taladros M2 y trazado de pistas.

## Electrónica
- **Chip principal**: `TM1637` (Titan Micro Electronics, `SOP-20`).
- **Alimentación (`VCC` / `GND`)**: nominal `5.0 V` DC (muchos módulos funcionan también a `3.3 V`, aunque el datasheet especifica `5 V ± 10 %`).
- **Protocolo**: interfaz serie de **2 hilos (`CLK`, `DIO`)** *similar* a I2C, **NO es I2C estándar** (no tiene dirección esclava; máx. `500 kHz`). Permite ajuste de brillo en **8 niveles** (`PWM` interno).
- **Consumo típico**: `~30–80 mA` según brillo y número de segmentos encendidos (`assumed`).
- **Orden de pines** (tira acodada de 4 pines en `-X`, paso `2.54 mm`, de `+Y` a `-Y`):
  - `GND` (`[-26.5, +3.81, 2.87]`): masa (`0 V`).
  - `VCC` (`[-26.5, +1.27, 2.87]`): alimentación (`3.3–5 V` DC).
  - `DIO` (`[-26.5, -1.27, 2.87]`): datos serie bidireccional.
  - `CLK` (`[-26.5, -3.81, 2.87]`): reloj serie.
  - *Nota*: algunas variantes comerciales invierten el orden a `CLK, DIO, VCC, GND`; el modelo refleja el orden `GND, VCC, DIO, CLK` (`assumed` para el genérico azul estándar).
- **Iluminación**: material `pantalla` (segmentos `88:88` + `:`).
- **Peso aproximado**: `~6–8 g` (`assumed`).

## Lo más flojo que queda
- Todos los segmentos comparten un único material `pantalla` (en lugar de un material por segmento) para mantener el modelo en `9` mallas.
- Los dígitos `88:88` están rectos en lugar de la ligera inclinación típica (`~8°`).
