# Llevar un punto a un sitio en cualquier mecanismo

`joints.reach`: dado un punto (o una cara) de una pieza y un destino en mm, con orientación opcional, encuentra los valores de las juntas que lo llevan allí. Vale para un brazo, una lámpara, una puerta, una prensa o un mecanismo con lazos: usa `motion/kinematics.py`, con sus topes, acoples y lazos cerrados.

- Devuelve los valores, el error que queda en mm y grados, cuántas soluciones distintas encontró y por qué eligió esa (la más cercana a la posición actual). Si no llega, dice el punto más cercano que alcanza y qué tope lo impide.
- Con `path` (varios puntos) da el recorrido sin saltos de una solución a otra, o dice dónde salta.
- `avoid`: comprueba choques en la solución y en el camino con lo que ya existe. No encontrar un choque no demuestra que no lo haya: se dice.
- `preview` no cambia nada; sin él, mueve las juntas con el mismo camino que `joints.set_value`.
- Repetible: mismas entradas, misma respuesta. Un brazo de 6 ejes, en menos de 0,5 s por punto.

Comprueba contra cuentas a mano: brazo plano de dos eslabones (ley de cosenos, sus dos codos), una corredera, un cuadrilátero articulado, un punto fuera de alcance, un tope que quita una de las dos soluciones, un acople.
