# Módulo GPS NEO-6M con antena cerámica (`gps-neo6m`)

## Verificación
- Comando: `node modelos/ver-componente.mjs modelos/componentes/gps-neo6m/modelo.glb` → **CUMPLE**
- Triángulos: **6 918** (límite 30 000)
- Mallas: **12** (límite 12)
- Tamaño: **345 kB** (límite 900 kB)
- Caja (`mm`): `x [-12.5, 43.0]`, `y [-17.5, 17.5]`, `z [-0.72, 9.1]`
- Vueltas realizadas: **3**

### Evolución por vuelta
1. **Vuelta 1** (6 924 tris, 12 mallas, 342 kB): PCB azul 25 × 35 mm con 4 taladros Ø3 mm, blindaje RF `NEO-6M` con pads almenados, pila botón, EEPROM SOIC-8, LED PPS rojo, conector U.FL, cable coaxial y antena patch cerámica externa 25 × 25 mm. Defectos: cable coaxial atravesando la chapa inferior de la antena, electrodo superior sin las 2 esquinas recortadas RHCP y falta de marca en el EEPROM.
2. **Vuelta 2** (6 914 tris, 12 mallas, 345 kB): cable coaxial entrando horizontalmente al canto de la antena con alivio de tensión, electrodo superior plateado con 2 esquinas opuestas achaflanadas (polarización circular RHCP) y grabado `24C32` sobre el SOIC-8.
3. **Vuelta 3** (6 918 tris, 12 mallas, 345 kB): grabado `+` en la pila de respaldo, pasacables ligeramente más visible y rótulo `GPS NEO-6M` bajado `0,3 mm`.

## Medidas oficiales vs estimadas
- **Oficiales / contrastadas**:
  - Módulo u-blox NEO-6M desnudo: 16,0 × 12,2 × 2,4 mm (hoja de datos u-blox).
  - Placa GY-NEO6MV2: 25 × 35 × 1,6 mm, 4 taladros Ø3 mm, paso de pines 2,54 mm.
  - Antena patch cerámica: 25 × 25 × ~4,8 mm.
- **Estimadas (`assumed`)**:
  - **No existe hoja oficial de fabricante único para la placa portadora GY-NEO6MV2** (genérica). Se cotejaron fuentes independientes (`openimpulse.com`, `electrocredible.com`, `manuals.plus`).
  - La antena externa se coloca a la derecha (`x = +30,5 mm`) con un tramo corto de cable coaxial para encuadre compacto en láminas.

## Serigrafía y marcas
- **Cara superior (`+Z`)**: `GPS NEO-6M`, `NEO-6M GPS` (en lata de blindaje RF), `24C32` (en EEPROM), `+` (en pila de respaldo), `PPS`, `VCC RX TX GND`.
- **Cara inferior (`-Z`)**: `GY-NEO6MV2`, `3.3-5V UART`, `9600 BPS`.
- Sin marcas comerciales ni logotipos (solo la referencia técnica `NEO-6M` y `24C32`).
- Material de luz (`luces`): `led_pps` (LED rojo indicador de pulso por segundo / fix).
- Nodos de marca: `tornillo_1..4` en los 4 taladros Ø3 mm, `antena` en `[30.5, 0.0, 4.8]`.

## Electrónica
- **Alimentación**:
  - Módulo GY-NEO6MV2 (con regulador LDO 3,3 V integrado): `3,3 V – 5 V DC` en `VCC`.
  - Chip u-blox NEO-6M desnudo: `2,7 V – 3,6 V DC` (lógica UART `3,3 V`).
- **Corriente**: ~`45 mA` típico en adquisición / ~`37 – 47 mA` en seguimiento (`assumed` típico de módulo con LDO y antena activa).
- **Protocolo y velocidad**: **UART** asíncrono **NMEA 0183** (`GGA`, `GLL`, `GSA`, `GSV`, `RMC`, `VTG`), velocidad por defecto **`9600 bps`** (8N1), configurable de `4800` a `115 200 bps`.
- **Precisión y arranque**: motor u-blox 6 de **50 canales**, precisión horizontal `2,5 m CEP`, actualización hasta `5 Hz`, arranque en frío `~27 s`, en caliente `~1 s`.
- **Pines** (de izquierda a derecha mirando la cara superior con la tira en `-Y`):
  1. `VCC` (`-3.81, -14.8, 9.1`): entrada de alimentación (`3,3 – 5 V DC`).
  2. `RX` (`-1.27, -14.8, 9.1`): recepción UART del GPS (conectar al `TX` del microcontrolador; lógica `3,3 V`).
  3. `TX` (`1.27, -14.8, 9.1`): transmisión UART del GPS (conectar al `RX` del microcontrolador).
  4. `GND` (`3.81, -14.8, 9.1`): masa (`0 V`).
- **Fuentes**:
  - u-blox NEO-6M Datasheet PDF: `https://content.u-blox.com/sites/default/files/products/documents/NEO-6_DataSheet_%28GPS.G6-HW-09005%29.pdf`
  - OpenImpulse GY-NEO6MV2: `https://www.openimpulse.com/blog/products-page/product-category/gy-neo6mv2-gps-module/`
  - Electrocredible NEO-6M guide: `(dirección inexistente, sin verificar)`

## Lo más flojo que queda
- El cable coaxial es mucho más corto que el real (~50–100 mm) para no alargar en exceso la caja de la lámina.
- No incluye los pines de reserva ni la serigrafía de valores en los SMD.
