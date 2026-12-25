# Alisar y pellizcar de verdad

Lee `ops/sculpt.py`, `clay/field.py` (`Smooth`, `Warp`, `Zone`) y `clay/surfacing.py`. Esculpir funciona, pero dos retoques son flojos:

- **`smooth`** apenas se nota y, sobre una arista viva, deja ondas en el borde de la zona. Como una pieza esculpida no admite `round`, es su única forma de redondear. Tiene que quitar una arista viva o un rincón con un radio que se pide, sin ondas en el borde de la zona y sin comerse la forma de alrededor. Admite seguir un recorrido (`path`), y `all` para suavizar toda la pieza un poco.
- **`pinch`** marca poco. Tiene que dejar un filo suave o una costura que se vea, sin romper la malla ni dejar dientes.

Conserva la sintaxis que ya hay: los campos nuevos son opcionales y los diseños de `examples/forgedown/` siguen saliendo. Si cambias lo que hace un valor por defecto, dilo.

**Mide, no lo digas a ojo.** No tienes ojos: compruébalo con cifras. Sirven la curvatura a lo largo de una sección que cruza la arista, el radio que queda frente al pedido, cuánto se mueve la superficie fuera de la zona (debe ser casi nada), la ondulación en el borde (cambios de signo de la segunda diferencia) y el volumen.

Hecho cuando: en un cubo de 40 mm, `smooth` con radio 4 mm deja una arista con radio de 3,4 a 4,6 mm en su parte media y sin ondas de más de 0,03 mm en el borde; en dos bolas unidas sin `soft`, el rincón queda redondeado; `pinch` sobre una bola deja una cresta de al menos el 70 % de lo pedido; el gato tarda como mucho un 30 % más con un `smooth`; y todas las mallas salen cerradas también en su versión rápida (`quick`).

Actualiza `lenguaje.md` y la hoja de ruta. Si hay que tocar `helping.py`, di en el informe qué línea cambiar: ahora la edita otra persona.
