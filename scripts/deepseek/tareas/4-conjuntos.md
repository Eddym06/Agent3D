# Conjuntos: el lenguaje

Un diseño puede tener hoy una sola `part`. Añade un bloque `assembly` con varias piezas que comparten medidas, para que cambiar un eje cambie su agujero.

- Medidas comunes arriba y piezas que las usan.
- Colocar cada pieza respecto a una cara o un eje de otra.
- Declarar la unión: fija, giro o deslizante, con su eje y sus topes.
- Encajes con holgura explícita.

Haz solo la parte del lenguaje: `syntax.py`, `engine.py` y una función nueva que devuelva las piezas, su sitio y sus uniones como datos simples. Convertir eso en piezas y juntas del proyecto es de otra persona, porque vive en `__init__.py`: describe en el informe exactamente qué debe llamar y con qué.

Los diseños de una pieza siguen igual. Hecho cuando una bisagra de tres piezas y un eje con dos soportes se rehacen al cambiar el diámetro común, sin que las piezas se corten, con sus muestras.
