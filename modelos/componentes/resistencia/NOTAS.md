# Resistencia axial 1/4 W (220 Ω ±5 %)

- **Resultado de verificación**: `CUMPLE`
- **Presupuesto**: `2 160` triángulos (tope 6 000), `6` mallas (tope 8), `63 kB` (tope 80 kB).
- **Caja**: `[-5,36, -1,22, -3,20]` a `[5,36, 1,22, 2,41]` mm.

## Medidas oficiales vs. estimadas
- **Con fuente** (Yageo CFR Series, CFR-25 normal 1/4 W): cuerpo `L = 6,3 ± 0,5 mm`, `D = 2,4 ± 0,2 mm`, patas `d = 0,55 ± 0,05 mm`, paso formado M-type `P = 10,0 ± 1,0 mm` (montado en rejilla estándar `10,16 mm` = 0,4").
- **Código de colores** (IEC 60062, 220 Ω ±5 %): `banda_1` rojo (2), `banda_2` rojo (2), `banda_3` marrón (×10), `banda_4` dorado (±5 %).
- **Estimado**: diámetro de cintura del cuerpo en forma de hueso (`2,04 mm`), radio de doblado (`0,85 mm`), bajada bajo la placa (`3,2 mm`), anchura y posición axial de las 4 bandas.

## Estructura de mallas y nodos
- `body` con mallas separadas: `cuerpo`, `patas`, `banda_1`, `banda_2`, `banda_3`, `banda_4` (cada banda también tiene material con el mismo nombre para repintarla según el valor).
- Nodos de pin: `pin_1` en `[-5,08, 0, -3,20]`, `pin_2` en `[5,08, 0, -3,20]`.

## Evolución en 3 vueltas
1. **Vuelta 1**: cuerpo en forma de hueso, 4 bandas de 220 Ω y patas curvadas. Falló solo el peso (`106 kB` > 80 kB) con `4 216` tris; `banda_1` caía un poco hacia el interior del cuello.
2. **Vuelta 2**: se redujeron segmentos (22 radiales, 1 axial en bandas centrales), se reposicionaron `banda_1` y `banda_4` simétricas sobre los bulbos y se amplió el radio de curvatura a `0,85 mm`. Pasó a `CUMPLE` (`2 160` tris, `60 kB`).
3. **Vuelta 3**: se dividió cada pata en dos rectas de 1 segmento + curva Bezier de 8 segmentos para suavizar el codo a 90°, se añadió chaflán de corte en las puntas y se ajustó el tono cálido del epoxi beis (`0xdab885`, `roughness: 0.34`).

## Qué quedó más flojo
- El cuerpo es un color liso sin rugosidad ni variación de barniz por textura; al acercarse mucho (`detalle.jpg`) se nota ligeramente la poligonización en la curva del borde de la banda dorada.
