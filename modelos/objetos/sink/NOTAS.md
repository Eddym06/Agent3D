# sink — Fregadero de acero de un seno

- **Inicio:** 18:28:02
- **Fin:** 18:29:39 (~1 min 37 s)
- **Vueltas:** 3
- **Medidas:** caja `[-280, -220, -203]` a `[280, 220, 2]` mm (`560.0 × 440.0 × 205.0 mm`). Borde superior a `z = 2.0 mm` (nada por encima). Seno interior `500 × 380 × 180 mm`, esquinas `R35 mm`, desagüe `Ø90 mm`.
- **Triángulos / mallas:** `8804` triángulos, `4` mallas (GLB fuente: `365.5 kB`).
- **Biblioteca:** `8804` caras (sin decimación), **`201 kB`** (`CUMPLE`). `shapes` de `receta.json` intactos.

## Cambios entre vueltas
1. **Vuelta 1:** chapa de doble cara (interior bien orientado hacia arriba/adentro y carcasa exterior sólida debajo), reborde enrollado con junta de goma, caída radial hacia el desagüe, cesta perforada con agujeros reales y rebosadero trasero.
2. **Vuelta 2:**
   - Ajustada la curva de caída del fondo (`t^1.15`) y el asiento del aro del desagüe para eliminar el filo oscuro en la boca del desagüe.
   - Sustituida la placa del rebosadero por una pieza redondeada inclinada con el ángulo real de la pared trasera.
3. **Vuelta 3:**
   - Aligerada la cesta perforada (`bevelEnabled: false`, `curveSegments: 8`) porque su bisel generaba 9168 triángulos y al intentar reducir `sink` en `biblioteca.py` se colapsaba una malla fina. Ahora entra entera con `8804` caras y `201 kB`.

## Qué quedó flojo
- El rebosadero es una chapa fina con ranuras oscuras delante; de muy cerca se nota que no está troquelado hacia dentro de la pared.
- En el fondo del seno se aprecian suaves líneas diagonales de sombreado al pasar de rectángulo redondeado a círculo en solo cinco anillos.
