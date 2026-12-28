# Módulo NFC 13,56 MHz PN532 V3 (`nfc-pn532`)

## Verificación
- Comando: `node modelos/ver-componente.mjs modelos/componentes/nfc-pn532/modelo.glb` → **CUMPLE**
- Triángulos: **7 016** (límite 30 000)
- Mallas: **11** (límite 12)
- Tamaño: **386 kB** (límite 900 kB)
- Caja (`mm`): `x [-21.35, 21.35]`, `y [-30.61, 20.2]`, `z [-0.72, 4.14]`
- Verificación de citas: `modelos/componentes/datos-oficiales/nfc-pn532.json` → `14/14 cita entera` (`verificar.py`)
- Vueltas realizadas: **2** (visuales completas + ajuste de rugosidad y espaciado de texto)

### Evolución por vuelta
1. **Vuelta 1** (7 016 tris, 11 mallas, 386 kB): `CUMPLE`. Defectos visuales: `13.56MHZ` rozaba los dos condensadores SMD superiores, `ON`/`OFF` quedaban muy cerca del cuerpo del interruptor DIP y `GND/VCC/SDA/SCL` estaban algo bajos.
2. **Vuelta 2** (7 016 tris, 11 mallas, 386 kB): `CUMPLE`. Se subieron `PN532 NFC` y `13.56MHZ`, se bajaron los condensadores SMD a `y = 7.2`, se separaron `ON`/`OFF` del DIP switch, se calibró `roughness = 0.50` en la máscara roja y se ajustaron `GND/VCC/SDA/SCL`.

## Medidas oficiales vs estimadas
- **Oficiales / contrastadas (Manual Elechouse PN532 V3)**:
  - Dimensiones de la placa: `42,7 × 40,4 × 4 mm` (`PCB` de `1,6 mm` de espesor).
  - Distancia de lectura: `5 – 7 cm`.
  - Interruptor SMD de 2 canales: `HSU` (`OFF/OFF`, por defecto), `I2C` (`ON/OFF`), `SPI` (`OFF/ON`).
- **Estimadas (`assumed`)**:
  - Ubicación exacta de los 4 taladros `Ø3 mm`, trazado de las 4 espiras de antena PCB, red de sintonía LC y SMD pasivos.
  - Posición exacta del encapsulado QFN-40 (`6 × 6 mm`), cristal `27,12 MHz` y LED `PWR`.

## Serigrafía y marcas
- **Cara superior (`+Z`)**: `PN532 NFC`, `13.56MHZ`, `532` (QFN-40), `27.12` (cristal), `PWR`, `1 2`, `ON`, `OFF`, `CH1 CH2`, `GND`, `VCC`, `SDA`, `SCL`, `SCK`, `MISO`, `MOSI`, `SS`, `VCC`, `GND`, `IRQ`, `RSTO`.
- **Cara inferior (`-Z`)**: `GND VCC TXD RXD`, `HSU: 0 0`, `I2C: 1 0`, `SPI: 0 1`, `PN532 NFC V3`.
- Marcas: `tornillo_1..4` en los 4 taladros Ø3 mm, `antena` en `[0, 4.5, 1.64]`.
- Material de luz (`luces`): `led_pwr` (rojo).
- Sin marcas comerciales ni logotipos.

## Electrónica
- **Alimentación**: **`3,3 – 5 V DC`** (con regulador y desplazador de nivel integrados en la placa V3).
- **Lógica de interfaz (manual V3)**:
  - `I2C` / `UART (HSU)`: nivel TTL tolerante `3,3 – 24 V` según manual V3.
  - `SPI`: `3,3 V TTL` con resistencias en serie de `100 Ω` (conectable directamente a MCU de `5 V`).
- **Consumos típicos del chip NXP PN532** (contrastados por web; PDF NXP no accesible): *Hard-Power-Down* `~1 µA`, *Soft-Power-Down* `~22 µA`, operación digital `~25 mA`, picos con campo RF activo hasta `~150 mA`.
- **Dirección I2C** (contrastada por web; PDF NXP no accesible): `0x24` en 7 bits (`0x48` escritura / `0x49` lectura en 8 bits).
- **Pines**:
  - Cabecera frontal acodada de 4 pines (`I2C / HSU`, paso `2,54 mm`, mirando desde `+Z` hacia `-Y`):
    1. `GND` (`-3.81, -30.5, 2.87`): masa.
    2. `VCC` (`-1.27, -30.5, 2.87`): alimentación `3,3–5 V`.
    3. `SDA` (`1.27, -30.5, 2.87`): I2C SDA / HSU TXD.
    4. `SCL` (`3.81, -30.5, 2.87`): I2C SCL / HSU RXD.
  - Fila lateral de 8 pads metalizados (`SPI / Control`, `x = 18.5`, paso `2,54 mm`): `SCK`, `MISO`, `MOSI`, `SS`, `VCC2`, `GND2`, `IRQ`, `RSTO`.
- **Fuente verificada**: `https://www.elechouse.com/elechouse/images/product/PN532_module_V3/PN532_%20Manual_V3.pdf`

## Lógica
- **Selección de modo (DIP switch 2 canales `I0/I1`)**:
  - `CH1=OFF, CH2=OFF` → **HSU** (UART alta velocidad, `115200 bps` habitual, por defecto).
  - `CH1=ON, CH2=OFF` → **I2C** (dirección 7 bits `0x24`).
  - `CH1=OFF, CH2=ON` → **SPI** (LSB primero, reloj `≤ 5 MHz`, `SS` activo bajo).
  - `CH1=ON, CH2=ON` → reservado/inválido.
- **Trama y comandos principales NXP PN532**:
  - Preámbulo `0x00`, código inicio `0x00 0xFF`, `LEN`, `LCS` (`~LEN+1`), `TFI` (`0xD4` host→PN532, `0xD5` PN532→host), comando, datos, `DCS` (suma módulo 256 igual a `0`), postámbulo `0x00`.
  - `ACK`: `0x00 0x00 0xFF 0x00 0xFF 0x00`.
  - Comandos clave: `GetFirmwareVersion (0x02)`, `SAMConfiguration (0x14)` (modo normal `0x01`), `InListPassiveTarget (0x4A)` (detección ISO14443-A `0x00` / MIFARE).
- **Librerías habituales**: `Adafruit PN532` (I2C/SPI) y `PN532` de Elechouse / Seeed (I2C/SPI/HSU).
- **Casos a probar (incluyendo mal conectado)**:
  1. `GetFirmwareVersion (0x02)` responde con versión esperada (`0x32` IC, versión firmware) tras `ACK`.
  2. `SAMConfiguration (0x14)` seguido de `InListPassiveTarget (0x4A)` detecta tarjeta MIFARE Classic 1K / NTAG presente cerca de la antena (`5–7 cm`) y devuelve su UID.
  3. **Interruptor DIP en modo distinto al bus usado** (ej. DIP en `HSU` mientras el host habla `I2C`): no responde / NACK.
  4. **Sin alimentación o `VCC < 3,3 V`**: sin `ACK` ni respuesta.
  5. **SDA/SCL o TXD/RXD cruzados**: timeout / error de trama.
  6. **Etiqueta fuera de alcance (`> 7 cm`)**: devuelve `0` tarjetas detectadas sin bloquear indefinidamente.

## Lo más flojo que queda
- Las hojas PDF oficiales de NXP (`PN532_C1.pdf` y `141520.pdf`) devolvieron HTTP 404 en `nxp.com`, por lo que los valores de consumo, dirección I2C (`0x24`/`0x48`) y códigos de comando (`0x02`/`0x14`/`0x4A`) no pudieron verificarse con `verificar.py` contra el PDF de NXP.
- No incluye el conector de paso `1,27 mm` con los pines auxiliares de reserva del chip que traen algunas placas V3.
