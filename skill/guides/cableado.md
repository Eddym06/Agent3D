# Cables, mangueras y tubos

**Cuándo:** hay que saber por dónde va un cable, cuánto cortar, si cabe o si una parte móvil lo estira. **No** hay conexiones eléctricas, señales ni circuitos: solo el recorrido físico.

## Pasos
1. Pide el diámetro y el radio mínimo de curvatura del fabricante. Sin él se supone (4 diámetros en cables, 6 en mangueras) y queda como `assumed_radius`: dilo.
2. `cables(do="create")` con puntos pegados a las piezas. `face` pone el punto en el centro de una cara; `at`, en un sitio del mundo sobre la pieza. Añade un punto separado unos milímetros a la salida de cada cara: con solo los dos extremos, la curva se mete en las piezas.
3. `clamp: true` en una abrazadera, sobre todo a cada lado de una junta: decide qué tramo se estira.
4. `cables(do="check")` y corrige con `cables(do="add_point")` o `cables(do="set_point")`.
5. **Con una pieza que se desliza o gira:** dos puntos en cada una de las dos piezas y la vuelta libre entre ellas, sin puntos intermedios pegados a la fija. Deja el lazo en un lado despejado y prueba con más `slack`.
6. `cables(do="set_step")` lo pone en un paso de armado.

## Errores comunes
- **Contar `length_mm` como medida de corte:** es `cut_mm`, que incluye la holgura.
- **Holgura escasa con piezas móviles:** `slack` debe ser igual o mayor que `slack_needed`.
- **Inventar la referencia del cable** en `spec`.

## Comprobar
`cables(do="check")` sin avisos, y `agent_look` con la junta en los dos extremos de su recorrido. Con `source: "server"` los cables no se dibujan: fíate de `cables(do="check")`. Que no haya avisos no garantiza que el cable aguante el uso.
