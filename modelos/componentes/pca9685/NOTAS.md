# pca9685 — Módulo driver PWM de 16 canales y 12 bits PCA9685 (I2C)

## Verificación del modelo 3D
- `ver-componente.mjs`: **CUMPLE** (vuelta 3).
- Geometría: **14 464 triángulos**, **12 mallas**, **663 kB** (dentro del límite `30 000 / 12 / 900 kB`).
- Caja: `[-35.81, -12.70, -2.60]` a `[35.81, 12.70, 11.10]` mm.
- Materiales (12 exactos): `pcbMask`, `pcbTrace`, `pcbEdge`, `silkWhite`, `aluminumCap`, `solderSilver`, `icBlack`, `darkPlastic`, `cavityDark`, `smdCapTan`, `terminalBlue`, `led_pwr` (`luces`).

## Medidas oficiales vs. estimadas
- **Oficiales**:
  - Placa: `62.5 x 25.4 x 1.6 mm` (página de producto Adafruit 815; espesor típico PCB `1.6 mm`).
  - Peso con tiras 3×4 y borna: `9 g` (5.5 g sin conectores).
  - Taladros de montaje: `Ø 2.5 mm` (`downloads` de la guía Adafruit).
  - Paso de pines: `2.54 mm`.
- **Estimadas (`assumed`)**:
  - Distancia entre centros de los 4 taladros (`55.88 x 19.05 mm`).
  - Posición y dimensiones exactas del condensador electrolítico (`Ø 6.3 x 9.5 mm`), borna azul (`7.4 x 6.8 x 8.2 mm`), MOSFET `SOT-23` y puentes `A0..A5`.

## Serigrafía incluida
- Cara superior: pines laterales (`GND`, `OE`, `SCL`, `SDA`, `VCC`, `V+`) en ambos extremos, `PCA9685 16CH`, `I2C 0X40`, `A0 A1 A2 A3 A4 A5`, `V+  GND`, filas `PWM`, `V+`, `GND`, canales `0..15`.
- Cara inferior: `16-CH 12-BIT PWM I2C`, `VCC 3-5V  V+ SERVO 5-6V`, `0X40 - 0X7F`.
- Cero marcas comerciales ni logotipos.

## Vueltas de revisión visual
1. **Vuelta 1**: `NO CUMPLE` (`V+_TERM` y `GND_TERM` lejos de la mordaza metálica). Defectos vistos: solape de `V+ GND` con `PCA9685 16CH`, rótulos laterales pisando plásticos/condensador, una vía cruzando el texto del dorso.
2. **Vuelta 2**: `NO CUMPLE` (distancia de vértices `1.22 mm` en la mordaza plana de la borna). Textos y pistas ya limpios.
3. **Vuelta 3**: `CUMPLE`. Contacto metálico añadido en la boca de la borna en la coordenada exacta del nodo `pin_V+_TERM` / `pin_GND_TERM`, etiquetas laterales ajustadas (`height: 0.72`) y leyenda inferior `0X40 - 0X7F` bajada a `y = -11.55`.

## Lógica
- **Alimentación**:
  - `VCC` (lógica del chip y pull-ups I2C de `10 kΩ`): `2.3 V – 5.5 V` según la hoja NXP (`3–5 V` recomendado en la placa).
  - `V+` (alimentación externa de servos/cargas, borna o tira lateral): **no alimenta al chip**; típica `5–6 V` para servos.
  - `GND`: masa común obligatoria entre `VCC`, `V+` y el microcontrolador.
- **Pines y conexiones internas**:
  - Los 6 pines de control de ambos extremos (`GND, OE, SCL, SDA, VCC, V+` y `*2`) son idénticos y están unidos en paralelo para encadenar placas.
  - `OE` es activo en bajo (`LOW` = salidas habilitadas, `HIGH` = salidas deshabilitadas/Hi-Z); lleva resistencia de pull-down por defecto.
  - Cada salida `PWM0..PWM15` lleva en serie una resistencia de `220 Ω` en la placa; corriente máxima de salida tótem-pole del chip `25 mA` (sink) / `10 mA` (source) a `5 V`.
  - Los 16 canales comparten **la misma frecuencia global de PWM**; cada canal controla independientemente sus ticks de encendido y apagado.
- **Protocolo y registros (NXP PCA9685)**:
  - Dirección I2C de 7 bits por defecto: **`0x40`** (rango configurable `0x40–0x7F` con puentes `A0..A5`; hasta 62 módulos en el mismo bus). Soporta I2C Fast-mode Plus hasta `1 MHz`, dirección `All Call` y 3 direcciones `Sub Call`.
  - `MODE1` (`0x00`): bit `SLEEP` (necesario poner a 1 antes de escribir `PRE_SCALE`), bit `AI` (auto-incremento).
  - Registros por canal: `0x06` (`LED0_ON_L`) hasta `0x45` (`LED15_OFF_H`), 4 bytes por canal (`ON_L`, `ON_H`, `OFF_L`, `OFF_H`, 12 bits = `0..4095`).
  - `PRE_SCALE` (`0xFE`): frecuencia típica `24 Hz – 1526 Hz` (por defecto `200 Hz` con oscilador interno típico de `25 MHz`).
  - Fórmula de la hoja: `prescale = round(osc_clock / (4096 * update_rate)) - 1`. Para `50 Hz` a `25 MHz`: `prescale = round(25_000_000 / (4096 * 50)) - 1 = 121` (`0x79`).
- **Librería habitual**: `Adafruit PWM Servo Driver Library` (`Adafruit_PWMServoDriver.h` en Arduino) / `adafruit-circuitpython-pca9685` y `ServoKit` en Python.
- **Casos a probar (incluidos fallos)**:
  1. Configurar `PRE_SCALE` en `SLEEP`, activar `AI`, escribir `LED0_ON/OFF` y verificar que los 16 canales conservan el valor leído.
  2. Comprobar que el ancho de pulso a `50 Hz` coincide con la fórmula (`ticks * 20 ms / 4096`).
  3. Comprobar que con `OE` en `HIGH` todas las salidas se deshabilitan.
  4. Comprobar cambio de dirección I2C con `A0..A5` (por defecto `0x40` no debe chocar con `0x41` si se cierra `A0`).
  5. Mal conectado: sin `VCC` (no responde I2C); sin `V+` (responde I2C pero el servo conectado no se mueve); `SCL`/`SDA` cruzados (no hay ACK).
- **Qué no se probó**: no existe simulación eléctrica del chip en `backend/` ni compilación con `Adafruit_PWMServoDriver` dentro de este encargo de modelo y datos.

## Qué quedó más flojo
- La tira de 3×4 canales de servo no lleva los colores diferenciados amarillo/rojo/negro de las placas comerciales porque se usó el límite estricto de 12 mallas (`darkPlastic` único).
- Los 48 pines de los encabezados de servo están modelados todos, pero solo los 16 pines `PWM0..PWM15` llevan nodo `pin_PWMx` (los carriles `V+` y `GND` ya están expuestos en `V+`, `GND`, `V+2`, `GND2`, `V+_TERM`, `GND_TERM`).
- La distancia entre centros de los 4 taladros (`55.88 x 19.05 mm`) no apareció publicada textualmente en la página HTML consultada de Adafruit.
