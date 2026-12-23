# Escenas de uso

**Cuándo:** enseñar cómo se usa el objeto en su sitio. Para saber si funciona, [simulación](simulacion.md). Para enseñar a montarlo, [armado](armado.md).

## Pasos
1. `scenes_example` crea una de partida si el objeto se parece a algo conocido. Si responde `example_unfit`, `scenes_create`.
2. Piensa en segundos: qué se ve, qué se mueve y cuándo. Tres o cuatro acciones bastan.
3. Retoca con `scenes_put`: sustituye lo que tenga el mismo `id` y deja lo demás.
4. Escribe en `assumptions` todo lo que no salga del diseño: el paso de una rosca, el peso de lo que se apoya.
5. Lee `warnings`: dice si algo se atraviesa. `scenes_play` con `action: "seek"` y `agent_look` en los momentos clave; después `scenes_play` para enseñarla.
6. Para que un movimiento sea **simulado**, lanza `motion_simulate` y usa una acción `simulation` con su `run`.

## Demo en vivo
La forma más rápida de enseñar que algo funciona: un taller de aspecto real, física en marcha y objetos que se cogen con la mano.
1. `scenes_demo` sin parámetros la propone, la guarda y la abre. Sirve para cualquier conjunto; con una mordaza pone un taco entre las caras.
2. `scenes_demo_press` pulsa un botón y espera. Lee `meters` y, si tiraba de algo, `held` y `peak_pull_N`: son la prueba de que aguanta.
3. `motion_live_pull` coge cualquier pieza u objeto por su `id` (con `steady: true` no se balancea); `agent_look` para verlo.
4. Para cambiar objetos, botones o cifras: `scenes_demo_get`, `scenes_demo_edit` con las listas enteras y otra vez `scenes_demo`. Son datos: cada botón es una lista de pasos `drive`, `spin`, `free` o `pull`, siempre con fuerza limitada.
5. Lo que se supone (fuerza de la mano, paso de rosca) está en `assumptions`: dilo al enseñarla. El movimiento es simulado con cuerpos rígidos; el taller y la mano son dibujo.

## Errores comunes
- **Fiarse de una captura con `source: "server"`:** sin navegador abierto no salen los objetos, las manos ni la escena en pausa. Compruébala con `scenes_get` y `time`.
- **Decir que «funciona» por una acción ilustrada.** Solo lo que tiene `basis: "simulated"` sale de la física.
- **Valores de junta relativos:** son absolutos, y 0 es el montaje.
- **Colocar un objeto por su centro:** `position` es el centro de su base.
- **Mover una junta y simularla a la vez:** se rechaza.

## Comprobar
`warnings` vacío, `scenes_get` con `time` para ver dónde está todo en ese instante, y una captura en pausa. Los rótulos no salen en `agent_look`: están en `at.labels`.
