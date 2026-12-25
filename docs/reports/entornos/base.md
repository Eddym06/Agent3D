# La base de los entornos

25-12-2026, rama `entornos-base`. Incluye el jardín de Eddym06/Agent3D#6.

**Qué hay:** una ficha por objeto, un preparador (`scripts/biblioteca.py`), una hoja de datos por lugar, un montador que no conoce ningún lugar y un colocador que vale para todos. La IA elige lugar, añade objetos y guarda lugares propios partiendo de otro.

| Taller, desde su hoja | Jardín, desde su hoja | Lugar propio: «como el taller, sin la lámpara y con un portátil» |
|---|---|---|
| ![Taller](base/taller.webp) | ![Jardín](base/jardin.webp) | ![Lugar propio](base/lugar-propio.webp) |

## Comprobado
- Misma cámara, antes y después, a 1440×900: diferencia media de 0,7 sobre 255 en el taller claro, 0,7 en el jardín claro y 0,6 en el oscuro. El taller oscuro se comparó a ojo: la resolución automática cambia la nitidez.
- Los datos que propone el jardín para la prensa son los mismos, número por número.
- Consola limpia en claro y oscuro.
- El preparador, con tres modelos, una textura y un cielo: un hidrante de 86 000 caras queda en 20 000 (3 s) y un arbusto de 156 000, en 20 000 (2 s). El portátil pasa de 2 MB a 0,6 MB.

## Sin comprobar o flojo
- No se midió la fluidez en otro equipo ni la memoria de la gráfica al entrar y salir muchas veces.
- Los originales de los objetos del taller no están guardados: sus archivos se repartieron tal como estaban, sin rehacerlos.
- Las masas de los objetos que antes solo decoraban (caja, lámpara, cepillo…) son estimadas.
- Al reducir mucho una planta puede perder hojas: hay que mirarla.
