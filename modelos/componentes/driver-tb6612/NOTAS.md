# Driver doble de motor DC TB6612FNG

## Verificación
- `node modelos/ver-componente.mjs modelos/componentes/driver-tb6612/modelo.glb`: **CUMPLE** (`fallos: []`).
- Presupuesto: **7 248 triángulos**, **9 mallas**, **385 kB** (topes: 30 000 / 12 / 900 kB).
- `verificar.py` sobre `datos-oficiales/driver-tb6612.json`: **10/10 citas enteras** (0 a medias, 0 no halladas, 0 direcciones sin abrir).
- Caja envolvente: `[-10.16, -10.16, -8.5]` a `[10.16, 10.16, 3.32]` mm.

## Medidas y fuentes
- **Placa roja**: 20,32 × 20,32 × 1,6 mm, paso 2,54 mm, separación entre filas 15,24 mm (`X = ±7,62`), 2 agujeros de montaje Ø2,0 mm en `(0, ±8,0)`.
- **Fuentes**:
  - [Pololu TB6612FNG #713](https://www.pololu.com/product/713) (VM recomendado 4,5–13,5 V, VCC 2,7–5,5 V, 1 A continuo / 3 A pico por canal, PWM hasta 100 kHz, pull-down interno en `STBY`).
  - [SparkFun TB6612FNG Hookup Guide](https://learn.sparkfun.com/tutorials/tb6612fng-hookup-guide/all) (tabla de verdad completa, todos los GND unidos internamente).
- **Discrepancia registrada**: SparkFun indica `VM` desde 2,2 V mientras Pololu recomienda 4,5–13,5 V (debajo de 4,5 V con menor rendimiento). Se toma 4,5–13,5 V como rango prudente.
- **Estimado**: dimensiones de la placa roja 20,32 × 20,32 mm, posición exacta de MLCC/resistencias y agujeros `(0, ±8,0)`.

## Pines (2×8, paso 2,54 mm)
- **Izquierda** (`X = -7,62`, de `+Y` a `-Y`): `VM`, `VCC`, `GND`, `AO1`, `AO2`, `BO2`, `BO1`, `GND2`.
- **Derecha** (`X = +7,62`, de `+Y` a `-Y`): `PWMA`, `AIN2`, `AIN1`, `STBY`, `BIN1`, `BIN2`, `PWMB`, `GND3`.

## Serigrafía y detalles incluidos
- Cara superior (`+Z`): chip `TB6612FNG` en encapsulado `SSOP-24` con patas *gull-wing* y referencia láser `TB6612FNG`, condensadores MLCC (`1206`, `0805`) y resistencias SMD (`0603`). Sin marcas comerciales.
- Cara inferior (`-Z`): rótulos legibles de los 16 pines y `TB6612`.

## Lógica
- **Alimentación**:
  - `VM`: 4,5–13,5 V para los motores (máx. 1 A continuo / 3 A pico por canal).
  - `VCC`: 2,7–5,5 V para la lógica interna.
  - `GND`, `GND2`, `GND3`: unidos internamente.
- **Habilitación (`STBY`)**: tiene resistencia *pull-down* interna; debe ponerse en **`HIGH`** (`2,7–5,5 V`) para sacar los puentes H del reposo.
- **Tabla de verdad por canal (`A` o `B`)**:
  - `STBY = L`: salidas en alta impedancia (*standby*).
  - `IN1 = H, IN2 = L, PWM = H`: giro `CW` (`O1 = H, O2 = L`).
  - `IN1 = L, IN2 = H, PWM = H`: giro `CCW` (`O1 = L, O2 = H`).
  - `IN1 = H, IN2 = H` (o `PWM = L`): freno corto (*short brake*, `O1 = L, O2 = L`).
  - `IN1 = L, IN2 = L, PWM = H`: parada libre (*stop / coast*, `O1/O2 = OFF`).
- **PWM**: frecuencia admitida en `PWMA`/`PWMB` hasta **100 kHz**.
- **Librerías habituales**: `SparkFun_TB6612FNG_Arduino_Library` o control directo con `pinMode` / `digitalWrite` / `analogWrite`.
- **Casos a probar (incluidos fallos)**:
  - `STBY = LOW` o sin conectar → ambos motores parados en *standby*.
  - `CW`, `CCW`, freno corto (`IN1=H, IN2=H`) y parada libre (`IN1=L, IN2=L`).
  - Variación de ciclo útil en `PWMA`/`PWMB` (0..100 %).
  - Sin `VCC` o sin `VM` o sin `GND` común → salidas inactivas.
  - Sobretensión en `VM` (>13,5 V) o en `VCC` (>5,5 V) y sobrecorriente sostenida (>1 A continuo por canal).

## Qué quedó más flojo y vueltas de mejora
- **Vuelta 1**: `7 248` tris, `9` mallas, `385 kB`, CUMPLE; la etiqueta `TB6612FNG` sobre el chip quedó enterrada bajo la cara superior del `SSOP-24` y las resistencias estaban muy pegadas a las patas derechas.
- **Vuelta 2**: elevada la etiqueta `TB6612FNG` a `z = PCB_T + 1.68` y desplazadas las resistencias a `x = 4.7`.
- **Más flojo**: no incluye las letras `A`/`B` ni las serigrafías en la cara superior junto a cada pad (están todas en la cara inferior para no quedar tapadas por las soldaduras).
