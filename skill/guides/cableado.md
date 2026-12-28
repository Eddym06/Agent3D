# Cables, mangueras y tubos

**Cuándo:** hay que saber por dónde va un cable, cuánto cortar, si cabe o si una parte móvil lo estira. Con un circuito montado, `cables(do="lay_circuit")` tiende los cables de verdad de todas sus conexiones, cada uno con su color y en su paso de armado.

## Leyes
- **Un cable no atraviesa una parte sólida.** Solo pasa por un hueco o la rodea. Si no, la orden falla con `cable_through_part`.
- **Dos cables no ocupan el mismo sitio.** Van lado a lado, o comparten la punta: eso es un empalme. Si no, `cable_overlap`.
- **Por lo más discreto.** Un aparato acabado no enseña sus cables: van por dentro de la carcasa, por debajo de la placa base, pegados a las paredes y en manojo.
- **Si no hay camino discreto, créalo:** un agujero redondo junto al componente (10 mm para dos o cuatro cables con su enchufe), una ranura, un túnel o una boca en la carcasa. Nunca lo dejes colgando por fuera para ahorrarte un agujero.

## Pasos
1. Pide el diámetro y el radio mínimo de curvatura del fabricante. Sin él se supone (4 diámetros en cables, 6 en mangueras) y queda como `assumed_radius`: dilo.
2. Con un circuito, `lay_circuit` y mira el resultado con `agent_look` sin la carcasa. Lo que salga en `alone` no tiene por dónde pasar: ábrele un hueco en el diseño y repite. A mano, `cables(do="create")` con puntos pegados a las piezas. `face` pone el punto en el centro de una cara; `at`, en un sitio del mundo sobre la pieza. Añade un punto separado unos milímetros a la salida de cada cara: con solo los dos extremos, la curva se mete en las piezas.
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
