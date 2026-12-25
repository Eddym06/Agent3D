# Escenas de uso

**Cuándo:** enseñar cómo se usa el objeto en su sitio. Para saber si funciona, [simulación](simulacion.md). Para enseñar a montarlo, [armado](armado.md).

## Pasos
1. `scenes(do="example")` crea una de partida si el objeto se parece a algo conocido. Si responde `example_unfit`, `scenes(do="create")`.
2. Piensa en segundos: qué se ve, qué se mueve y cuándo. Tres o cuatro acciones bastan.
3. Retoca con `scenes(do="put")`: sustituye lo que tenga el mismo `id` y deja lo demás.
4. Escribe en `assumptions` todo lo que no salga del diseño: el paso de una rosca, el peso de lo que se apoya.
5. Lee `warnings`: dice si algo se atraviesa. `scenes(do="play")` con `action: "seek"` y `agent_look` en los momentos clave; después `scenes(do="play")` para enseñarla.
6. Para que un movimiento sea **simulado**, lanza `motion_simulate` y usa una acción `simulation` con su `run`.

## Demo en vivo
La forma más rápida de enseñar que algo funciona: un taller de aspecto real, física en marcha y objetos que se cogen con la mano.
1. `demo(do="open")` sin parámetros la propone, la guarda y la abre. Sirve para cualquier conjunto; con una mordaza pone un taco entre las caras.
2. `demo(do="press")` pulsa un botón y espera. Lee `meters` y, si tiraba de algo, `held` y `peak_pull_N`: son la prueba de que aguanta.
3. `motion_live(do="pull")` coge cualquier pieza u objeto por su `id` (con `steady: true` no se balancea); `agent_look` para verlo.
4. Para cambiar objetos, botones o cifras: `demo(do="get")`, `demo(do="edit")` con las listas enteras y otra vez `demo(do="open")`. Son datos: cada botón es una lista de pasos `drive`, `spin`, `free` o `pull`, siempre con fuerza limitada.
5. Lo que se supone (fuerza de la mano, paso de rosca) está en `assumptions`: dilo al enseñarla. El movimiento es simulado con cuerpos rígidos; el taller y la mano son dibujo.

### Dónde se pone
- `demo(do="places")` da los lugares; `demo(do="open", place="garden")` lo abre ahí. Un diseño pequeño va a la mesa y uno grande, al suelo si lo hay.
- Añadir algo: `demo(do="get", catalog=true)` y `demo(do="edit", add={"model": "laptop", "near": "work"})`. Busca hueco solo; no calcules coordenadas.
- Un lugar propio parte de otro y dice solo lo que cambia: `demo(do="save_place", id="limpio", sheet={"like": "workshop", "without": ["lamp"], "name": {"es": "Taller limpio"}})`. Mira antes una hoja entera con `demo(do="places", place="workshop")`: `loose` son los objetos sueltos, con física; `decor`, lo fijo, que no choca.

## Errores comunes
- **Fiarse de una captura con `source: "server"`:** sin navegador abierto no salen los objetos, las manos ni la escena en pausa. Compruébala con `scenes(do="get")` y `time`.
- **Decir que «funciona» por una acción ilustrada.** Solo lo que tiene `basis: "simulated"` sale de la física.
- **Valores de junta relativos:** son absolutos, y 0 es el montaje.
- **Colocar un objeto por su centro:** `position` es el centro de su base.
- **Mover una junta y simularla a la vez:** se rechaza.

## Comprobar
`warnings` vacío, `scenes(do="get")` con `time` para ver dónde está todo en ese instante, y una captura en pausa. Los rótulos no salen en `agent_look`: están en `at.labels`.
