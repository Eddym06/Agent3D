# Módulo de radio nRF24L01+ PA+LNA (`antena-nrf24l01`)

## Verificación
- Comando: `node modelos/ver-componente.mjs modelos/componentes/antena-nrf24l01/modelo.glb` → **CUMPLE**
- Triángulos: **6 782** (límite 30 000)
- Mallas: **12** (límite 12)
- Tamaño: **322 kB** (límite 900 kB)
- Caja (`mm`): `x [-20.5, 40.05]`, `y [-7.75, 7.75]`, `z [-8.5, 100.8]`
- Verificación de citas: `modelos/componentes/datos-oficiales/antena-nrf24l01.json` → `21/21 cita entera` (`verificar.py`)
- Vueltas realizadas: **3**

### Evolución por vuelta
1. **Vuelta 1** (6 874 tris, 14 mallas, 329 kB): fallo por exceso de mallas (14 > 12 por `colPines` separado) y `limites` X=38 < 40,05. Corregido moviendo carcasa y pines a `col` manteniendo los nodos vacíos `pin_NOMBRE` en `pines`, y ajustando `limites.x` a `[-21.0, 40.5]`.
2. **Vuelta 2** (6 874 tris, 12 mallas, 327 kB): `CUMPLE`. Defectos visuales: serigrafía superior `PA+LNA` / `NRF24L01+` / `2.4GHZ` pisando vías de masa, serigrafía inferior incompleta (faltaban nombres de la fila interior), y cuello negro del conector RP-SMA liso.
3. **Vuelta 3** (6 782 tris, 12 mallas, 322 kB): `CUMPLE`. Se abrieron huecos en las vías perimetrales donde va texto, se centró `2401` sobre el QFN-16 (`0.62 mm`), se añadió perfil estriado al collarín de goma del codo RP-SMA y se completó la serigrafía inferior (`GND VCC`, `CE CSN`, `SCK MOSI`, `MISO IRQ`).

## Medidas oficiales vs estimadas
- **Oficiales / contrastadas (chip Nordic nRF24L01+ v1.0)**:
  - Encapsulado chip principal: QFN20 `4 × 4 mm`.
  - Cristal: `16 MHz`.
  - Alimentación: `1,9 – 3,6 V DC` (entradas digitales tolerantes a `5 V`).
- **Estimadas (`assumed`)**:
  - Módulo genérico sin plano mecánico oficial único de fabricante: PCB `41,0 × 15,5 × 1,6 mm`, paso `2,54 mm`.
  - Orden físico de la cabecera `2×4` (estándar de facto en módulos PA+LNA genéricos / E01-ML01DP5).
  - Antena látigo RP-SMA acodada `90°`, altura aproximada `92 mm`, frente a PCB.

## Serigrafía y marcas
- **Cara superior (`+Z`)**: `NRF24L01+`, `PA+LNA`, `2.4GHZ`, `16M` (cristal), `2401` (front-end QFN-16).
- **Cara inferior (`-Z`)**: `GND VCC`, `CE CSN`, `SCK MOSI`, `MISO IRQ`, `VCC 3.3V`, `RF24 PA+LNA`, `NO 5V VCC`.
- Pad cuadrado en pin 1 (`GND`). Marca de nodo `antena_sma` en `[20.5, 0, 0.8]`.
- Sin marcas comerciales ni logotipos.

## Electrónica
- **Alimentación**: **`1,9 – 3,6 V DC`** (típico **`3,3 V`**). NO conectar `VCC` a `5 V`. Entradas digitales (`CE`, `CSN`, `SCK`, `MOSI`) tolerantes a `5 V`.
- **Corriente**:
  - Chip `nRF24L01+` solo (hoja Nordic v1.0): `11,3 mA` TX a `0 dBm`, `13,5 mA` RX a `2 Mbps`, `26 µA` Standby-I, `900 nA` Power Down.
  - Módulo completo **PA+LNA** (con front-end RFX2401C, hojas comerciales de módulos genéricos — sin PDF oficial de Skyworks accesible): hasta `~115 mA` TX a `+20 dBm`, `~45 mA` RX. Conviene añadir condensador de `10–100 µF` entre `VCC` y `GND`.
- **Banda RF**: `2400 – 2525 MHz` (`126` canales con separación de `1 MHz` a `250 kbps`/`1 Mbps`, `2 MHz` a `2 Mbps`).
- **Bus**: SPI hasta `10 Mbps` (modo `0`: CPOL=0, CPHA=0).
- **Pines** (conector `2×4` macho, paso `2,54 mm`, mirando desde `+Z` con antena en `+X`):
  1. `GND` (`-17.50, 3.81, -8.5`, pad cuadrado): masa (`0 V`).
  2. `VCC` (`-14.96, 3.81, -8.5`): alimentación `3,3 V`.
  3. `CE` (`-17.50, 1.27, -8.5`): habilitación TX/RX (activo alto).
  4. `CSN` (`-14.96, 1.27, -8.5`): selección SPI (activo bajo).
  5. `SCK` (`-17.50, -1.27, -8.5`): reloj SPI.
  6. `MOSI` (`-14.96, -1.27, -8.5`): datos maestro → módulo.
  7. `MISO` (`-17.50, -3.81, -8.5`): datos módulo → maestro (tri-estado).
  8. `IRQ` (`-14.96, -3.81, -8.5`): interrupción enmascarable activa baja.
- **Fuente verificada**: `https://cdn.sparkfun.com/assets/3/d/8/5/1/nRF24L01P_Product_Specification_1_0.pdf`

## Lógica
- **Conexiones internas y máquina de estados**:
  - `PWR_UP=0` en `CONFIG (0x00)` → *Power Down*.
  - `PWR_UP=1` y `CE=0` → *Standby-I* (aquí se permite escribir registros).
  - `PWR_UP=1`, `PRIM_RX=1`, `CE=1` → *RX Mode* (escucha canal `2400 + RF_CH` MHz).
  - `PWR_UP=1`, `PRIM_RX=0`, con payload en FIFO TX y pulso `CE=1` (`≥ 10 µs`) → *TX Mode*.
- **Comandos SPI** (en paralelo al byte de comando por `MOSI`, el chip devuelve `STATUS (0x07)` por `MISO`):
  - `R_REGISTER` (`0x00..0x1F`), `W_REGISTER` (`0x20..0x3F`), `R_RX_PAYLOAD` (`0x61`, 1–32 bytes), `W_TX_PAYLOAD` (`0xA0`, 1–32 bytes), `FLUSH_TX` (`0xE1`), `FLUSH_RX` (`0xE2`), `REUSE_TX_PL` (`0xE3`), `NOP` (`0xFF`).
- **Registros clave**:
  - `0x00 CONFIG` (reset `0x08`), `0x01 EN_AA` (`0x3F`), `0x02 EN_RXADDR` (`0x03`), `0x03 SETUP_AW` (`0x03` = 5 bytes), `0x04 SETUP_RETR` (`0x03`), `0x05 RF_CH` (`0x02` = 2402 MHz), `0x06 RF_SETUP` (potencia `RF_PWR[2:1]`: `00` -18 dBm, `01` -12 dBm, `10` -6 dBm, `11` 0 dBm chip / +20 dBm con PA), `0x07 STATUS` (`RX_DR` bit 6, `TX_DS` bit 5, `MAX_RT` bit 4 — se borran escribiendo `1`), `0x0A..0x0F RX_ADDR_P0..P5`, `0x10 TX_ADDR`, `0x11..0x16 RX_PW_P0..P5`, `0x17 FIFO_STATUS` (`0x11`).
- **Librería habitual**: `RF24` (TMRh20 / nRF24) en Arduino/PlatformIO.
- **Casos a probar (incluyendo mal conectado)**:
  1. Lectura/escritura de `RF_CH`, `TX_ADDR`, `RX_ADDR_P0`, `SETUP_AW` y verificación de persistencia en `Standby-I`.
  2. Comprobación de que `NOP (0xFF)` devuelve el registro `STATUS` por `MISO` y que escribir `1` en `RX_DR`/`TX_DS`/`MAX_RT` los limpia.
  3. Envío/recepción de payload de 1..32 bytes entre dos radios en el mismo canal y dirección (incluyendo FIFO llena / `FLUSH_TX` / `FLUSH_RX`).
  4. **Sin alimentación o VCC < 1,9 V**: no responde por SPI (`MISO` flotante / `0x00` o `0xFF`).
  5. **VCC = 5 V**: advertencia/daño en el módulo (fuera de rango máximo `3,6 V`).
  6. **MISO/MOSI cruzados o CSN siempre alto**: `MISO` permanece en alta impedancia o devuelve `0x00`/`0xFF`.
  7. **Canal distinto entre TX y RX**: el paquete no se recibe y `MAX_RT` se activa si `EN_AA` está habilitado.

## Lo más flojo que queda
- No se pudo descargar ni verificar directamente el PDF oficial de Skyworks `RFX2401C` (404 en el sitio del fabricante), por lo que las corrientes de TX/RX del amplificador externo quedan anotadas como estimación contrastada.
- No incluye blindaje metálico opcional que llevan algunas variantes de módulo PA+LNA (se dejó el chip `nRF24L01+` y el `RFX2401C` a la vista para mayor detalle visual).
