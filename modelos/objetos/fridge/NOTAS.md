# fridge — Nevera combi de dos puertas

- **Inicio:** 18:33:00
- **Fin:** 18:34:41 (~1 min 41 s)
- **Vueltas:** 2
- **Medidas:** caja `[-300, -374, 0]` a `[300, 328.5, 1850]` mm (`600.0 × 702.5 × 1850.0 mm`). Congelador inferior de `620 mm`, puertas de `55 mm` de grosor, rendija de `14 mm` con goma visible detrás, zócalo con rejilla de 4 lamas sobre patas de `22 mm`. Sin pantalla ni dispensador.
- **Triángulos / mallas:** `6196` triángulos, `7` mallas (GLB fuente: `460.6 kB`).
- **Biblioteca:** `6196` caras (sin decimación), **`199 kB`** (`CUMPLE`).

## Cambios entre vueltas
1. **Vuelta 1:** carcasa blanco cálido mate, dos puertas con cantos curvos y tiradores verticales empotrados en `-X`, goma magnética trasera en ambas puertas, divisoria horizontal oscura, zócalo inferior con rejilla hecha, 4 patas regulables en `z=0` y tapa trasera técnica.
2. **Vuelta 2:**
   - Reconstruidas ambas puertas como un único perfil extruido (`extruirY`) con la muesca del tirador recortada en `-X`, eliminando la costura vertical de la vuelta 1 y ajustando el núcleo para compensar el bisel de `4.5 mm` (`x = ±300 mm`).
   - Adelantado el faldón del zócalo a `DOOR_FRONT_Y + 14 mm` y aclaradas ligeramente las lamas para que la rejilla se distinga mejor.
   - Añadido pasador cilíndrico discreto de bisagra intermedia en `+X` y enrasada la tapa de bisagra superior en `z = 1850 mm`.

## Qué quedó flojo
- La rejilla del zócalo queda parcialmente en sombra bajo la puerta del congelador en la vista frontal a media altura.
- El panel trasero es un rectángulo liso oscuro; no tiene parrilla trasera ni rebaje para el cable de alimentación.
