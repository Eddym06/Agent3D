# rtc-ds3231

Módulo de reloj en tiempo real (**RTC**) de alta precisión **DS3231** (placa **ZS-042**, `38.0 × 22.0 mm` PCB azul), con memoria EEPROM **AT24C32**, LED indicador de encendido (`led_pwr`), tira acodada de 6 pines (`32K`, `SQW`, `SCL`, `SDA`, `VCC`, `GND`), 4 pads traseros de expansión en `+X` y portapila **CR2032** (`3 V`) en la cara inferior.

## Verificación
- Comando: `node modelos/ver-componente.mjs modelos/componentes/rtc-ds3231/modelo.glb` → **CUMPLE** (tras 3 vueltas).
- Triángulos: **7 500** (máx. 30 000).
- Mallas: **10** (máx. 12).
- Tamaño: **367 kB** (máx. 900 kB).
- Caja envolvente: `[-25.50, -11.20, -5.13]` a `[19.00, 11.20, 4.16]` mm.

## Vueltas realizadas
1. **Vuelta 1**: PCB azul con taladros M3, `DS3231` SOIC-16W, `24C32` SOIC-8, diodo de carga, LED rojo, tira acodada de 6 pines a ras de la PCB y portapila `CR2032` con clip metálico y grabado `CR2032 + 3V`. Resultado: **CUMPLE** desde la primera vuelta.
2. **Vuelta 2**: desplazado `batX` a `+1.6 mm` para alejar el clip de las soldaduras del header, reubicado `ZS-042` sin rozar el condensador SMD y reducido el cuerpo de texto `24C32` para centrarlo en el encapsulado. Eliminada variable sin usar. Resultado: **CUMPLE**.
3. **Vuelta 3**: suavizado el aro del portapila y la pila (`44` segmentos) y añadido indicador de pin 1 junto al `AT24C32`. Resultado: **CUMPLE**.

## Medidas oficiales vs. estimadas
- Hoja de datos del fabricante del chip: [Analog Devices DS3231 PDF](https://www.analog.com/media/en/technical-documentation/data-sheets/ds3231.pdf).
- Dimensiones y pinout del módulo `ZS-042` (`38 × 22 × 14 mm`): Electronixity DS3231 ZS-042 (fuente inexistente, sin verificar).
- Módulo genérico sin plano único de fabricante universal (`assumed`): posición exacta de los dos taladros M3, SMD y clip del portapila.

## Electrónica
- **Alimentación (`VCC` / `GND`)**: `2.3–5.5 V` DC (compatible con lógica `3.3 V` y `5 V`).
- **Protocolo y direcciones I2C**:
  - `DS3231` RTC: dirección fija **`0x68`** (hasta `400 kHz`).
  - `AT24C32` EEPROM (4 KB): dirección por defecto **`0x57`** (configurable `0x50..0x57` con puentes `A0..A2`).
- **Precisión**: oscilador TCXO compensado en temperatura de **`±2 ppm`** entre `0 °C` y `+40 °C` (`~±1 min/año`).
- **Batería de respaldo**: pila de botón `3 V` (**CR2032** o recargable **LIR2032**). *Advertencia*: muchos módulos `ZS-042` traen un circuito de carga lenta (diodo + resistencia de `200 Ω`) pensado para `LIR2032`; si se alimenta a `5 V` con una `CR2032` no recargable conviene retirar el diodo de carga.
- **Orden de pines** (tira acodada de 6 pines en `-X`, paso `2.54 mm`, de `+Y` a `-Y`):
  - `32K` (`[-25.5, +6.35, 2.87]`): salida de onda cuadrada de `32.768 kHz` (colector abierto).
  - `SQW` (`[-25.5, +3.81, 2.87]`): salida programable de onda cuadrada / interrupción (`SQW/INT`).
  - `SCL` (`[-25.5, +1.27, 2.87]`): reloj I2C.
  - `SDA` (`[-25.5, -1.27, 2.87]`): datos I2C.
  - `VCC` (`[-25.5, -3.81, 2.87]`): alimentación `2.3–5.5 V` DC.
  - `GND` (`[-25.5, -6.35, 2.87]`): masa (`0 V`).
- **Iluminación**: material `led_pwr` (LED rojo SMD indicador de alimentación).
- **Peso aproximado**: `~8–10 g` con pila CR2032 (`assumed`).

## Lo más flojo que queda
- Los 4 pads de expansión en `+X` no llevan serigrafía propia (`SCL/SDA/VCC/GND`) para no congestionar el borde junto a los taladros M3.
- Los pasivos SMD pequeños no llevan valores impresos.
