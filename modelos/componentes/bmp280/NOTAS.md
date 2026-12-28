# bmp280 — Módulo sensor de presión y temperatura BMP280

## Verificación
- Resultado de `node modelos/ver-componente.mjs modelos/componentes/bmp280/modelo.glb`: **CUMPLE**
- Triángulos: **4 694** (tope `30 000`)
- Mallas: **10** (tope `12`)
- Tamaño: **219 kB** (tope `900 kB`)
- Caja envolvente (mm): `[-7.6, -5.75, -8.5]` a `[7.6, 5.75, 2.65]`

## Vueltas y correcciones
1. **Vuelta 1**: PCB morada FR-4 `15,2 × 11,5 × 1,6 mm`, agujero `Ø3,0 mm`, 6 pines macho hacia `-Z`, encapsulado metálico LGA-8 con orificio barométrico, 2 resistencias `0603` y 2 condensadores MLCC `0603`. Defectos: una vía (`3,6, 4,6`) pisaba la letra `8` de `BMP280`; el aro metalizado del taladro era algo ancho (`padR = 2,25`).
2. **Vuelta 2**: se desplazó la vía a `(6,5, 4,6)`, se ajustó `padR` a `2,05 mm` y se añadió el punto blanco de pin 1 junto al LGA-8.
3. **Vuelta 3**: se añadió un aro metálico fino alrededor del puerto barométrico en la tapa del sensor y se centró visualmente el rótulo `BMP280`. **CUMPLE** limpio en ambas láminas.

## Medidas oficiales vs estimadas
- Oficiales/referenciadas: PCB `15,2 × 11,5 × 1,6 mm`, paso de pines `2,54 mm`, encapsulado LGA-8 `2,5 × 2,0 × 0,95 mm` (Bosch Sensortec BMP280 / GY-BMP280).
- Estimadas (`assumed`): posición exacta del agujero de `Ø3,0 mm`, ubicación de resistencias/condensadores `0603` y largo de los pines (`8,5 mm`).

## Serigrafía y detalle
- Cara superior: `VCC`, `GND`, `SCL`, `SDA`, `CSB`, `SDO`, `BMP280`, punto indicador de pin 1.
- Cara inferior: `BMP280`, `3.3V I2C 0X76`, soldaduras y pistas.
- Sin marcas ni logotipos comerciales.

## Electrónica
> **Fuentes**: hoja técnica oficial [BMP280 (Bosch Sensortec)](https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bmp280-ds001.pdf) y ficha del módulo [Components101 GY-BMP280](https://components101.com/sensors/gy-bmp280-module).

- **Tensión de alimentación (`VCC`)**: `1,71 – 3,6 V CC` (típico **`3,3 V`**; **no tolera 5 V** en el GY-BMP280-3.3 sin regulador).
- **Corriente**: `~2,7 µA @ 1 Hz` en modo normal (pico `~1,1 mA` durante la conversión).
- **Orden de pines** (de `-X` a `+X` en el borde `-Y`):
  1. `VCC`: alimentación `3,3 V`.
  2. `GND`: masa común.
  3. `SCL`: reloj I2C (`SCK` en SPI).
  4. `SDA`: datos I2C (`SDI`/`MOSI` en SPI).
  5. `CSB`: selección de interfaz (`HIGH` = I2C, `LOW` = SPI).
  6. `SDO`: salida SPI (`MISO`) o selección de dirección I2C (`LOW`/`GND` = **`0x76`**, `HIGH`/`VCC` = **`0x77`**).
- **Protocolos y dirección I2C**: I2C hasta `3,4 MHz` (dirección **`0x76`** por defecto o **`0x77`**) y SPI de 3 o 4 hilos hasta `10 MHz`.
- **Rangos y precisión**:
  - Presión barométrica: **`300 – 1100 hPa`** (precisión absoluta `±1 hPa`, resolución altimétrica `~±1 m`).
  - Temperatura: **`-40 a +85 °C`** (precisión `±1,0 °C`).
- **Fórmula altitud barométrica (ISA)**: `altitud_m = 44330 × (1 - (P / P0)^(1/5,255))`, con `P0 = 1013,25 hPa`.
- **Peso aprox.**: `~1 g` (`assumed`).

## Lo más flojo que queda
- El módulo `GY-BMP280-3.3` no lleva regulador de `5 V` en esta variante (se ha documentado claramente `3.3V`); el puerto barométrico superior es ciego a nivel micro.
