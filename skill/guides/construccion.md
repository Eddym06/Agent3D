# Guía de construcción

**Cuándo:** el diseño está cerrado y alguien lo va a fabricar, o necesitas saber de una vez cómo se hace.

## Pasos
1. `guide_propose` sugiere qué se compra, imprime, corta o mecaniza. **Es una propuesta:** enséñasela al usuario y solo después `guide_accept`, o `guide_assign` pieza a pieza. Si no está, déjalas sin aceptar y dilo.
2. `guide_set_purchase` con norma, medida y proveedor de lo comprado, solo con datos que te hayan dado.
3. Ten [pasos](armado.md) comprobados y, si hay, [cables](cableado.md) con su paso.
4. `guide_set_intro` con lo que haga falta saber antes de empezar.
5. `guide_illustrate` crea las imágenes. Espera con `jobs_wait`.
6. `guide_read` para repasarla entera y `guide_show` para abrirla. La persona la imprime desde ahí. Durante el montaje, `guide_mark` marca lo hecho cuando el usuario lo diga.

## Errores comunes
- **Inventar una norma, una tienda o un precio.** Si no consta, déjalo vacío: sale en `missing`.
- **Creer que `missing` lo sabe todo:** no detecta que falte un adhesivo, una rosca sin dibujar o una herramienta mal elegida. Repásalo.
- **Construir con una copia vieja:** mira `edition`; `stale: true` significa que el diseño cambió después de imprimirla.
- **Cambiar el diseño y no rehacer las imágenes:** las que tienen `stale` ya no valen.

## Comprobar
`guide_get`: `undecided` vacío, `missing` vacío o explicado, `edition` al día y ninguna imagen con `stale`.
