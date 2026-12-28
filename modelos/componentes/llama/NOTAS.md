# llama

Módulo detector de llama infrarrojo (`14 × 32 × 1,6 mm`) con fototransistor IR negro brillante Ø5 mm (`YG1006`, `760–1100 nm`), comparador `LM393` SOIC-8, potenciómetro trimmer azul, 2 LED (`led_pwr` rojo y `led_do` verde), taladro Ø3,0 mm (`tornillo_1`) y cabecera acodada de 4 pines (`VCC`, `GND`, `DO`, `AO`).

## Verificación del modelo
- `node modelos/ver-componente.mjs modelos/componentes/llama/modelo.glb`: **CUMPLE** (tras 3 vueltas).
- Presupuesto: `4 902` triángulos, `11` mallas, `243 kB` (límite: `30 000` tris, `12` mallas, `900 kB`).
- Sin marcas ni logotipos comerciales; referencias técnicas (`LM393`, `YG1006`, `FLAME SENSOR`, `3.3-5V`, `VCC`, `GND`, `DO`, `AO`, `PWR`, `DO`).

## Vueltas y correcciones
1. **Vuelta 1**: `LM393` quedaba entre el borde del `SOIC-8` y la arandela del taladro; las vías en `(±5,2, 11,4)` rozaban `VCC` y `AO`.
2. **Vuelta 2**: se bajó el `LM393` (`y = 0,2`) y el potenciómetro (`y = -7,4`) dejando sitio limpio para el rótulo `LM393` (`y = 3,8`); se movieron las vías a `(±5,4, 9,6)`.
3. **Vuelta 3**: verificación visual final en ambas caras (frente, dorso, claro y oscuro) sin solapes ni artefactos.

## Medidas oficiales vs estimadas
- **Cotejadas (sin fabricante único)**: PCB `~32 × 14 mm`, fototransistor Ø5 mm, paso `2,54 mm` (datasheethub / Seeed Grove Flame Sensor), comparador `LM393` (Texas Instruments).
- **Estimadas (`assumed`)**: espesor PCB `1,6 mm`, posición exacta del taladro Ø3 mm (`0, 7,5`), SMD y longitud de las patas acodadas del `YG1006`.

## Electrónica
- **Fuentes**: `LM393` TI (`https://www.ti.com/lit/ds/symlink/lm393.pdf`), `YG1006` (`https://wiki.seeedstudio.com/Grove-Flame_Sensor/`) y módulo genérico (`(dirección inexistente, sin verificar)`).
- **Alimentación (`VCC`)**: `3,3 V` a `5 V DC`.
- **Consumo**: `~15 mA` típico con LED encendido (`assumed`).
- **Espectro y campo**: `760 nm` a `1100 nm` (pico `~940 nm`), ángulo `~60°`, alcance orientativo `20–100 cm` según tamaño de llama y ajuste.
- **Salidas**:
  - `DO`: salida digital del `LM393` (bajo `~0 V` al detectar llama, alto `VCC` en reposo; ajustable con potenciómetro).
  - `AO`: tensión analógica proporcional a la radiación IR recibida.
- **Pines (cabecera de 4 pines hacia `+Y`, izquierda a derecha vista frontal)**:
  1. `VCC` — Alimentación (`3,3–5 V`).
  2. `GND` — Masa (`0 V`).
  3. `DO` — Salida digital.
  4. `AO` — Salida analógica.
  - **Advertencia (`assumed`)**: algunos módulos invierten el orden (`AO`/`DO`/`GND`/`VCC`) o solo sacan 3 pines; verificar siempre la serigrafía.

## Lo más flojo que queda
- Los codos de las 2 patas del fototransistor IR están hechos con prismas a 90° en lugar de un arco curvo.
