# Notas técnicas — Modelo 3D tipo Creality Ender-3 V3

## Medidas reales (de `ficha.json` y referencias públicas)
- **Estructura y volumen útil**: `i3` (cinemática CoreXZ representada con `plate` móvil en `Y`, `beam` en `Z` y `head` en `X, Z`), cama útil `220 × 220 × 250 mm` (`creality-ender-3-v3/ficha.json`).
- **Altura mínima de la barra (`beam`)**: `>= 14 mm` sobre la punta de la boquilla (`min.z = 23,5 mm` en el modelo).
- **Envolvente de referencia en `ficha.json` (`exterior`, marcada estimada)**: `[433, 413, 491] mm`. Resultado real del GLB: `435,9 × 416,2 × 491,0 mm` (`X ∈ [-217,9, +218,0]`, `Y ∈ [-206,5, +209,7]`, `Z ∈ [0,0, 491,0]`), a `< 3 mm` de la ficha.
- **Pórtico de fundición oscuro abierto**: arco monolítico en una sola extrusión en U invertida (`y ∈ [28,0, 82,0]`, interior real `|x| >= 158,6 mm` y techo interior `z >= 448,6 mm`).
- **Pantalla táctil derecha**: formato vertical `4,3"` (`56 × 94 mm` exterior, `48 × 82 mm` vidrio apagado sin texto ni logotipos), montada sobre soporte en L con bisagra y puntal en la esquina delantera derecha, despejada por encima de la tapa de la base (`z >= 69 mm > 64 mm`).

## Medidas estimadas y decisiones de diseño
- **Saliente libre de la boquilla (`4,0 mm`)**: heredado como estimado de `ficha.json`. Punta exacta en `z = 0,000 mm`; calcetín de silicona desde `z = 4,5 mm` (con bisel incluido) y conductos duales de aire desde `z = 7,0 mm` (con bisel incluido).
- **Altura de la cama sobre el suelo (`F = 110,0 mm`)**: estimada para alojar el faldón de fundición (`64 mm`), las varillas cromadas Y (`Ø10 mm`, tope `z = 79,2 mm`), el carro lineal inferior de la cama (`z_mundo >= 82,2 mm`) y dejar holgura vertical sobre el cabezal en `Z = 250 mm` (`441,4 mm` bajo el arco en `448,6 mm`).
- **Placa PEI (`235 × 235 mm`)**: con lengüeta frontal de `11 mm`, ranuras táctiles estrictamente bajo `z = 0` (`plate.max.z = 0,000 mm`), dos esquineras traseras de alineación, cama de aluminio, bastidor en H y bloques LM10UU sobre las dos varillas Y.
- **Cabezal (`head`)**: `57,8 × 48,0 × 81,4 mm` (radio XY máximo `32,66 mm`). Tapa frontal abombada (`tapaAbombada`) en gris neutro más claro (`headCover`), ventilador axial de `7` aspas inclinadas tras rejilla horizontal de `3` lamas, conductos laterales que dejan el frente central libre a `35°` (margen `+0,85 mm`).
- **Holguras numéricas verificadas en todo el recorrido**:
  - `head` vs `beam` (`x ∈ [-110, +110]`): **0** solapamientos AABB; separación mínima real en Y = **`+0,57 mm`** (`beam.min.y = 23,17` frente a `head.max.y = 22,60`, incluyendo las cabezas de los tornillos Allen de la guía MGN12).
  - `beam` vs `base` (`z ∈ [0, 250]`): **0** triángulos de `base` intersectando la caja barrida de `beam`; holgura mínima `X = +0,47 mm` (respecto a las varillas Z), `Z_arriba = +8,32 mm`, `Z_abajo = +39,73 mm`.
  - `head` vs `base` (`x ∈ [-110, +110]`, `z ∈ [0, 250]`): **0** triángulos de `base` intersectados.
  - `plate` vs `base` (`y ∈ [-110, +110]`): **0** triángulos de `base` intersectados; holgura mínima `Z_bajo = +2,02 mm`, `X_lateral = +38,30 mm`.
  - `head` vs `plate` en `z = 0`: `0` vértices bajo `z = -0,05`, `0` vértices con `r > 6 mm` bajo `z = 3,94 mm`.
  - Hueco abierto del pórtico (`|x| <= 100`, `y ∈ [20, 90]`, `z ∈ [120, 400]`): **0** triángulos de `base`.
- **Validación `ver.mjs` (3 vueltas completas)**: **CUMPLE**, `72.398` triángulos, `40` mallas, `17` materiales, `3.250 kB`.

## Qué quedó flojo o mejorable
- **Tubo PTFE superior hacia el cabezal**: el sensor de filamento izquierdo y el tubo PTFE fijo rodean el hombro exterior del pórtico hasta un racor superior, pero falta el tramo flexible dinámico hasta el extrusor porque los cuatro nodos del simulador se mueven rígidamente.
- **Unión visual carro Z ↔ varilla Z**: para garantizar matemáticamente cero penetración entre `beam` y `base` (holgura `+0,47 mm`), el carro lateral de `beam` se detiene junto a la varilla cromada Z sin envolverla en un casquillo cerrado.
- **Caras ocultas / detalle interno**: los motores CoreXZ traseros y el motor Y son bloques simplificados con tapa circular y tornillos; el mazo eléctrico bajo la cama y la parte interna del eje Y no incluyen sensores ni topes de fin de carrera visibles.
- **Sin bobina montada**: en el lateral izquierdo se modeló solo el soporte escalonado con tope final y el sensor de filamento para mantener despejada la silueta de la impresora.
