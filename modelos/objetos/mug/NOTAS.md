# Taza de cerámica con café — Notas

- **Hora de inicio / fin**: 17:44:25 – 17:45:27
- **Medidas**: diámetro 84 mm, alto 95 mm, pared 4 mm, ancho con asa 117,6 mm (`[-42, -42, 0]` a `[75.6, 42, 95]` mm), nivel de café a 78 mm.
- **Resultado**: `ver-componente.mjs` -> **CUMPLE** (7936 triángulos, 3 mallas, 365 kB). `biblioteca.py` -> **126 kB** (7936 → 7936 caras). Masa corregida a **0.42 kg** en `receta.json`.

## Vueltas
1. **Vuelta 1**: cuerpo y base piedra en `LatheGeometry` con labio redondeado, aro inferior apoyado en `z = 0`, asa ergonómica ensanchada en sección ovalada hacia `+X` y café con menisco y anillo de crema. Defectos detectados: costura vertical de normales en el frente de la revolución, estiramiento radial de las motas en el centro de la base piedra y pequeña arista en el arranque del asa.
2. **Vuelta 2**: promediado de normales en la costura `0..2π`, mapeo UV planar en el fondo de la base piedra, sección del asa suavizada con ensanchamiento continuo y textura cerámica 512×256 con motas más finas. Costura y estiramiento eliminados.

## Qué quedó flojo
- La unión del asa al cuerpo penetra limpiamente dentro de la pared (sin invadir el interior) en lugar de hacer una fusión booleana con filete tangente real en el contorno, lo que deja una línea de intersección nítida muy cerca.
