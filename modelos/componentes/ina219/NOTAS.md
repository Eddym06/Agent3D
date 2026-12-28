# ina219 — Módulo sensor de corriente y tensión I2C INA219

## Verificación
- Resultado de `node modelos/ver-componente.mjs modelos/componentes/ina219/modelo.glb`: **CUMPLE**
- Triángulos: **6 222** (tope `30 000`)
- Mallas: **10** (tope `12`)
- Tamaño: **291 kB** (tope `900 kB`)
- Caja envolvente (mm): `[-12.75, -11.15, -8.5]` a `[12.75, 11.15, 10.49]`

## Vueltas y correcciones
1. **Vuelta 1**: PCB azul FR-4 `25,5 × 22,3 × 1,6 mm`, 6 pines macho hacia `-Z`, borna verde de 2 vías (`3,5 mm` de paso) con bocas huecas y tornillos Phillips, shunt `R100` (`2512`), chip `INA219` SOIC-8, pull-ups I2C, condensadores MLCC y puentes `A0`/`A1`. Defectos: `SDA`/`VIN-`/`VIN+` muy juntos; `R100` se salía hacia los casquillos metálicos del shunt; dos vías quedaban bajo `IN-`/`IN+`.
2. **Vuelta 2**: se redujo el texto de pines a `0,60 mm`, `R100` a `0,85 mm` centrado en el cuerpo negro, se desplazaron las dos vías y se añadió la ranura divisoria superior en la borna verde.
3. **Vuelta 3**: se grabó `INA219` sobre el encapsulado SOIC-8 y se añadieron pads rectangulares de soldadura bajo los dos pines de la borna en el dorso. **CUMPLE** limpio en ambas láminas.

## Medidas oficiales vs estimadas
- Oficiales/referenciadas: PCB `~25,5 × 22,3 × 1,6 mm`, paso de pines `2,54 mm`, shunt `R100` (`0,1 Ω`, 2512 `6,3 × 3,2 mm`), borna de 2 vías paso `3,5 mm` (módulo genérico INA219 / TI INA219).
- Estimadas (`assumed`): posición exacta de los dos taladros de `Ø2,8 mm`, altura exacta de la borna (`8,2 mm`) y trazado de pistas.

## Serigrafía y detalle
- Cara superior: `VCC`, `GND`, `SCL`, `SDA`, `VIN-`, `VIN+`, `IN-`, `IN+`, `A0`, `A1`, `R100` (sobre el shunt) e `INA219` (sobre el SOIC-8).
- Cara inferior: `INA219`, `ADDR 0X40`, soldaduras cóncavas en los 6 pines y en los 2 terminales de la borna.
- Sin marcas ni logotipos comerciales.

## Electrónica
> **Fuentes**: hoja técnica oficial [INA219 (Texas Instruments)](https://www.ti.com/lit/ds/symlink/ina219.pdf) y ficha del módulo DataCaptureControl INA219 (fuente inexistente, sin verificar).

- **Tensión de alimentación lógica (`VCC`)**: `3,0 – 5,5 V CC`.
- **Corriente de operación**: `< 1 mA` típico (máx. `1 mA` a `5 V`).
- **Tensión de bus medible (`VIN+` / `VIN-`)**: `0 – 26 V CC` (lado alto / *high-side*).
- **Corriente medible (con shunt `R100 = 0,1 Ω`, `1 %`)**: **±3,2 A** (caída máx. `±320 mV` sobre el shunt, resolución `~0,8 mA` con ADC de 12 bits).
- **Orden de pines** (de `-X` a `+X` en el borde `-Y`):
  1. `VCC`: alimentación lógica (`3,0–5,5 V`).
  2. `GND`: masa común.
  3. `SCL`: reloj I2C (pull-up típica `10 kΩ` en placa).
  4. `SDA`: datos I2C (pull-up típica `10 kΩ` en placa).
  5. `VIN-`: salida hacia la carga (también en la borna `IN-`).
  6. `VIN+`: entrada desde la fuente de alimentación (también en la borna `IN+`).
- **Protocolo y dirección I2C**: I2C hasta `2,56 MHz` (*high-speed*), dirección por defecto **`0x40`** (`A0` y `A1` abiertos). Configurable de `0x40` a `0x43` con los puentes `A0`/`A1` (`0x40`–`0x4F` a nivel de chip).
- **Fórmulas**:
  - `I = V_shunt / 0,1 Ω`
  - `P = V_bus × I`
  - Resolución del bus: `4 mV/LSB` (12 bits); resolución del shunt: `10 µV/LSB`.
- **Peso aprox.**: `~3–4 g` (`assumed`).

## Lo más flojo que queda
- La borna verde viene en muchos lotes sin soldar o en variante azul; aquí se monta verde de 2 vías de paso `3,5 mm` con los tornillos al ras.
