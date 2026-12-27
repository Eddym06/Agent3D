# LED de 5 mm rojo difuso (T-1 3/4)

- **Resultado de verificación**: `CUMPLE`
- **Presupuesto**: `1 384` triángulos (tope 4 000), `3` mallas (tope 6), `54 kB` (tope 80 kB).
- **Caja**: `[-3,02, -3,02, -5,00]` a `[2,57, 3,02, 8,60]` mm.

## Medidas oficiales vs. estimadas
- **Con fuente** (encapsulado estándar LED 5 mm T-1 3/4: RS Online / Kingbright / Vishay): cuerpo `Ø5,0 mm`, pestaña `Ø5,9 mm` con lado plano en el cátodo, altura `8,6 mm`, paso `2,54 mm` (0,1"), patas cuadradas `0,5 × 0,5 mm`.
- **Polaridad**: `pin_A` (ánodo) en `[-1,27, 0, -5,00]` (pata más larga, unida al poste); `pin_K` (cátodo) en `[1,27, 0, -3,50]` (pata más corta, lado plano de la pestaña en `+X`, unida al yunque).
- **Material luminoso**: `led_on` (rojo difuso translúcido, `opacity: 0.78`, `roughness: 0.36`, `depthWrite: false`).
- **Estimado**: espesor de pestaña (`1,0 mm`), silueta interna del poste y yunque, y longitudes recortadas de patas (`5,0` y `3,5 mm`).

## Evolución en 3 vueltas
1. **Vuelta 1**: lente translúcida con pestaña plana en `+X`, domo hemisférico, patas cuadradas y armazón interno (`1 360` tris, `55 kB`). Al revisar `detalle.jpg` se vio que las puntas cónicas estaban abiertas/invertidas y que el dado dorado parecía flotar.
2. **Vuelta 2**: se cerraron las patas con `BoxGeometry` limpia, se asentó el dado sobre la repisa superior del yunque y se aumentó la difusión/contraste apagado-encendido del material `led_on` (`1 328` tris, `53 kB`).
3. **Vuelta 3**: se ajustó la unión entre pestaña y cilindro empezando en `z = H_FLANGE` con un pequeño faldón (`+0,06 mm`) para suavizar el encuentro moldeado (`1 384` tris, `54 kB`).

## Qué quedó más flojo
- La unión plana entre el cilindro y la pestaña translúcida aún muestra una línea brillante por el solape de transparencia; el dado interno no lleva hilo de oro (bond wire) visible.
