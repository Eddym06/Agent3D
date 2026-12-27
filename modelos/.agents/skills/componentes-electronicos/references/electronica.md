# Electrónica: `library/TIPO/ficha.json`

La ficha electrónica vive en `backend/agent3d/plugins/electronics/library/TIPO/ficha.json`. Define **pines, límites eléctricos, consumos, ajustes (`props`), la clase de simulación (`kind`) y la procedencia de cada cifra**.

## 1. Campos comunes a todos los `kind`
```json
{
  "name": "Nombre visible corto",
  "kind": "servo | motor | battery | driver | lcd | board",
  "about": "Qué es, cómo funciona en breve, origen y ejes del modelo.",
  "size": [ancho_mm, fondo_mm, alto_mm],
  "mass_g": 13.4,
  "rest": 23,
  "exit": [-1, 0, 0],
  "props": {},
  "joined": [],
  "pins": {
    "NOMBRE": { "role": "power | ground | signal | source | gpio | motor | output | bus | none", "at": [x, y, z] }
  },
  "figures": [
    { "what": "Qué dato", "value": "Cifra", "source": "https://..." },
    { "what": "Qué dato", "value": "Cifra", "assumed": true }
  ]
}
```
- **`joined`**: listas de pines unidos internamente (p. ej. `[["GND", "GND.2", "GND.3"], ["A4", "SDA"], ["A5", "SCL"]]`).
- **`pins.<NOMBRE>.at`**: en **mm**, en el mismo origen y ejes que `modelo.glb` y `forma.forge`.
- **Campos extra por rol de pin**: `min`/`max` (V) en `power`; `volts` en `source`; `bus` (`"sda"` / `"scl"`) en `bus` o `gpio` I2C; `out` (vector dirección del cable) en `output` y `signal`.

## 2. Propiedades configurables (`props`)
- **Numérica con rango**: `{"default": 500, "min": 300, "max": 1400, "unit": "µs", "text": "Pulso que lo lleva a 0°"}`.
- **Con opciones (`options`)**: `{"default": "serie", "options": ["serie", "paralelo", "mixto"], "text": "Cómo se unen las pilas"}`.
- El motor lee `props[clave] ?? spec.props[clave].default`. Documenta siempre un `text` claro en español.

## 3. Qué números pide cada `kind` (según `parts.py` y `power.py`)

### `servo` (clase `Servo` en `parts.py`)
Objeto `"servo": { ... }`:
- `travel_deg`: recorrido total en grados (ej. `180`).
- `volts`: dos tensiones `[v0, v1]` en V (ej. `[4.8, 6.0]`).
- `torque_Nm`: par máximo `[t0, t1]` en N·m (1 kgf·cm ≈ `0.09807` N·m).
- `deg_per_s`: velocidad sin carga `[w0, w1]` en °/s (`60° / 0.1 s = 600`).
- `dead_us`: banda muerta en µs (ej. `5`).
- `idle_mA`, `stall_mA`: consumo en reposo y bloqueado (mA).
- `silence_ms`: tiempo sin pulso tras el que afloja (ej. `100`).
- `loose`: fracción de par que conserva sin señal (ej. `0.2`).

### `motor` (clase `Motor` en `parts.py`)
Objeto `"motor": { ... }`:
- `volts`: tensión nominal (V).
- `rpm`: velocidad sin carga a `volts`.
- `idle_mA`, `stall_mA`: corriente sin carga y bloqueado (mA).
- `min_V`, `max_V`: rango de trabajo (V).
- `inertia_gcm2`: inercia del rotor en g·cm².

### `battery` (clase `Battery` en `parts.py`)
Objeto `"battery": { ... }`:
- `count`: número de celdas físicas en el portapilas (`1`, `2`, `4`).
- `configs`: mapa `nombre -> [en_serie, en_paralelo]` (ej. `{"serie": [4, 1], "paralelo": [1, 4], "mixto": [2, 2]}`).
- `cells`: mapa `clase -> { volts, curve, ohms, mAh }`, donde:
  - `curve`: puntos `[[fraccion_carga, voltios], ...]` entre `0` y `1`.
  - `ohms`: `[r_vacia, r_llena]` en ohmios.
  - `mAh`: capacidad de una celda.

### `driver` (clase `Bridge` en `parts.py` + `Grid` en `power.py`)
Objeto `"driver": { ... }`:
- `supply`: nombre del pin de alimentación de motores (ej. `"12V"`).
- `logic`: nombre del pin lógico (ej. `"5V"`).
- `bridges`: lista de puentes `[enable, [inA, outA], [inB, outB]]`.
- `drop_V`, `high_ohms`, `low_ohms`: caída de tensión y resistencia de rama alta/baja.
- `flyback_V`, `flyback_ohms`: diodos de rueda libre.
- `max_mA`, `idle_mA`: corriente máxima por salida y en reposo.
- `dropout_V`: caída del regulador interno de 5 V.
- `works_V`: tensión lógica mínima a la que responde.

### `lcd` (clase `Lcd` en `parts.py`)
Objeto `"lcd": { ... }`:
- `columns`, `rows`: caracteres por línea y líneas (`16`, `2`).
- `view`: `[ancho_mm, alto_mm]` de la ventana visible.
- `dot`, `dot_pitch`, `pitch`: tamaño de punto, paso de punto y paso de carácter (mm).
- `logic_mA`, `light_mA`: consumo de lógica y retroiluminación (mA).

### `board`
- Campo `"board"`: identificador FQBN del compilador (ej. `"arduino:avr:uno"`).
- Pines `source` con `"volts"` (`5`, `3.3`), `ground`, `gpio` (y `"bus"` para I2C), `none`.

## 4. Cómo leer una hoja de datos y marcar `source` vs `assumed`
- Busca primero dimensiones mecánicas, par/velocidad, tensiones, corriente y orden de pines en la hoja oficial del fabricante.
- Convierte unidades con cuidado: `1 kgf·cm = 0.0980665 N·m`, `s/60° → 60 / s` °/s, `mΩ → Ω`.
- **`source`**: ponlo solo cuando hayas leído la cifra real en esa URL concreta.
- **`assumed: true`**: obligatorio para cualquier valor típico, aproximado o tomado de memoria (p. ej. corriente bloqueado si no aparece en la hoja, banda muerta, resistencia interna de NiMH, peso estimado).
- **Los números de `plantillas/` son de ejemplo**, no valores por defecto: cámbialos todos o márcalos `assumed` porque los has pensado para esta pieza.
- **`size`** es el cuerpo como lo da la hoja, sin orejas ni cables. El comprobador lo compara con el nodo `body` del modelo: pon orejas y cable en nodos aparte. **`mass_g`** es lo que pesa entero.
- **Prohibido** inventar cifras o URLs para rellenar `figures`.

### `sensor` (clases de `senses.py`)
Objeto `"sensor": { ... }`. `device` elige qué siente: `ultrasonic`, `distance_analog`, `distance_switch`, `reflect`, `motion_ir`, `climate`, `light`, `imu`, `contact` o `lidar`. Los demás campos dependen de él: copia los del sensor de `library/` con el mismo `device`.
- `eye`: `{"at": [x, y, z], "way": [x, y, z]}`, desde dónde mira y hacia dónde, en los ejes del modelo. Tiene que caer en la cápsula o la lente del GLB. `ear`, si escucha por otro sitio.
- `idle_mA`: consumo. `reach_mm`, `half_deg`: alcance y medio ángulo del haz.
- `analog` y `digital`: qué pin da cada salida. `curve`: parejas [distancia, voltios o fracción] de la hoja.
- Lo que el conjunto no puede dar (temperatura, luz) va en `props`.

### `device` (piezas sueltas de `devices.py`)
- `base`: la pieza de `devices.py` cuya lógica usa (`resistor`, `diode`, `led`, `npn`, `nmos`, `potentiometer`, `switch`…). Los pines llevan los mismos nombres que en ella.
- `defaults`: las cifras que cambian respecto a esa base, con los nombres de sus `figures`. Míralos con `electronics.catalog` y `types: ["diode"]`.
- Los pines van con `"role": "none"`, y `text` dice cuál es cada uno.
