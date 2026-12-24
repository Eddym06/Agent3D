# Choques en todo el movimiento

Hoy un conjunto solo comprueba que sus piezas no se cortan montadas.

- Una regla que recorre las uniones entre sus topes y dice si algo choca: qué dos piezas, con qué valores de cada unión y cuánto se meten. También la holgura mínima y dónde ocurre.
- Piezas que siempre se tocan, como un eje y su soporte, no cuentan como choque; las unidas por una unión se miran con la misma vara que en el montaje.
- **Alcance:** la caja o la nube de puntos a la que llega una cara elegida, y si llega a un punto dado.
- Con muchas uniones no caben todas las combinaciones: explora primero cada una por separado y sus extremos, después combinaciones repartidas y repetibles, y afina alrededor de lo más cercano a chocar. Di siempre cuántas posiciones miraste. **No encontrar un choque no demuestra que no exista: el texto lo dice así.**

Descarta por cajas antes de cortar sólidos. Usa mallas con su error conocido para buscar y el sólido exacto para confirmar. Debe servir para 30 piezas y 6 uniones en menos de 20 segundos; si no llega, corta por tiempo y dilo.

Hecho cuando un brazo de tres giros encuentra un choque puesto a propósito que solo ocurre con dos uniones a la vez, da el ángulo a menos de 0,5° del calculado a mano, y no inventa ninguno en uno correcto.
