# led-rgb — Módulo LED RGB de 5 mm de cátodo común (KY-016 / HW-479)

## Verificación del modelo 3D
- `ver-componente.mjs`: **CUMPLE** (vuelta 3).
- Geometría: **4 290 triángulos**, **12 mallas**, **203 kB** (dentro del límite `30 000 / 12 / 900 kB`).
- Caja: `[-7.50, -13.31, -2.60]` a `[7.50, 9.50, 11.30]` mm.
- Materiales (12 exactos): `pcbMask`, `pcbTrace`, `pcbEdge`, `silkWhite`, `solderSilver`, `icBlack`, `darkPlastic`, `cavityDark`, `ledDome` (translúcido esmerilado), `led_r`, `led_g`, `led_b` (`luces`).

## Resistencias integradas y común
- **¿Trae resistencias?**: **Sí.** El módulo KY-016 / HW-479 monta **3 resistencias SMD en serie** (una por canal `R`, `G`, `B`), a diferencia de un LED RGB de 4 patas suelto o un KY-009.
  - **Discrepancia de valores entre variantes**: `arduinomodules.info` (HW-479) indica típicamente **`3 × 150 Ω`** (código `151`; algunos lotes montan `3 × 1 kΩ`). `sensorkit.joy-it.net` indica **`180 Ω` (rojo), `100 Ω` (verde) y `100 Ω` (azul)** para `5 V`.
- **¿Cuál es el común?**: **Cátodo común** (`-` = `GND`). Los tres diodos internos comparten el pin **`-`**, que se conecta a masa (`0 V`), y los canales `R`, `G`, `B` se activan con nivel alto (`HIGH` / PWM).

## Medidas oficiales vs. estimadas
- **Oficiales**:
  - Placa: `15 x 19 mm` (`arduinomodules.info`, origen `tienda`).
  - LED: `5 mm` de diámetro.
  - Tensión directa (`Vf`): rojo **`1.8 V`**, verde/azul **`2.8 V`**, corriente máxima **`20 mA`** por canal (`sensorkit.joy-it.net`).
- **Estimadas (`assumed`)**:
  - Espesor de la PCB (`1.6 mm`), posición exacta de los dos taladros (`Ø 2.2 mm` en `x = ±5.0, y = -2.2`), altura de las patas del LED (`1.6 mm`) y separación entre sus 4 patillas (`1.27 mm`).

## Pines (tira acodada de 4 pines hacia `-Y`)
Vista desde la cara superior (componentes), de izquierda a derecha:
1. `-` (`pin_GND`, `x = -3.81`): cátodo común (`0 V`).
2. `R` (`pin_R`, `x = -1.27`): ánodo rojo.
3. `G` (`pin_G`, `x = +1.27`): ánodo verde.
4. `B` (`pin_B`, `x = +3.81`): ánodo azul.

> **Aviso de variantes**: existen clones KY-016 etiquetados `- G R B` en lugar de `- R G B`. Revisar la serigrafía física.

## Serigrafía incluida
- Cara superior: `RGB LED`, `R1`, `R2`, `R3`, `-`, `R`, `G`, `B`.
- Cara inferior: `RGB 5MM CC`, `3X 150 OHM`, `COM - GND`, `-`, `R`, `G`, `B`.
- Cero marcas comerciales ni logotipos.

## Vueltas de revisión visual
1. **Vuelta 1**: `CUMPLE` (`4 290 tris`). Defectos vistos: dos vías en el dorso pisando `"RGB 5MM CC"`, `R1..R3` pegadas al borde de las resistencias SMD y los 3 chips internos R/G/B levemente descentrados sobre los postes metálicos.
2. **Vuelta 2**: `CUMPLE` (`4 290 tris`). Vías bajadas a `x = ±5.8, y = 3.8`, chips R/G/B alineados sobre sus 3 postes de ánodo con poste de cátodo más ancho, rótulos `R1..R3` movidos abajo (`y = -2.35`). Quedó `R3` rozando el borde del pad del agujero derecho.
3. **Vuelta 3**: `CUMPLE` (`4 290 tris`). Resistencias y rótulos `R1`, `R2`, `R3` centrados simétricamente en `x = -2.1, 0.0, +2.1` con holgura limpia respecto a ambos taladros.

## Lógica
- **Modelo eléctrico por canal**:
  - Cada canal es un diodo en serie con su resistencia limitadora hacia el nodo común `GND`.
  - Fórmula de corriente aproximada (si `V_pin > Vf`): `I = (V_pin - Vf) / R`.
  - Con `V_pin = 5.0 V` y `3 × 150 Ω`:
    - Rojo (`Vf = 1.8 V`): `(5.0 - 1.8) / 150 ≈ 21.3 mA` (cercano al límite típico de `20 mA`).
    - Verde/Azul (`Vf = 2.8 V`): `(5.0 - 2.8) / 150 ≈ 14.7 mA`.
  - Con `V_pin = 5.0 V` y variante Joy-It (`180 / 100 / 100 Ω`):
    - Rojo: `(5.0 - 1.8) / 180 ≈ 17.8 mA`.
    - Verde/Azul: `(5.0 - 2.8) / 100 = 22.0 mA`.
  - Mezcla de color lineal por ciclo de trabajo PWM (`0..255` en Arduino `analogWrite`), ya que los 3 chips comparten el encapsulado difusor.
- **Librería habitual**: no requiere librería específica (`pinMode` + `digitalWrite` / `analogWrite` en Arduino; `PWMOut` en CircuitPython).
- **Casos a probar (incluidos fallos)**:
  1. Encender cada canal por separado (`R`, `G`, `B`) y verificar `led_r`, `led_g`, `led_b` y sus corrientes.
  2. Mezcla PWM (ej. `R=255, G=128, B=0` → naranja; `R=255, G=255, B=255` → blanco y corriente total `≈ I_R + I_G + I_B`).
  3. Mal conectado: `-` desconectado (no enciende ningún canal); `-` conectado a `5 V` en vez de `GND` (diodos en inversa, no encienden con salidas en `HIGH`); tensión `< Vf` (corriente `0 mA`).
- **Qué no se probó**: no existe hoja de datos única de un fabricante original para el módulo genérico KY-016; no se simuló en `backend/`.

## Qué quedó más flojo
- El valor exacto de las resistencias SMD varía entre lotes (`3 × 150 Ω`, `180/100/100 Ω` o `3 × 1 kΩ`); se documentó la discrepancia en `datos-oficiales/led-rgb.json`.
- El domo translúcido (`ledDome`, `opacity: 0.44`) deja ver claramente los 3 chips internos R/G/B, pero en el visor no mezcla ópticamente el haz difuso en una sola luz blanca al encender los 3 a la vez.
