# Fabricación: cómo se hace cada pieza

**Cuándo:** el usuario pregunta cómo se fabrica algo, qué material comprar para hacerlo, o si una forma se puede fresar, tornear, cortar o imprimir. Para el orden de montaje, [armado](armado.md); para las hojas que se imprimen, [construccion](construccion.md).

## Pasos
1. `making(do="get")`. Las piezas iguales vienen juntas. Mira `process` y `why`: con `proposal: true` es una deducción, no una decisión.
2. Si el usuario tiene otras máquinas o ideas, mira `options`: cada proceso dice si la forma sale (`fits`) y por qué. Decide con `making(do="set_process")`. Para comprar una pieza, `guide(do="assign")` con `supply: "buy"`.
3. Lee `warnings` y cuéntalos antes de seguir. Traen las caras: enséñalas con `view(do="select")`.

   | `code` | Qué significa | Qué proponer |
   |---|---|---|
   | `unreachable` | Ninguna herramienta recta llega | Partir la pieza, abrir la zona o imprimirla |
   | `sharp_corner` | Rincón interior en ángulo vivo | Un radio en el diseño, mayor que el de la fresa |
   | `deep_hole` | Más de ocho diámetros de hondo | Agujero más ancho, o entrar por los dos lados |
   | `small_hole` | Más estrecho que el grosor de la plancha | Cortarlo menor y repasarlo con broca |

4. Añade lo que el plan no puede saber: roscas, soldadura, pintura, tratamientos. `making(do="set_operations")` recibe la lista **entera**: copia la de `making(do="get")`, cambia los textos y mete pasos `hand` donde toquen. Con la lista vacía vuelve la propuesta.
5. `making(do="show")` abre el banco Fabricación y reproduce una pieza en la pantalla del usuario. Con `all=true` las hace todas y, al acabar, **las ensambla ahí mismo** con los pasos de armado: tienen que existir ([armado](armado.md)).
6. Si ya tiene el G-code de una fresadora, compruébalo de verdad con [fresadora](fresadora.md).

## Errores comunes
- **Presentar la animación como una simulación de corte.** Es ilustrada: enseña el orden y qué material se quita. No calcula fuerzas, velocidades, vibraciones ni tolerancias.
- **Dar tiempos o precios.** El plan no los conoce. No los inventes.
- **Mandar solo el paso nuevo a `making(do="set_operations")`.** Sustituye la lista completa.
- **Suponer una rosca** por el diámetro de un agujero. Pregunta.
- **Creer que `wasted_percent` es el coste.** Es la parte del bloque propuesto que acaba en viruta.

## Comprobar
`making(do="get")`: sin `proposal` en lo que el usuario ya decidió y cada aviso contado. Antes de cortar, que lo revise quien vaya a fabricarlo.
