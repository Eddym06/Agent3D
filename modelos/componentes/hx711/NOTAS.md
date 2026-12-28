# hx711 — Módulo amplificador y ADC de 24 bits HX711

## Verificación
- Resultado de `node modelos/ver-componente.mjs modelos/componentes/hx711/modelo.glb`: **CUMPLE**
- Triángulos: **7 646** (tope `30 000`)
- Mallas: **9** (tope `12`)
- Tamaño: **363 kB** (tope `900 kB`)
- Caja envolvente (mm): `[-17.0, -10.5, -8.5]` a `[17.0, 10.5, 3.31]`

## Vueltas y correcciones
1. **Vuelta 1**: PCB verde FR-4 `34 × 21 × 1,6 mm`, 6 pines de célula en `-X`, 4 pines digitales en `+X`, 2 agujeros `Ø2,2 mm`, chip `HX711` SOP-16, transistor `Q1` SOT-23 y SMD. Defecto grave visto en la lámina: `addSOIC` y `addTransistorSOT23` usan `face: "bot"` por defecto y quedaron en la cara inferior; `24-BIT ADC` rozaba una vía.
2. **Vuelta 2**: se pasaron `face: "top"` y las cotas `bodyLen`/`bodyWid`/`bodyH` a `addSOIC`, y `face: "top"` a `addTransistorSOT23`. Defectos restantes: la marca láser `HX711` quedaba oculta bajo la tapa del chip (`z = 1,55`); una vía tocaba `24-BIT ADC` y `Q1` quedaba cerca del pad.
3. **Vuelta 3**: se elevó la marca `HX711` a `Z_TOP + 1,67`, se recolocó la vía a `(1,2, -6,5)` y se separó `Q1`. **CUMPLE** limpio en ambas láminas.

## Medidas oficiales vs estimadas
- Oficiales/referenciadas: PCB `~34 × 21 × 1,6 mm`, paso de pines `2,54 mm`, chip `HX711` en encapsulado SOP-16 (`9,9 × 3,9 mm`).
- Estimadas (`assumed`): posición exacta de los dos taladros de `Ø2,2 mm`, longitud de las tiras de pines hacia `-Z` (`8,5 mm`) y trazado exacto de pistas y pasivos SMD.

## Serigrafía y detalle
- Cara superior: `E+`, `E-`, `A-`, `A+`, `B-`, `B+`, `GND`, `DT`, `SCK`, `VCC`, `HX711` (sobre el SOP-16), `Q1`, `24-BIT ADC`.
- Cara inferior: `HX711` y pads de puente `RATE` (10 / 80 SPS).
- Sin marcas ni logotipos comerciales.

## Electrónica
> **Fuentes**: hoja técnica oficial del chip [HX711 (AVIA Semiconductor)](https://cdn.sparkfun.com/datasheets/Sensors/ForceFlex/hx711_english.pdf) y ficha del módulo verde [TinyTronics HX711](https://www.tinytronics.nl/en/sensors/weight-pressure-force/hx711-load-cell-amplifier-module).

- **Tensión de alimentación (`VCC`)**: `2,6 – 5,5 V CC` (habitual `3,3 V` o `5 V`).
- **Corriente**: `< 1,5 mA` en operación normal; `< 1 µA` en suspensión (`PD_SCK` en `HIGH > 60 µs`).
- **Orden de pines** (de `+Y` a `-Y`):
  - Lado célula (`-X`): `E+` (excitación+), `E-` (excitación-), `A-` (canal A-), `A+` (canal A+), `B-` (canal B-), `B+` (canal B+).
  - Lado microcontrolador (`+X`): `GND`, `DT` (`DOUT`, salida de datos), `SCK` (`PD_SCK`, reloj serie de entrada), `VCC`.
- **Protocolo**: interfaz serie síncrona propietaria de 2 hilos (`DT` + `SCK`, no es I2C ni SPI). Tras caer `DT` a `LOW`, se envían `25` pulsos de reloj para canal A ganancia `128`, `26` para canal B ganancia `32`, o `27` para canal A ganancia `64`.
- **Resolución y muestreo**: ADC Delta-Sigma de **24 bits** en complemento a dos; tasa de salida **10 SPS** (por defecto) u **80 SPS** (cerrando el puente `RATE` en el dorso / pin 15 a `DVDD`).
- **Ganancia y rango diferencial** (con `AVDD = 5 V`): canal A `×128` (`±20 mV`) o `×64` (`±40 mV`); canal B `×32` (`±80 mV`).
- **Fórmula de conversión**: `cuenta = round((V_diff / V_ref) × ganancia × 2^23)` (con offset de tara restado por software).
- **Peso aprox.**: `~3 g` (`assumed`).

## Lo más flojo que queda
- En el dorso (`detalle.jpg` abajo-izquierda), una vía pequeña coincide parcialmente con la letra `A` de `RATE`.
- El módulo se entrega habitualmente con las tiras de pines sin soldar; aquí van soldadas rectas hacia `-Z`.
