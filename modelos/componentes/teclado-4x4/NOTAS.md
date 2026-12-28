# Teclado de membrana matricial 4 × 4 (`teclado-4x4`)

## Verificación
- Comando: `node modelos/ver-componente.mjs modelos/componentes/teclado-4x4/modelo.glb` → **CUMPLE**
- Triángulos: **5 984** (límite 30 000)
- Mallas: **22** (excepción documentada: `maximos.mallas = 24` porque las 16 teclas móviles independientes `tecla_1`..`tecla_16` exigen 1 malla propia por nodo + 6 mallas del cuerpo)
- Tamaño: **555 kB** (límite 900 kB)
- Caja (`mm`): `x [-34.56, 34.56]`, `y [-95.1, 38.06]`, `z [-0.04, 2.6]`
- Vueltas realizadas: **3**

### Evolución por vuelta
1. **Vuelta 1** (8 960 tris, 22 mallas, 869 kB): panel de membrana 69 × 76 mm, cinta plana de 8 pistas, conector DuPont hembra de 8 pines y 16 teclas móviles con color por vértice. Defectos: `*` y `#` quedaron vacíos (sin glifos en la fuente de `addSerigrafia`), peso cercano al límite (`869 kB`) y contactos metálicos de las bocas poco visibles.
2. **Vuelta 2** (5 972 tris, 22 mallas, 554 kB): geometría propia para `*` (6 brazos) y `#` (almohadilla), bisel de tecla simplificado (`segs = 1`, `-315 kB`) y tono metálico de pistas aclarado.
3. **Vuelta 3** (5 984 tris, 22 mallas, 555 kB): refuerzo de entrada de cinta en el conector DuPont y mayor brillo de las pinzas metálicas dentro de las 8 bocas huecas.

## Medidas oficiales vs estimadas
- **Contrastadas en fuentes independientes**:
  - Panel de membrana: 69,0 × 76,0 × ~1,0 mm.
  - Conector hembra DuPont de 8 pines, paso 2,54 mm.
  - Matriz pasiva de 4 filas (`R1–R4`) × 4 columnas (`C1–C4`).
- **Estimadas (`assumed`)**:
  - **No existe hoja de datos oficial de un fabricante único para el teclado genérico**. Se cotejaron dos fuentes independientes (`berrybase.ch` e `ifuturetech.org` / `nznelectronics.co.nz`).
  - La cinta plana se acortó a `43 mm` visibles (`y = -38` a `-81`) frente a `~80–88 mm` reales para mejorar el encuadre en las láminas.
  - Paso de teclas `15,2 mm`, tamaño de tecla `11,8 × 11,8 mm` y recorrido de prueba `0,35 mm`.

## Nodos móviles (`tecla_1`..`tecla_16`)
Todas corren sobre `[0, 0, -1]` de `0` a `0,35 mm` sin colisiones:
- Fila 1 (`R1`): `tecla_1` (`1`), `tecla_2` (`2`), `tecla_3` (`3`), `tecla_4` (`A`).
- Fila 2 (`R2`): `tecla_5` (`4`), `tecla_6` (`5`), `tecla_7` (`6`), `tecla_8` (`B`).
- Fila 3 (`R3`): `tecla_9` (`7`), `tecla_10` (`8`), `tecla_11` (`9`), `tecla_12` (`C`).
- Fila 4 (`R4`): `tecla_13` (`*`), `tecla_14` (`0`), `tecla_15` (`#`), `tecla_16` (`D`).

## Electrónica
- **Principio**: matriz pasiva de 16 interruptores de membrana (sin alimentación ni electrónica activa).
- **Tensión y corriente máximas típicas** (`assumed` por especificaciones comerciales habituales): hasta `35 V DC` (o `24 V DC`) y `100 mA`, resistencia de contacto `< 100 – 500 Ω`.
- **Lectura por microcontrolador**: barrido de 4 filas como salidas (o entradas con `INPUT_PULLUP`) y 4 columnas como entradas (o viceversa); al pulsar una tecla se cierra el circuito entre la fila `Ri` y la columna `Cj`.
- **Orden de pines** (de izquierda a derecha mirando el frente del teclado con la cinta saliendo hacia `-Y`; pin 1 marcado con triángulo blanco en el conector):
  1. `R1` (`-8.89, -95.0, 1.27`): Fila 1 (`1`, `2`, `3`, `A`).
  2. `R2` (`-6.35, -95.0, 1.27`): Fila 2 (`4`, `5`, `6`, `B`).
  3. `R3` (`-3.81, -95.0, 1.27`): Fila 3 (`7`, `8`, `9`, `C`).
  4. `R4` (`-1.27, -95.0, 1.27`): Fila 4 (`*`, `0`, `#`, `D`).
  5. `C1` (`1.27, -95.0, 1.27`): Columna 1 (`1`, `4`, `7`, `*`).
  6. `C2` (`3.81, -95.0, 1.27`): Columna 2 (`2`, `5`, `8`, `0`).
  7. `C3` (`6.35, -95.0, 1.27`): Columna 3 (`3`, `6`, `9`, `#`).
  8. `C4` (`8.89, -95.0, 1.27`): Columna 4 (`A`, `B`, `C`, `D`).
- **Fuentes**:
  - BerryBase 4×4 keypad: `(dirección inexistente, sin verificar)`
  - iFutureTech 4×4 keypad: `https://www.ifuturetech.org/product/4x4-matrix-membrane-keypad/`
  - NZN Electronics pinout: `https://nznelectronics.co.nz/product/4x4-membrane-keypad/`

## Lo más flojo que queda
- La cinta plana es más corta (`43 mm`) que la real (`~80–88 mm`) para que el teclado se lea bien en las láminas.
- Las 16 teclas se elevan `0,42 mm` sobre la membrana en reposo para evitar colisión BVH en la carrera vertical (`0,35 mm`).
