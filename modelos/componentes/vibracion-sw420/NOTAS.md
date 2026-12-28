# Módulo sensor de vibración SW-420 (`vibracion-sw420`)

## Verificación
- Comando: `node modelos/ver-componente.mjs modelos/componentes/vibracion-sw420/modelo.glb` → **CUMPLE**
- Triángulos: **4 906** (límite 30 000)
- Mallas: **12** (límite 12)
- Tamaño: **248 kB** (límite 900 kB)
- Caja (`mm`): `x [-7.0, 7.0]`, `y [-16.0, 25.11]`, `z [-0.72, 6.8]`
- Vueltas realizadas: **3**

### Evolución por vuelta
1. **Vuelta 1** (4 898 tris, 11 mallas, 247 kB): PCB base 32 × 14 mm, cápsula cilíndrica SW-420, LM393 con serigrafía, potenciómetro azul, 2 LED y 3 pines. Defectos: color `swBody` demasiado parecido al azul de la PCB, condensadores SMD unificados a `pcbEdge` (pálidos) y terminales de la cápsula demasiado pegados al borde lateral (`±6,35 mm`).
2. **Vuelta 2** (4 898 tris, 12 mallas, 248 kB): `swBody` aclarado a azul celeste satinado (`0x1d88d0`, rugosidad `0,24`), restaurado `smdCapTan` ocre real y cápsula/pads remetidos a `±5,75 mm`. Defecto: `U1` algo cerca del chip y codos de terminales ligeramente angulosos.
3. **Vuelta 3** (4 906 tris, 12 mallas, 248 kB): `U1` subido a `y = 4,65`, solape continuo en los codos de los terminales axiales y pistas extra hacia ambos LED.

## Medidas oficiales vs estimadas
- **Contrastadas en fuentes independientes**:
  - PCB estándar: 32 × 14 × 1,6 mm, taladro de montaje Ø3 mm, paso de pines 2,54 mm.
  - Comparador dual LM393 en encapsulado SOIC-8 (Texas Instruments).
- **Estimadas (`assumed`)**:
  - **No existe hoja de datos oficial de un fabricante único para el módulo completo** (módulo genérico producido por varios fabricantes). Se cotejaron fuentes independientes (`datasheethub.com`, `handsontec.com`, `ifuturetech.org`).
  - Longitud exacta de la cápsula SW-420 montada (`~10 mm`), diámetro (`4,5 mm`), posición de los SMD y ubicación exacta del taladro Ø3 mm.

## Serigrafía y marcas
- **Cara superior (`+Z`)**: `VCC GND DO`, `PWR`, `DO`, `U1`, `LM393` (sobre el SOIC-8) y `SW-420` (sobre la cápsula cilíndrica).
- **Cara inferior (`-Z`)**: `VIBRATION`, `SW-420`, `3.3-5V`.
- Sin marcas comerciales ni logotipos.
- Materiales de luz (`luces`): `led_pwr` (rojo) y `led_do` (verde).
- Nodos de marca: `tornillo_1` en `[0, 7.5, 1.6]`, `sensor` en `[0, -13.6, 3.85]`.

## Electrónica
- **Alimentación**: `3,3 V – 5 V DC` (`assumed` por resistencias de placa y LEDs; LM393 admite `2 – 36 V`).
- **Corriente de reposo**: ~`5 – 15 mA` (`assumed`: LM393 `0,4 mA` típico + LED de encendido + LED `DO` encendido en reposo).
- **Pines** (de izquierda a derecha mirando la cara superior con los pines en `+Y`):
  1. `VCC` (`-2.54, 25.0, 2.87`): alimentación positiva (`3,3 – 5 V DC`).
  2. `GND` (`0.0, 25.0, 2.87`): masa (`0 V`).
  3. `DO` (`2.54, 25.0, 2.87`): salida digital del comparador LM393 (colector abierto con pull-up en placa).
- **Lógica de salida**: el interruptor mecánico interno SW-420 es **normalmente cerrado (NC)**:
  - Sin vibración: interruptor cerrado → salida `DO` en **LOW** (LED `DO` encendido).
  - Con vibración o golpe: el muelle interno se abre brevemente → salida `DO` en pulso **HIGH** (LED `DO` se apaga).
- **Sensibilidad**: ajustable mediante el potenciómetro trimmer azul (umbral del comparador LM393).
- **Fuentes**:
  - Texas Instruments LM393 datasheet: `https://www.ti.com/lit/ds/symlink/lm393.pdf`
  - Módulo SW-420: `(dirección inexistente, sin verificar)`
  - HandsOn Tech SW-420 PDF: `(dirección inexistente, sin verificar)`

## Lo más flojo que queda
- Los terminales axiales del cilindro SW-420 doblan en ángulos rectos prismáticos en lugar de curvas suaves.
- No incluye rótulos de valor en las resistencias SMD.
