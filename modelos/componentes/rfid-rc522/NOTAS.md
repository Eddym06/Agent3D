# Lector RFID 13,56 MHz RC522 (`rfid-rc522`)

## Verificación
- Comando: `node modelos/ver-componente.mjs modelos/componentes/rfid-rc522/modelo.glb` → **CUMPLE**
- Triángulos: **8 224** (límite 30 000)
- Mallas: **10** (límite 12)
- Tamaño: **405 kB** (límite 900 kB)
- Caja (`mm`): `x [-20.0, 20.0]`, `y [-38.91, 30.0]`, `z [-0.72, 4.8]`
- Vueltas realizadas: **3**

### Evolución por vuelta
1. **Vuelta 1** (8 060 tris, 10 mallas, 397 kB): PCB azul 40 × 60 mm, antena de bucle de 4 espiras en ambas caras, símbolo de ondas RFID, QFN-32 rotado 45°, cristal 27,12 MHz, 2 bobinas de adaptación, LED rojo PWR y cabecera acodada de 8 pines SPI. Defectos: etiquetas de pines muy pegadas al bloque negro de la cabecera, falta de pistas de unión entre la antena y las dos bobinas `L1`/`L2` y encapsulado QFN-32 sin grabado superior.
2. **Vuelta 2** (8 104 tris, 10 mallas, 400 kB): etiquetas de pines subidas a `y = -22,2`, añadidos tramos de pista RF hacia `L1`/`L2` y grabado láser `522` rotado 45° sobre el QFN-32.
3. **Vuelta 3** (8 224 tris, 10 mallas, 405 kB): rótulo `13.56MHZ` subido a `y = 2,8` y añadidas 2 vías de alimentación de antena en `±6,0, 3,3`.

## Medidas oficiales vs estimadas
- **Oficiales / contrastadas**:
  - Chip NXP MFRC522: encapsulado HVQFN32 (5,0 × 5,0 × 0,85 mm), frecuencia `13,56 MHz`.
  - PCB del módulo lector RC522 estándar: 60 × 40 × 1,6 mm, paso de pines 2,54 mm.
- **Estimadas (`assumed`)**:
  - Posición exacta de los 4 taladros Ø3 mm, red LC de adaptación y SMD pasivos.
  - El pin serigrafiado como `3.3V` en el módulo real se expone como nodo `pin_3V3` (sin punto para evitar saneamiento de nombres en Three.js).

## Serigrafía y marcas
- **Cara superior (`+Z`)**: `RFID-RC522`, `13.56MHZ`, `PWR`, `27.12` (sobre cristal), `522` (sobre QFN-32), `SDA`, `SCK`, `MOSI`, `MISO`, `IRQ`, `GND`, `RST`, `3.3V`.
- **Cara inferior (`-Z`)**: `MFRC522`, `RFID READER`, `SPI 3.3V ONLY`.
- Sin marcas comerciales ni logotipos.
- Material de luz (`luces`): `led_pwr` (rojo).
- Nodos de marca: `tornillo_1..4` en los 4 taladros Ø3 mm, `antena` en `[0, 11.5, 1.64]`.

## Electrónica
- **Alimentación**: **`2,5 V – 3,3 V DC`** (NO tolerante a 5 V en VCC; hoja de datos NXP MFRC522).
- **Corriente**: `13 – 26 mA` en funcionamiento activo con campo RF; `< 80 µA` en modo de reposo/apagado (`power-down`).
- **Frecuencia y protocolo**: **`13,56 MHz`**, compatible **ISO/IEC 14443 A / MIFARE** (Classic 1K/4K, Ultralight, NTAG).
- **Bus de comunicación**: **SPI** hasta `10 Mbit/s` (también soporta I2C y UART en el chip, pero el módulo estándar cablea SPI por defecto).
- **Alcance típico**: `30 – 50 mm` según tamaño de etiqueta y sintonía de antena.
- **Pines** (de izquierda a derecha mirando la cara superior con la cabecera en `-Y`):
  1. `SDA` / `SS` (`-8.89, -38.8, 2.87`): selección de esclavo SPI (activo a nivel bajo).
  2. `SCK` (`-6.35, -38.8, 2.87`): reloj SPI.
  3. `MOSI` (`-3.81, -38.8, 2.87`): datos maestro → lector.
  4. `MISO` (`-1.27, -38.8, 2.87`): datos lector → maestro.
  5. `IRQ` (`1.27, -38.8, 2.87`): interrupción (opcional).
  6. `GND` (`3.81, -38.8, 2.87`): masa (`0 V`).
  7. `RST` (`6.35, -38.8, 2.87`): reinicio / apagado.
  8. `3V3` (`8.89, -38.8, 2.87`): alimentación estricta de `3,3 V`.
- **Fuentes**:
  - NXP MFRC522 Datasheet PDF: `(dirección inexistente, sin verificar)`
  - StudioPieters RC522 reference: `(dirección inexistente, sin verificar)`
  - iFutureTech RC522 specs: `https://www.ifuturetech.org/product/rfid-rc522-13-56mhz-reader-writer-module/`

## Lo más flojo que queda
- No incluye los valores serigrafiados en las resistencias y bobinas SMD de la red de adaptación.
- La antena es una pista plana de 4 espiras sin máscara de soldadura diferenciada en el punto de sintonía.
