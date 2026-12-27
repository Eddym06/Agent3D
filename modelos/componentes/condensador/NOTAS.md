# Condensador electrolítico radial 100 µF 25 V

- **Resultado de verificación**: `CUMPLE`
- **Presupuesto**: `1 200` triángulos (tope 4 000), `5` mallas (tope 6), `44 kB` (tope 80 kB).
- **Caja**: `[-3,15, -3,15, -4,20]` a `[3,22, 3,15, 11,00]` mm.

## Medidas oficiales vs. estimadas
- **Con fuente** (estándar radial Ø6,3 × 11 mm 100 µF 25 V: Nichicon / Rubycon / Panasonic / Keltron): `D = 6,3 ± 0,5 mm`, `L = 11,0 ± 1,0 mm`, paso `P = 2,5 ± 0,5 mm`, pata `d = 0,5 ± 0,05 mm`.
- **Polaridad**: `pin_1` positivo en `[-1,25, 0, -4,20]` (pata más larga); `pin_2` negativo en `[1,25, 0, -3,00]` (pata más corta, lado de la franja clara y signos «−»).
- **Estimado**: perfil de la garganta de engarce inferior, anchura de la franja clara (~39°), grosor de la marca de alivio en X, junta de goma inferior y longitudes de recorte de las patas.

## Evolución en 3 vueltas
1. **Vuelta 1**: funda azul marino, garganta inferior, tapa de aluminio, franja clara, tres signos «−», junta de goma y patas con longitudes distintas (`1 164` tris, `41 kB`). En las imágenes se detectaron dos fallos reales: normales invertidas en la tapa de aluminio (se veía a través hasta la goma inferior) y la franja clara quedó en `-X` en lugar de `+X` bajo los signos «−».
2. **Vuelta 2**: se sustituyó la tapa de aluminio por `CylinderGeometry` cerrada (quedó correcta con la cruz de alivio visible) y se añadió el tramo de franja en la garganta, aunque el signo de `rotateZ` dejó la franja en `-X`.
3. **Vuelta 3**: se corrigió `rotateZ(Math.PI / 2)` para centrar la franja en `+X` justo bajo los signos «−» y alineada con `pin_2`, y se añadieron los dos tramos cónicos que unen la franja continuamente a través de la garganta (`1 200` tris, `44 kB`).

## Qué quedó más flojo
- No lleva texto serigrafiado (`100µF 25V`) en la funda para mantener el peso bajo `80 kB` sin texturas; los tres signos «−» son barras macizas geométricas en relieve.
