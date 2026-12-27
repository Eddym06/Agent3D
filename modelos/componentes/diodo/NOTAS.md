# Diodo rectificador axial DO-41 (tipo 1N4007)

- **Resultado de verificación**: `CUMPLE`
- **Presupuesto**: `1 152` triángulos (tope 4 000), `3` mallas (tope 6), `35 kB` (tope 80 kB).
- **Caja**: `[-5,48, -1,32, -3,20]` a `[5,48, 1,32, 2,62]` mm.

## Medidas oficiales vs. estimadas
- **Con fuente** (JEDEC DO-204AL / DO-41, Vishay / onsemi 1N4007): cuerpo `L = 4,10–5,21 mm` (modelado `4,7 mm`), `D = 2,00–2,70 mm` (modelado `2,6 mm`), patas `d = 0,71–0,86 mm` (modelado `0,8 mm`).
- **Paso de pines**: rejilla estándar `10,16 mm` (0,4"). `pin_A` (ánodo) en `[-5,08, 0, -3,20]`, `pin_K` (cátodo, banda plateada) en `[5,08, 0, -3,20]`.
- **Estimado**: anchura y posición de la banda del cátodo (`0,8 mm` centrada en `x = 1,54 mm`), chaflanes de extremos (`0,14–0,28 mm`), pequeño cuello de moldeo en salida de patas (`+0,08 mm`), radio de doblado (`1,0 mm`) y bajada de patas (`3,2 mm`).

## Evolución en 3 vueltas
1. **Vuelta 1**: cuerpo epoxi negro con chaflanes, banda plateada en `+X` y patas gruesas dobladas con curva Bezier suave (`960` tris, `31 kB`).
2. **Vuelta 2**: se ensanchó y acercó la banda del cátodo al extremo `+X` (`0,80 mm`, `x = 1,54 mm`) y se subió su brillo metálico (`metalness: 0.62`, `roughness: 0.30`).
3. **Vuelta 3**: se añadieron los pequeños cuellos de moldeo donde las patas emergen del epoxi y se corrigió la orientación del chaflán de la punta (`1 152` tris, `35 kB`).

## Qué quedó más flojo
- No lleva marcado láser (`1N4007`) sobre el epoxi negro para mantener el peso en `35 kB` sin texturas.
