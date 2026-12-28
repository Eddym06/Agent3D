# sht31

Módulo sensor digital I2C de temperatura y humedad basado en el chip `SHT31` (DFN-8 con membrana blanca PTFE), sobre PCB verde azulada de `20 × 13 × 1,6 mm` con 2 taladros M2 Ø2,2 mm (`tornillo_1`, `tornillo_2`), resistencias pull-up I2C, condensador de desacoplo y tira recta de 7 pines hacia `-Z` (`VIN`, `GND`, `SCL`, `SDA`, `ADR`, `RST`, `ALR`).

## Verificación del modelo
- `node modelos/ver-componente.mjs modelos/componentes/sht31/modelo.glb`: **CUMPLE** (tras 3 vueltas).
- Presupuesto: `6 116` triángulos, `10` mallas, `260 kB` (límite: `30 000` tris, `12` mallas, `900 kB`).
- Sin marcas ni logotipos comerciales; únicamente referencia del chip (`SHT31`) y serigrafía funcional (`VIN`, `GND`, `SCL`, `SDA`, `ADR`, `RST`, `ALR`, `I2C`, `ADDR 0X44/45`, `2.5-5.5V`).

## Vueltas y correcciones
1. **Vuelta 1**: dos vías en `(±1,8, 4,9)` caían sobre el rótulo `SHT31`; las vías en `(±5,8, -1,8)` rozaban `GND` y `RST`; en el dorso, `2.5-5.5V` quedaba muy cerca de la tira negra.
2. **Vuelta 2**: se movieron las vías a `(±4,2, 4,8)` y `(±8,6, -0,6)`, y se subió la serigrafía del dorso `+0,7/+0,8 mm`.
3. **Vuelta 3**: se añadió el punto indicador de pin 1 junto a `VIN` y un ligero reborde biselado en la apertura del filtro PTFE.

## Medidas oficiales vs estimadas
- **Con fuente**: encapsulado `SHT31` DFN-8 de `2,5 × 2,5 × 0,9 mm` (Sensirion `SHT3x-DIS` datasheet), paso de pines `2,54 mm`.
- **Estimadas (`assumed`)**: PCB `20 × 13 × 1,6 mm`, posición exacta de taladros M2 Ø2,2 mm (`±7,2, 3,8`) y distribución de SMD.

## Electrónica
- **Fuente oficial del chip**: Sensirion `SHT3x-DIS` (`(dirección inexistente, sin verificar)`).
- **Alimentación (`VIN`)**: `2,15 V` a `5,5 V DC` (rango recomendado típico en breakouts `2,5–5,5 V`).
- **Consumo**: `~0,6–1,5 mA` midiendo (corriente media muy baja en espera, `~0,2 µA`).
- **Protocolo y dirección I2C**: I2C hasta `1 MHz`; dirección por defecto **`0x44`** (`ADR` a `GND` con pull-down), seleccionable a **`0x45`** (`ADR` a `VIN`).
- **Precisión típica**:
  - Humedad: `±2 % RH` (`0–100 % RH`, resolución `0,01 % RH`).
  - Temperatura: `±0,2 °C` (`0–90 °C`; rango operativo `-40 °C` a `+125 °C`).
- **Pines (izquierda a derecha vista frontal, tira recta hacia `-Z`)**:
  1. `VIN` — Alimentación (`2,5–5,5 V`).
  2. `GND` — Masa (`0 V`).
  3. `SCL` — Reloj I2C (pull-up `10 kΩ` a `VIN`).
  4. `SDA` — Datos I2C (pull-up `10 kΩ` a `VIN`).
  5. `ADR` — Selección de dirección I2C (`0x44` / `0x45`).
  6. `RST` — Reset por hardware activo en bajo.
  7. `ALR` — Salida de alerta/interrupción programable.
- **Peso**: `~0,8 g` (referencia breakout compacto).

## Lo más flojo que queda
- No incluye conectores laterales STEMMA QT/Qwiic presentes en algunas revisiones modernas.
