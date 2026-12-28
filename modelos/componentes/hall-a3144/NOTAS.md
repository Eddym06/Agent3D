# Módulo sensor de efecto Hall A3144 (`hall-a3144`)

## Verificación
- Comando: `node modelos/ver-componente.mjs modelos/componentes/hall-a3144/modelo.glb` → **CUMPLE**
- Triángulos: **5 088** (límite 30 000)
- Mallas: **11** (límite 12)
- Tamaño: **260 kB** (límite 900 kB)
- Caja (`mm`): `x [-7.0, 7.0]`, `y [-22.06, 25.11]`, `z [-0.72, 6.8]`
- Vueltas realizadas: **3**

### Evolución por vuelta
1. **Vuelta 1** (4 626 tris, 10 mallas, 238 kB): geometría base, sensor TO-92S achaflanado, LM393, potenciómetro azul, 2 LED y 4 pines acodados. Defectos detectados: `LM393` parcialmente tapado bajo el chip, falta de pistas de cobre visibles y ausencia de pads estañados superiores en los 3 pines del A3144 y los 4 pines de cabecera.
2. **Vuelta 2** (5 048 tris, 11 mallas, 258 kB): se separó el material `pcbTrace`, se añadieron pistas en ambas caras y pads superiores circulares. Defecto detectado: el rótulo `LM393` en `z = T + 1,56` quedó bajo la cara superior del SOIC-8 (`T + 1,64`).
3. **Vuelta 3** (5 088 tris, 11 mallas, 260 kB): `LM393` subido a `z = T + 1,66` rotado `90°`, punto de pin 1 en esquina del SOIC-8 y `U1` movido a `y = 4,35`. Todo legible y sin solapes.

## Medidas oficiales vs estimadas
- **Oficiales / contrastadas**:
  - Encapsulado TO-92S (UA) del sensor Allegro A3144 (~4,1 × 3,0 × 1,5 mm, paso de pines 1,27 mm).
  - Comparador dual LM393 en encapsulado SOIC-8 (`ti.com`).
  - PCB estándar de módulo comparador genérico: 32 × 14 × 1,6 mm, paso de pines 2,54 mm.
- **Estimadas (`assumed`)**:
  - **No existe hoja de datos oficial de un fabricante único para el módulo completo** (es un diseño genérico fabricado por múltiples proveedores). Se cotejaron dos fuentes independientes (`components101.com` y `handsontec.com` / `phippselectronics.com`).
  - Posición exacta del taladro Ø3 mm, SMD pasivos, altura de las patas dobladas del A3144 y ubicación de las vías.
  - Algunos módulos genéricos de efecto Hall se venden con solo 3 pines (`VCC, GND, DO`) u orden invertido; aquí se documenta la variante clásica de 4 pines `VCC, GND, DO, AO`.

## Serigrafía y marcas
- **Cara superior (`+Z`)**: `VCC GND DO AO`, `PWR`, `DO`, `U1`, `LM393` (sobre el SOIC-8) y `3144` (sobre la cara activa del sensor Hall).
- **Cara inferior (`-Z`)**: `HALL SENSOR`, `A3144`, `3.3-5V`.
- Sin marcas comerciales ni logotipos.
- Materiales de luz (`luces`): `led_pwr` (rojo) y `led_do` (verde).
- Nodos de marca: `tornillo_1` en `[0, 7.5, 1.6]`, `sensor` en `[0, -20.5, 3.45]`.

## Electrónica
- **Alimentación del módulo**: `3,3 V – 5 V DC` (`assumed` por resistencias de LED y divisor del comparador; el chip A3144 desnudo admite `4,5 V – 24 V` según hoja Allegro y el LM393 admite `2 V – 36 V` según TI).
- **Corriente de reposo**: ~`4 – 10 mA` (chip A3144 + LM393 `0,4 mA` típico + LED `PWR`).
- **Corriente máxima de salida**: `25 mA` continua (colector abierto del A3144, hoja Allegro); salida `DO` del LM393 colector abierto con pull-up en placa.
- **Pines** (contados de izquierda a derecha viendo la cara superior de componentes con los pines arriba en `+Y`):
  1. `VCC` (`-3.81, 25.0, 2.87`): alimentación positiva (`3,3 – 5 V DC`).
  2. `GND` (`-1.27, 25.0, 2.87`): masa (`0 V`).
  3. `DO` (`1.27, 25.0, 2.87`): salida digital del comparador LM393. Estado **HIGH** en reposo; pasa a **LOW** (`0 V`) cuando se acerca un campo magnético de polo Sur suficiente frente a la cara marcada y supera el umbral del potenciómetro.
  4. `AO` (`3.81, 25.0, 2.87`): salida analógica tomada de la etapa del sensor antes del comparador (en módulos con A3144 digital la señal hace transición brusca al activarse; solo es proporcional en variantes lineales tipo SS49E).
- **Polaridad magnética**: el A3144 es un interruptor Hall **unipolar**; se activa con el **polo Sur** acercado perpendicularmente a la cara plana marcada (`+Z`).
- **Fuentes**:
  - Allegro A3141–A3144 datasheet: `(dirección inexistente, sin verificar)`
  - Texas Instruments LM393 datasheet: `https://www.ti.com/lit/ds/symlink/lm393.pdf`
  - Referencias del módulo genérico: `https://components101.com/sensors/hall-effect-sensor-module`, `(dirección inexistente, sin verificar)`

## Lo más flojo que queda
- Las 3 patas del sensor TO-92S doblan en ángulo recto de prismas en lugar de un radio suave de doblado.
- No incluye los valores impresos en las resistencias SMD (`103`, `102`).
