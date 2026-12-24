# Modelar con una receta

**Cuándo:** hay que cambiar la forma de una pieza en más de un sitio, o con algo que no sea un agujero, un borde o una cara: un refuerzo, una ranura, un hueco para tuerca, un eje más grueso, texto, vaciarla. También para crear una pieza sencilla (separador, soporte, adaptador, tapa). Vale en piezas STEP y, con menos pasos, en STL y 3MF cerrados.

Una receta es una lista de pasos en datos. Sale entera o no sale: si el paso 3 falla, la pieza queda como estaba y el error dice en qué paso y por qué. Se deshace de una vez.

## Pasos
1. Mide antes: `measure(do="entities")` da las caras con su id y centro; `parts_inspect`, el tamaño. Las cifras salen de ahí.
2. `shape_edit(do="build", part, ops, preview: true)` y lee `steps`: cada uno dice cuánto volumen cambió. Si no cuadra con lo que esperabas, corrige.
3. Repite sin `preview` y con `look: true`.
4. Comprueba lo que motivó el cambio: choques, resistencia, impresión.
5. En piezas de STEP, entrega la lista y el STEP nuevo, como en [retoques](retoques.md).

Pieza nueva: `shape_edit(do="create", name, ops)`. El primer paso es un `add` con `at`. Queda suelta: únela con `joints(do="create")`.

## Cómo se dice dónde
- **Todo va en el mundo, en mm**, también con la pieza girada.
- `at` es el centro de la base de la forma. `on` es la cara plana donde se apoya: `add` sale de ella y `cut` entra. Con `on`, `at` se ajusta a la cara, y sin `at` va a su centro. Sin `on`, la forma crece hacia `dir` (por defecto, arriba).
- En una cara vertical, la `x` de la forma va hacia la derecha de quien la mira de frente y la `y` hacia arriba. En una horizontal vista desde arriba, `x` es la X del mundo.
- Una cara o arista se nombra por su id (el de antes de la receta) o por un punto `[x, y, z]` que esté sobre ella. Lo que crean los pasos no tiene id: usa un punto, que quede dentro de la cara y no en su borde.
- En `slot`, `length` va en la `x` de la forma; en `profile`, los puntos son `[x, y]`. Para lo contrario, `turn: 90`.
- En `text`, `size` es el alto de las mayúsculas.
- `cut` sin `h` atraviesa todo lo que encuentre. Con `h`, un aviso dice si parte de la forma cae fuera de la pieza.

## Ejemplos
Refuerzo atornillado, con los bordes suaves:
```json
{"do": "build", "part": "p_base", "ops": [
  {"op": "add", "shape": "box", "size": [30, 6, 20], "on": "f_arriba", "at": [0, 10, 24]},
  {"op": "round", "size": 2, "last": true},
  {"op": "hole", "screw": "M4", "head": "counterbore", "on": "f_arriba", "at": [25, 10, 24], "repeat": {"mirror": [1, 0, 0], "at": [0, 0, 0]}}]}
```
Seis agujeros en círculo: `{"op": "hole", "d": 5, "on": "f_tapa", "at": [20, 0, 10], "repeat": {"circle": [0, 0, 0], "count": 6}}`

Escuadra por su contorno, con una esquina redondeada (tercer número): `{"op": "add", "shape": "profile", "points": [[0, 0], [30, 0], [30, 5], [5, 5, 3], [5, 30], [0, 30]], "h": 20, "at": [0, 0, 0], "dir": [0, -1, 0]}`

Hueco para que entre otra pieza: `{"op": "cut", "shape": "part", "part": "p_motor", "gap": 0.2}`

Rosca de verdad para imprimir: `{"op": "thread", "face": [4, 0, 15], "screw": "M8", "gap": 0.2}`

Mover una cara con el borde redondeado: `remove` del redondeo, `move_face` y otra vez `round`.

## Errores comunes
- **`nothing_changes`:** la forma no toca material. Casi siempre `at` no está en el mundo, o falta `on`.
- **`broken_apart`:** lo añadido no toca la pieza. Un `add` que solo roza por una línea tampoco vale: métela unas décimas.
- **`threaded_hole`:** ya tiene rosca tallada. Deshazla antes de cambiar el agujero.
- **`point_shared`:** el punto cae justo en el borde de dos caras.
- **Rosca o solo su agujero.** `kind: "tap"` hace el agujero para roscar con macho, que es lo normal en metal. `thread` talla la rosca: es para imprimir, de M6 en adelante sale mejor. Con M3 o M4 en plástico usa `kind: "insert"` o `"nut"`.
- **Inserto:** la medida es la habitual. Pide la ficha del que tenga la persona.
- **Escalar para ajustar un encaje.** `scale` cambia también los tornillos: usa `resize` o `move_face`.
- **Rediseñar a base de recetas.** Si cambia la idea de la pieza, es trabajo del CAD: dilo.

## Comprobar
`steps` suma lo esperado, `size_after` es el que querías, no hay choques nuevos y la imagen enseña el cambio en su sitio.
