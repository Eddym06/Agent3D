# Guía de construcción

**Cuándo:** el diseño está cerrado y alguien lo va a fabricar, o necesitas saber de una vez cómo se hace.

## Pasos
1. `guide(do="propose")` sugiere qué se compra, imprime, corta o mecaniza. **Es una propuesta:** enséñasela al usuario y solo después `guide(do="accept")`, o `guide(do="assign")` pieza a pieza. Si no está, déjalas sin aceptar y dilo.
2. `guide(do="set_purchase")` con norma, medida y proveedor de lo comprado, solo con datos que te hayan dado.
3. Ten [pasos](armado.md) comprobados y, si hay, [cables](cableado.md) con su paso.
4. `guide(do="set_intro")` con lo que haga falta saber antes de empezar.
5. `guide(do="illustrate")` crea las imágenes. Espera con `jobs(do="wait")`.
6. `guide(do="read")` para repasarla entera y `guide(do="show")` para abrirla. La persona la imprime desde ahí. Durante el montaje, `guide(do="mark")` marca lo hecho cuando el usuario lo diga.

## Archivos para el taller
- **Imprimir en 3D:** `export(do="model")` da 3MF o STL de las piezas elegidas.
- **Láser, chorro de agua o papel:** `export(do="outline")` da DXF o SVG a tamaño real de una cara plana. De una chapa de ForgeDown sale el desplegado con sus pliegues.
- **Otro CAD:** `shape_export` da STEP exacto.

Cuenta al usuario los `warnings` y `skipped` del resultado.

## Errores comunes
- **Inventar una norma, una tienda o un precio.** Si no consta, déjalo vacío: sale en `missing`.
- **Creer que `missing` lo sabe todo:** no detecta que falte un adhesivo, una rosca sin dibujar o una herramienta mal elegida. Repásalo.
- **Construir con una copia vieja:** mira `edition`; `stale: true` significa que el diseño cambió después de imprimirla.
- **Cambiar el diseño y no rehacer las imágenes:** las que tienen `stale` ya no valen.

## Comprobar
`guide(do="get")`: `undecided` vacío, `missing` vacío o explicado, `edition` al día y ninguna imagen con `stale`.
