# Medir y dejar notas

**Cuándo:** hace falta una cota, o quieres señalar un problema en su sitio en vez de describirlo.

## Medir
1. `measure(do="entities")` da los ids de caras y aristas; con `near` las ordena por cercanía.
2. `measure(do="take")` consulta sin guardar. `measure(do="add")` deja la cota dibujada y se recalcula sola.
3. Entre agujeros, `use: "axis"` en los dos: superficie a superficie mide otra cosa.
4. `exact: false` significa medido sobre una malla. Dilo.

## Notas
1. `annotations(do="list")` y `annotations(do="read")`: mira primero lo que dejó el usuario. Es su forma de pedirte cosas.
2. `agent_look` para ver el sitio.
3. `annotations(do="add")` con `anchor` y un texto corto: el problema y qué propones.
4. Para dibujar encima: `capture` = `image.id` y `view.camera` = `camera`, los dos de `agent_look`, y `marks` con puntos **de 0 a 1**, fracción de la imagen, no píxeles. Sin `view.camera` tampoco podrás añadir trazos después con `annotations(do="draw")`.
5. `annotations(do="show")` lleva al usuario a esa vista. Resuelta, márcala con `annotations(do="edit")`; no la borres sin preguntar.

## Errores comunes
- **Estimar una medida mirando la imagen.** Mídela.
- **Olvidar `view.camera`:** el dibujo queda descolocado.
- **Fiarse de una nota vieja:** si `since` dice que las piezas se movieron, vuelve a mirar.

## Comprobar
`annotations(do="read")` devuelve la imagen con tu dibujo: mírala. Si trae `image_error`, no se pudo dibujar: di que no has visto cómo quedó. `measure(do="list")` con `status: "lost"` avisa de que la cara ya no existe.
