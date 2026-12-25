# wall_cabinet — Armario alto de cocina de dos puertas

- **Inicio:** 18:31:12
- **Fin:** 18:32:56 (~1 min 44 s)
- **Vueltas:** 3
- **Medidas:** caja `[-400, -373.7, -350]` a `[400, 0, 350]` mm (`800.0 × 373.7 × 700.0 mm`). Cuerpo `800 × 340 × 700 mm`, origen en centro de la cara trasera (`y=0`, `z=0` a media altura), puertas de `20 mm` con rendija de `3 mm`.
- **Triángulos / mallas:** `2808` triángulos, `6` mallas (GLB fuente: `284.2 kB`).
- **Biblioteca:** `2808` caras (sin decimación), **`67 kB`** (`CUMPLE`).

## Cambios entre vueltas
1. **Vuelta 1:** costados, techo y fondo de roble con cajeado real para la tira de luz LED empotrada apagada, dos puertas biseladas verde salvia mate con rendija real de `3 mm` y tiradores verticales de latón cepillado.
2. **Vuelta 2:**
   - Recortados los tiradores `2.5 mm` en `-Y` para entrar dentro del límite `-375` (`-373.7 mm`).
   - Rehecha la veta del roble más recta y natural (sin ondas anchas tipo cebra) y suavizado el ruido de la laca verde salvia mate.
   - Encajada la trasera entre costados, techo y fondo para eliminar el parpadeo con las tablas exteriores.
3. **Vuelta 3:**
   - Retranqueado `innerBox` (`sombra`) 12 mm hacia delante respecto a `y=0` porque su cara trasera seguía coincidiendo y parpadeando con la trasera de roble.

## Qué quedó flojo
- La trasera vista de cerca es lisa y sin herrajes de colgado ni rebaje de ventilación.
- Las arandelas de los tiradores de latón son pequeñas y se notan sobre todo en plano corto.
