# Imprimir en 3D

**Cuándo:** preparar piezas para la impresora (banco Producir). Agent3D busca cómo imprimirlas, lamina y entrega el archivo; **no envía nada a ninguna máquina**. Quien pulsa «imprimir» es siempre una persona, delante de su impresora.

## Pasos
1. `print_prepare(do="slicer")`. Si falta OrcaSlicer, `print_prepare(do="install_slicer")` lo descarga: pide permiso. Sin él puedes orientar y revisar, pero no elegir perfil ni laminar.
2. Pregunta impresora y material si no constan. `print_prepare(do="profiles")` da los nombres exactos. Se guardan en el proyecto (`print_prepare(do="setup")`) y este PC recuerda la última: si sale `printer_remembered`, confírmala.
3. `print_prepare(do="parts")` dice qué va a la cama; `print_prepare(do="include")` lo cambia. Lo comprado, los tornillos y las piezas de metal empiezan fuera. Si la persona quiere una versión en plástico de una pieza de metal, inclúyela y comprueba su resistencia en ese material ([esfuerzos](esfuerzos.md)).
4. `print_make(do="explore")`: lamina varias combinaciones de postura, soportes, capa, paredes y relleno, y devuelve las tres que más valen la pena. Pon en `goal` lo que le importa al usuario y sus topes en `max_hours` y `max_grams`. Si sabes hacia dónde se tira de la pieza dilo en `pull`; si tiene un estudio de resistencia, se usa solo. No pruebes ajustes uno a uno con `print_make(do="slice")`.
5. Enseña las tres con su `why`, recomienda una y aplica la que elija con `print_make(do="choose")`. Trata antes sus avisos `high`. `shape_ideas` son cambios de forma: propónlos, no los des por hechos.
6. `print_simulator(do="simulate")` antes de entregar nada: una impresora sigue el archivo real y avisa si se sale de la cama, puede chocar, empieza un trozo en el aire, imprime un voladizo sin nada debajo (`sagging`) o pide más caudal del que da el filamento. Con `print_simulator(do="machine")` la llevas a la capa o al segundo de un aviso para enseñárselo; `agent_look` te lo deja ver a ti (en el banco `produce`).
7. Si quiere revisarlo o imprimir desde su programa, `print_prepare(do="programs")` dice cuáles tiene y `print_simulator(do="open")` abre uno con todo cargado. Pregunta antes de abrirlo. Allí pulsa él.
8. Para algo concreto que ya está decidido, `print_make(do="slice")` a mano, con `print_prepare(do="orient")` y `print_make(do="check")`. Da tiempo, gramos, soportes y placas, con qué perfil, lo grave de la revisión en `warnings` (con un `overhang` ahí no entregues el archivo: activa soportes o gira la pieza), y para qué cama (`plate`) y a qué temperatura. Si no indicas `plate` usa la que suele traer esa impresora: confirma con el usuario que es la que tiene puesta.
9. Entrega el archivo, recomienda mirar la primera capa y, si es un ajuste, imprimir antes una [probeta](ajustes.md).
10. Si te piden los STL sueltos, para otro laminador, `print_prepare(do="orient")` y luego `export(do="model", format="stl", on_bed=true)`: salen ya tumbados y apoyados. Sin `on_bed` salen como en el montaje y habría que girarlos a mano.
11. **Un mecanismo ya montado** (bisagra, cadena, rótula, pinza de una vez): `print_prepare(do="together")` con todas sus piezas, en la posición en que van a imprimirse. Mira capa a capa si se pegan, si quedaría un soporte dentro, si las juntas recorren todo y si algo se sale solo. Corrige el diseño hasta `ready`, y lamina con `supports=false`. Para diseñarlo: 0,35-0,45 mm de hueco a los lados, dos capas de aire en vertical, todo apoyado en la cama o a 45° y ejes en forma de cono en vez de cilindro. `biblioteca.bisagra_impresa` es un ejemplo que funciona. Recomienda imprimir antes un trozo pequeño.

## Ventilador y cabina
- `fan` es el % fijo del ventilador de capa y `fan_bridges`, el de puentes y voladizos; -1 vuelve al perfil. En ABS y ASA, `fan: 0`. Los perfiles genéricos de ASA y ABS lo llevan encendido: `cooling.warnings` lo avisa leyendo el G-code.
- El matiz: algunos fabricantes admiten poco ventilador en ABS y ASA para puentes y piezas diminutas. Prueba primero sin él.
- ABS, ASA, PC y nailon en impresora cerrada: 55-60 °C de cabina. Por debajo se curvan mucho más.
- `chamber` son los °C de la cabina y solo vale si `enclosure` = `heated` (`print_prepare(do="profiles")`). Una caja `closed` se templa sola: puerta cerrada y esperar.
- Para la deformación usa la temperatura que marque el sensor (`air`). Sin ella se supone una y `air_from` dice cuál y por qué: cuéntalo.
- Más ventilador curva más el ABS y el ASA, pero **no hay medidas publicadas de cuánto**: no des una cifra.
- Los plásticos con fibra piden boquilla endurecida; los nailons, secarlos. Su resistencia en el catálogo ya es la de húmedo donde la hoja la trae.

## Errores comunes
- **Decir que una pieza aguanta** por su `strength`: es un índice de 0 a 100 que solo compara esas opciones entre sí. Para cargas, [esfuerzos](esfuerzos.md).
- **`within_limits` = false:** ninguna cabe en el tope. Dilo y ofrece la que menos se pasa, menos piezas o un tope mayor.
- **Dar la impresión por buena** porque la simulación salió limpia: no mira temperatura, adherencia ni vibraciones. Los choques se calculan con las medidas del perfil, y las de `machine.assumed` son supuestas.
- **`options_stale`:** las piezas cambiaron; repite la búsqueda.
- **`settings_included` = false:** en ese programa solo entran las piezas; allí hay que elegir impresora, filamento y calidad.
- **Laminar con el perfil de otra impresora** porque se parece.
- **Laminar para otra cama:** cambia la temperatura y la pieza se despega, o se pega de más. No todos los filamentos sirven en todas (`plate_unsupported`).
- **`too_big`:** otra orientación, otra impresora o dividir la pieza en el CAD.
- **Dar por resistente una pieza** porque la revisión salió limpia: esa revisión no mira resistencia.
- **Arrancar, calentar o mover una máquina real**, aunque otra herramienta tuya lo permita, sin que la persona lo confirme en ese momento.

## Comprobar
Ningún aviso `high` sin explicar, y tiempo y gramos razonables para el tamaño. Di siempre impresora, perfil, filamento y cama, y qué es estimado.
