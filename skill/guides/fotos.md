# Copiar un objeto a partir de sus fotos

**Cuándo:** la persona quiere rehacer algo real (unas gafas, un mando, una tapa) y tiene fotos.

La foto es suya. Entra limpia, sin lugar ni fecha, y **no la ves hasta que ella lo permite** en la pantalla. Verla la envía a tu servicio. Si contesta `photo_private`, pídeselo y espera: no busques otra forma de abrirla.

## Antes de modelar
1. `photos(do="list")`. Si no hay ninguna, pide de tres a cinco: de frente, de lado, desde arriba y los detalles; de lejos y con zoom, con luz pareja y fondo liso.
2. Pide **una medida real** (el ancho total, con regla o calibre) y márcala con `photos(do="set")`: `points` son sus dos extremos y `mm`, la distancia. No la inventes. `photo_mm` dice cuánto abarca la foto: con eso estimas lo demás.
3. Míralas de una en una con `photos(do="look", mode="photo")` y escribe la lista de piezas: qué es, de qué material, qué va delante de qué y qué se repite al otro lado.

## Modelar
- **Lo simétrico, una vez:** `piece derecha "Derecha" mirror izquierda across yz`. Cambia sola cuando cambia la izquierda.
- **Una pieza por material y por color.** Si algo es igual en varios sitios, una pieza con varios puntos en su `place`.
- Primero los volúmenes grandes y sus sitios; los detalles, cuando el contorno ya encaja.

## Encajar la cámara
1. Empieza con `target` en el centro del modelo y `fov`, que es el ángulo de arriba abajo: un móvil sin zoom ronda 50 con la foto tumbada y 70 de pie; con zoom 2×, 27 y 39.
2. `photos(do="look", mode="overlay", camera={…})`: el contorno azul es el modelo. Primero la dirección, luego la distancia, y al final el `target`.
3. Cuando siga el borde del objeto, guárdala con `photos(do="set", camera={…})`.
4. Con escala y cámara, `model_size_percent` dice si el modelo que encaja mide de más (110 = un 10 %).

## Antes de darlo por terminado
Mira cada foto junto al modelo, `side` y `overlay`, después del último cambio. Escribe con `photos(do="review")` qué coincide, qué se parece y qué no. Mientras falte, las respuestas traen `photos_to_compare`. La persona lo lee tal cual: di lo que salió mal y lo que la foto no deja ver (la parte de atrás, un grosor).

## Errores comunes
- **Medir en la foto lo que está más lejos o más cerca que lo marcado.** La escala solo vale a esa distancia.
- **Ajustar el modelo para tapar una cámara mal puesta.** Compruébalo con otra foto desde otro lado.
- **Decir que es igual.** Es una reconstrucción: las medidas que nadie dio son estimadas.

## Comprobar
`photos(do="list")`: cada foto tiene su cámara y su `review` con `stale: false`, y ninguna respuesta trae ya `photos_to_compare`.
