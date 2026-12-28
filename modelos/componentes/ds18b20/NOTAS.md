# ds18b20 — Sonda de temperatura estanca DS18B20

## Verificación
- Resultado de `node modelos/ver-componente.mjs modelos/componentes/ds18b20/modelo.glb`: **CUMPLE**
- Triángulos: **4 240** (tope `30 000`)
- Mallas: **7** (tope `12`)
- Tamaño: **110 kB** (tope `900 kB`)
- Caja envolvente (mm): `[-58.0, -3.38, -0.38]` a `[50.0, 3.38, 6.38]`

## Vueltas y correcciones
1. **Vuelta 1**: tubo de acero inoxidable `Ø6 × 50 mm` con punta semiesférica, manguito termorretráctil negro, cubierta PVC `Ø4 mm` y 3 hilos pelados (rojo `VCC`, amarillo `DQ`, negro `GND`) con puntas estañadas. Defecto visto: el primer engaste de crimpado quedaba oculto bajo el termorretráctil; tapa del corte del cable del mismo color que el forro.
2. **Vuelta 2**: se desplazaron los dos engastes a `x = 5,55..6,45` y `9,25..10,15 mm` para que ambos sean visibles; se oscureció el corte del forro PVC para dar profundidad; se ajustó el acero inoxidable a rugosidad `0,26`.
3. **Vuelta 3**: se añadió el labio fino de cierre en la transición del termorretráctil sobre el tubo de acero y se suavizó el chaflán de las puntas estañadas. **CUMPLE** limpio en ambas láminas.

## Medidas oficiales vs estimadas
- Oficiales/referenciadas: tubo de acero inoxidable `Ø6,0 × 50,0 mm`, 3 hilos (rojo, amarillo, negro) (hoja DS18B20 Analog Devices / sonda estándar `6 × 50 mm`).
- Estimadas (`assumed`): perfil exacto de los dos engastes circulares, largo acortado del cable PVC (`24 mm`) para encuadre y longitud de las puntas peladas.

## Serigrafía y detalle
- Sin serigrafía ni marcas comerciales (como la sonda estanca real).
- Nodos `pin_VCC` (rojo), `pin_DQ` (amarillo) y `pin_GND` (negro) en las puntas estañadas.

## Electrónica
> **Fuentes**: hoja técnica oficial [DS18B20 (Analog Devices / Maxim)](https://www.analog.com/media/en/technical-documentation/data-sheets/ds18b20.pdf) y ficha de sonda [Quick-Teck DS18B20 Probe](https://www.quick-teck.co.uk/orderinfo/datasheet/DS18B20_probe.pdf).

- **Tensión de alimentación (`VCC`)**: `3,0 – 5,5 V CC` (admite modo alimentación parásita conectando `VCC` a `GND`, no recomendado en cables largos).
- **Corriente**: `~1,0 mA` típico durante la conversión (`1,5 mA` máx.); `~750 nA` en espera.
- **Orden de hilos** (de `+Y` a `-Y`, saliendo hacia `-X`):
  1. **Rojo** → `VCC` (`3,0–5,5 V`).
  2. **Amarillo** (a veces blanco en otros lotes) → `DQ` (datos **1-Wire**, requiere resistencia **pull-up de `4,7 kΩ`** hacia `VCC`).
  3. **Negro** → `GND` (`0 V`).
- **Protocolo**: **1-Wire** digital con identificador ROM único de **64 bits** grabado en fábrica (varios sensores en paralelo en un solo pin).
- **Rango y precisión**:
  - Chip DS18B20: **`-55 °C` a `+125 °C`** (la cubierta PVC del cable suele recomendar `< 100 °C`).
  - Precisión: **`±0,5 °C`** entre `-10 °C` y `+85 °C`.
- **Resolución configurable**: `9, 10, 11 o 12 bits` (`0,5`, `0,25`, `0,125` o **`0,0625 °C`**; tiempo de conversión `750 ms` máx. a 12 bits).
- **Peso aprox.**: `~15–22 g` según largo del cable (`assumed`).

## Lo más flojo que queda
- El cable se representa recto y acortado (frente a `~1 m` real) para encuadrar con claridad la sonda en el visor.
