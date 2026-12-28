# dht11

Módulo sensor digital de humedad y temperatura DHT11 sobre PCB azul de `16 × 28 × 1,6 mm` con carcasa azul celeste de rejilla frontal real calada (`4 × 5` ventanas), taladro superior metalizado Ø3 mm, resistencia pull-up, condensador de desacoplo, LED de alimentación (`led_pwr`) y cabecera acodada de 3 pines (`VCC`, `DATA`, `GND`).

## Verificación del modelo
- `node modelos/ver-componente.mjs modelos/componentes/dht11/modelo.glb`: **CUMPLE** (tras 3 vueltas).
- Presupuesto: `5 658` triángulos, `12` mallas, `297 kB` (límite: `30 000` tris, `12` mallas, `900 kB`).
- Sin marcas comerciales; únicamente referencia del sensor (`DHT11`) y serigrafía funcional (`TEMP/HUM`, `VCC`, `DAT`, `GND`, `+`, `-`, `PWR`).

## Vueltas y correcciones
1. **Vuelta 1**: `13` mallas (1 sobre el tope de 12); las 4 patas del sensor quedaban pegadas a la fila de SMD; los rótulos `+`, `S`, `-` se pisaban con los pads de la cabecera.
2. **Vuelta 2**: se eliminó el material `innerPcb` reutilizando `pcbTrace` (bajó a `12` mallas); se desplazó la carcasa a `y = +0,9` y se separaron los SMD; se afinó el bisel de la tapa azul (`0,08 mm`); se actualizó `ojo` en `ficha.json`.
3. **Vuelta 3**: se reubicó el rótulo `PWR` a `y = 12,6` por encima del LED rojo para que la carcasa azul no lo oculte.

## Medidas oficiales vs estimadas
- **Con fuente**: carcasa DHT11 `~12 × 15,5 × 5,5 mm` y paso de pines `2,54 mm` (Mouser datasheet DHT11).
- **Estimadas (`assumed`)**: PCB `16 × 28 × 1,6 mm`, taladro superior Ø3 mm en `y = +10,6 mm`, número y proporción de ventanas de la rejilla (`4 × 5`).

## Electrónica
> **Nota:** existen múltiples fabricantes de placas base de 3 pines para el DHT11; la electrónica del elemento sigue la hoja técnica de Aosong/Mouser (`DHT11`) y las placas de 3 pines se cotejan con HandsOn Technology.

- **Alimentación (`VCC`)**: `3,3 V` a `5,5 V DC` (datasheet DHT11: `https://www.mouser.com/datasheet/2/758/DHT11-Technical-Data-Sheet-Translated-Version-1143054.pdf`).
- **Consumo**: `~1 mA` midiendo (`0,3–2,5 mA`), `~60 µA` en espera.
- **Rango y precisión**:
  - Humedad: `20 %` a `90 % RH` (`±5 % RH`, resolución `1 % RH` / 8 bits).
  - Temperatura: `0 °C` a `50 °C` (`±2 °C`, resolución `1 °C` / 8 bits).
- **Protocolo**: bus propietario de un solo hilo (`1-wire` no estándar de 40 bits: `HH_int, HH_dec, T_int, T_dec, checksum`). La placa incluye resistencia pull-up (`4,7 kΩ–10 kΩ`).
- **Frecuencia de muestreo**: máximo 1 lectura cada `1–2 s` (mínimo recomendado `2 s`).
- **Pines (cabecera de 3 pines hacia `-Y`, izquierda a derecha vista frontal)**:
  1. `VCC` (`+`) — Alimentación (`3,3–5,5 V`).
  2. `DATA` (`S` / `DAT`) — Datos digitales bidireccionales.
  3. `GND` (`-`) — Masa (`0 V`).
  - **Advertencia (`assumed`)**: en placas KY-015 y clones el orden puede variar (`S`/`+`/`-` o `+`/`OUT`/`-`); verificar siempre la serigrafía.

## Lo más flojo que queda
- La cara frontal no tiene suficiente espacio bajo la carcasa para los 3 rótulos completos (`VCC DAT GND` se muestran en el dorso; en el frente solo `+` y `-`).
