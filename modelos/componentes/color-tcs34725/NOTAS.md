# Módulo sensor de color RGB TCS34725 (`color-tcs34725`)

## Verificación
- Comando: `node modelos/ver-componente.mjs modelos/componentes/color-tcs34725/modelo.glb` → **CUMPLE**
- Triángulos: **5 908** (límite 30 000)
- Mallas: **10** (límite 12)
- Tamaño: **288 kB** (límite 900 kB)
- Caja (`mm`): `x [-10.2, 10.2]`, `y [-10.2, 10.2]`, `z [-0.72, 9.1]`
- Vueltas realizadas: **3**

### Evolución por vuelta
1. **Vuelta 1** (5 844 tris, 10 mallas, 285 kB): PCB cuadrada 20,4 × 20,4 mm, sensor óptico DFN-6 con filtro IR, LED blanco 3528, regulador SOT-23-5, 2 MOSFET SOT-23, SMD y 7 pines macho rectos. Defectos: puntas piramidales de pines mal orientadas por doble rotación `rotateX`, una vía (`[0, -1.8]`) pisando el `0` de `I2C 0X29` en el dorso y bajo contraste del fósforo del LED blanco.
2. **Vuelta 2** (5 844 tris, 10 mallas, 285 kB): corregidas las puntas piramidales, reubicada la vía a `[-6.2, -0.5]` y cambiado el material `led_white` a fósforo amarillo cálido.
3. **Vuelta 3** (5 908 tris, 10 mallas, 288 kB): añadido rótulo `LED` junto al emisor, punto de pin 1 del DFN-6, `emissiveIntensity` ajustado a `0,28` para no quemar el LED en fondo claro y texto inferior del dorso subido `0,4 mm`.

## Medidas oficiales vs estimadas
- **Oficiales / contrastadas**:
  - Chip TCS34725FN (ams / TAOS): encapsulado FN-6 (2,4 × 2,0 × 0,65 mm), dirección I2C fija `0x29`.
  - PCB breakout compatible: 20,4 × 20,4 × 1,6 mm, 2 taladros M2, tira de 7 pines a paso 2,54 mm.
- **Estimadas (`assumed`)**:
  - Posición exacta de los SMD, tamaño del encapsulado del LED blanco (3528), diámetro de los taladros M2 (2,2 mm) y longitud vertical de la tira macho (punta en `z = 9,1 mm`).

## Serigrafía y marcas
- **Cara superior (`+Z`)**: `TCS34725`, `LED`, `LED INT SDA SCL 3V3 GND VIN`.
- **Cara inferior (`-Z`)**: `RGB COLOR`, `TCS34725`, `I2C 0x29`, `3.3-5V`.
- Sin marcas comerciales ni logotipos.
- Material de luz (`luces`): `led_white` (LED blanco neutro de iluminación).
- Nodos de marca: `tornillo_1` en `[-7.62, 7.62, 1.6]`, `tornillo_2` en `[7.62, 7.62, 1.6]`, `sensor` en `[0, 0.8, 2.25]`.

## Electrónica
- **Alimentación**:
  - Chip TCS34725FN desnudo: `2,7 V – 3,6 V DC` (hoja ams/TAOS).
  - Módulo breakout con regulador LDO 3,3 V y adaptadores de nivel I2C: `3,3 V – 5 V DC` en `VIN`.
- **Corriente**: chip ~`235 µA` activo (`2,5 µA` reposo / `65 µA` espera); LED blanco de iluminación ~`20 mA` típico cuando está encendido (`assumed` por resistencia limitadora).
- **Protocolo y dirección**: **I2C** hasta `400 kHz`, dirección fija de 7 bits **`0x29`** (`ID` registro `0x12` = `0x44`).
- **Canales y resolución**: 4 fotodiodos (**R, G, B, Clear**) con filtro de bloqueo IR integrado y 4 convertidores ADC simultáneos de **16 bits** (`0 – 65 535`).
- **Pines** (de izquierda a derecha mirando la cara superior con los pines en `-Y`):
  1. `LED` (`-7.62, -7.62, 9.1`): control del LED blanco de iluminación (conectar a `GND` para apagarlo en la mayoría de placas con transistor NPN).
  2. `INT` (`-5.08, -7.62, 9.1`): salida de interrupción (drenador abierto, activa a nivel bajo).
  3. `SDA` (`-2.54, -7.62, 9.1`): datos I2C (con pull-up y adaptación de nivel).
  4. `SCL` (`0.0, -7.62, 9.1`): reloj I2C.
  5. `3V3` (`2.54, -7.62, 9.1`): salida regulada de `3,3 V`.
  6. `GND` (`5.08, -7.62, 9.1`): masa (`0 V`).
  7. `VIN` (`7.62, -7.62, 9.1`): entrada de alimentación `3,3 – 5 V DC`.
- **Fuentes**:
  - ams TCS3472x Datasheet PDF: `(dirección inexistente, sin verificar)`
  - Adafruit TCS34725 Pinouts: `(dirección inexistente, sin verificar)`
  - Waveshare TCS34725 Wiki: `https://www.waveshare.com/wiki/TCS34725_Color_Sensor`

## Lo más flojo que queda
- La ventana óptica del DFN-6 es un plano reflectante azul uniforme sin microrejilla visible de filtros RGBC.
- No incluye conector lateral STEMMA QT / Qwiic (presente en revisiones más recientes).
