# nivel-agua

Sensor analógico de nivel de agua o lluvia sobre PCB roja de `20 × 62 × 1,6 mm` con 10 pistas paralelas expuestas (`40 × 16 mm`) en peine intercalado, transistor NPN en `SOT-23`, resistencias SMD, LED de encendido (`led_pwr`), 2 taladros Ø3,0 mm (`tornillo_1`, `tornillo_2`) y cabecera acodada de 3 pines (`S`, `+`, `-`).

## Verificación del modelo
- `node modelos/ver-componente.mjs modelos/componentes/nivel-agua/modelo.glb`: **CUMPLE** (tras 3 vueltas).
- Presupuesto: `3 232` triángulos, `9` mallas, `167 kB` (límite: `30 000` tris, `12` mallas, `900 kB`).
- Sin marcas ni logotipos comerciales; serigrafía funcional (`S`, `+`, `-`, `WATER SENSOR`, `PWR`, `WATER LEVEL`, `3-5V DC`, marcas de graduación y línea máxima).

## Vueltas y correcciones
1. **Vuelta 1**: `PWR` pisaba ligeramente la línea blanca de nivel máximo; la pista lateral de retorno quedaba muy pegada al décimo dedo del peine; faltaban marcas laterales de nivel.
2. **Vuelta 2**: se subió `PWR` a `y = 14,0`, se desplazó la pista lateral a `x = 8,85` con ancho `0,48 mm` y se añadieron las marcas de graduación laterales cada `5 mm`.
3. **Vuelta 3**: verificación visual final en ambas caras (frente, dorso, fondo claro y oscuro) sin solapes ni artefactos.

## Medidas oficiales vs estimadas
- **Cotejadas (sin fabricante único)**: PCB `~62 × 20 mm`, zona de detección `40 × 16 mm`, paso de pines `2,54 mm` (cotejado entre referencias comerciales y tutorial DigiKey, `assumed`).
- **Estimadas (`assumed`)**: espesor PCB `1,6 mm`, posición de taladros Ø3 mm (`±7,0, 24,5`) y trazado exacto de los SMD.

## Electrónica
> **Nota:** módulo genérico sin hoja de datos de fabricante único; datos cotejados entre tutorial técnico de DigiKey y especificaciones comerciales estándar (`assumed`).

- **Alimentación (`+`)**: `3 V` a `5 V DC`.
- **Consumo**: `< 20 mA`.
- **Principio y salida (`S`)**: las 10 pistas expuestas forman una resistencia variable en paralelo según la altura del agua; la salida `S` es analógica (tensión cercana a `0 V` en seco y creciente al aumentar el nivel sumergido).
- **Recomendación de uso**: no alimentar en continuo dentro del agua para evitar electrólisis/corrosión de las pistas; energizar solo durante la lectura desde un pin digital o transistor.
- **Pines (cabecera de 3 pines hacia `+Y`, izquierda a derecha vista frontal)**:
  1. `S` — Señal analógica.
  2. `+` — Alimentación (`3–5 V`).
  3. `-` — Masa (`0 V`).

## Lo más flojo que queda
- Las marcas de graduación laterales no llevan cifras numéricas grabadas (`0..4`).
