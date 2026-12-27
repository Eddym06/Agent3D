# Resistencia de un mecanismo en marcha

**Cuándo:** una pieza trabaja dentro de un mecanismo que se mueve y quieres saber cuál es la más débil. Instalar, sujeciones y cómo se lee un factor: [esfuerzos](esfuerzos.md).

## Pasos
No copies fuerzas a mano:
1. Simula con `motion_simulate` (mira [simulación](simulacion.md)). La simulación debe ser de la versión actual: si es antigua, repítela.
2. Calcula con `fea_results(do="from_motion", run="run_1a2b3c4d", quality="draft", instants=2)`. Sin `parts` se calculan las 12 piezas propias con más carga (las compradas, si las pides); `instants` elige los peores instantes por fuerza, par, contactos e inercia (no más de 8 por pieza).
3. Lee `parts` ordenadas de peor a mejor: `factor`, `max_von_mises`, `max_displacement`, `time_s`, `instant`, `dominant_load` y `equilibrium_error_percent`. Al acabar, el usuario ve todas las piezas a la vez, cada una según lo cerca que está de su propio límite, con la más débil señalada.
4. Cambia lo que ve: `fea_results(do="show", part="p_…")` una sola pieza; `all=true` todas otra vez; `kind="modes"` (o `stress`, `buckling`, `thermal`) otro tipo de simulación. Él hace lo mismo pulsando una pieza en la vista.

Ejemplo corto para un brazo con una carga en la punta: simula con `motion_simulate` y luego pide
`fea_results(do="from_motion", quality="draft")`. El resultado usa las fuerzas y pares vectoriales de cada junta, los contactos con su punto, el peso y la inercia de cada punto. No inventa una sujeción: fija solo los seis grados de libertad sobrantes en puntos de reacción casi nula y da el desequilibrio. **Si `equilibrium_error_percent` pasa del 2 %, no hay factor fiable** y lo dice. Los avisos indican qué caras se usaron para cada junta o contacto, y si no se encontró una cara no se coloca la carga en cualquier sitio. Entre piezas unidas, la fuerza pasa por donde se tocan (menos de 0,3 mm), no por la junta dibujada; si tiene varios caminos se reparte por área, sin contar el apriete de los tornillos, y lo avisa. En juntas acopladas, la fuerza se pone donde se tocan: entera en el flanco de un diente (con lo que separa las ruedas), en el arco de la polea o en la rosca, y la malla se afina ahí. En una correa falta el tensado previo; un acople `ratio` no dice qué une las piezas y se queda en sus juntas, con un aviso. Los tornillos y tuercas cuentan sin rozamiento. Un pico de choque de un solo paso se distingue de una carga sostenida: si el peor instante es un pico, la cifra es orientativa.

## Errores comunes
- **Calcular con una simulación vieja:** si el diseño cambió, repite `motion_simulate`.
- **Dar por buena una cifra con desequilibrio** de más del 2 %, o la de un pico de choque de un solo paso.
- **Olvidar el apriete:** aquí no cuenta. Si la duda es una unión, usa `joined` en [esfuerzos](esfuerzos.md).

## Comprobar
`equilibrium_error_percent` bajo, el instante peor tiene sentido al verlo con `motion_results(do="playback")` y la carga que manda es la que esperabas.
