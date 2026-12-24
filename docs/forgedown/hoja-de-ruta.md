# Hoja de ruta

**Hecho (24-12-2026):** medidas con unidad y margen, fórmulas, caras con nombre, 10 formas, 18 operaciones, componentes, reglas `must`, partir de un STEP y prueba de márgenes.
**Hecho (24-12-2026):** recorridos: `tube` (tubo o barra, con hueco), `sweep` (un contorno que sigue el recorrido) y `coil` (muelle). 13 formas. Tres muestras: un asa, un codo de tubo hueco y un muelle.
**Hecho (24-12-2026):** dibujo plano: `rect`, `circle`, `polygon`, `capsule`, `trace`, `svg` y `dxf`; `join`, `minus`, `common`, `fillet` y `offset`; se usan en `add`, `cut`, `keep`, `revolve` y `sweep`. Cada tramo del borde da una cara con nombre. Muestra nueva: una placa de silueta libre con dos huecos (`placa_libre.forge`).
**Hecho (24-12-2026):** engranajes: `gear` (rueda recta de evolvente con módulo, dientes, ancho, ángulo de presión, holgura, desplazamiento de perfil y agujero; corona interior con `internal` y `outer`; cremallera con `rack` y `back`) y `axis_distance`. El flanco se aproxima con tramos rectos a menos de 0,005 mm (medido); el socavado y la punta se niegan diciendo el `shift` o los dientes que hacen falta. Dos ruedas de 20 y 40 dientes no se cortan en 8 posiciones de giro a su distancia; una corona de 48 y un piñón de 36 tampoco; la cremallera rueda con un piñón de 20. Muestra nueva: `engranaje.forge`. Es geometría para prototipos: no se comprueba ninguna norma.

**Editor (24-12-2026):** panel «Diseño» en Modelo. Barras para las medidas con la pieza cambiando a la vez, reglas, pasos que iluminan sus caras y, en la vista avanzada, el texto. Una medida se ve en 140 ms de mediana en los 21 diseños de muestra; el 15 % de las veces pasa de 300 ms (las peores, `placa_texto`, `caja` y algún caso de `tolva`, 0,9 s).

## Lo siguiente, en orden
| | Qué | Se da por bueno si |
|---|---|---|
| 2 | **Transiciones entre varios contornos** y recorridos que no son una línea: curvas de Bézier o por puntos de paso | Un codo que se estrecha y un asa de sección variable |
| 3 | **Conjuntos** (`assembly`): varias piezas con medidas compartidas y sus juntas | Cambiar un eje cambia su agujero, y el mecanismo sigue moviéndose |
| 4 | **Biblioteca** de componentes: bisagras, cajas, soportes de motor, encajes a presión | Se usan sin copiarlos en cada diseño |
| 5 | Más reglas `must`: pared mínima, resistencia y choques, con los cálculos que Agent3D ya tiene | Un borrador se dice borrador |
| 6 | Chapa, superficies libres y texturas; engranaje helicoidal | Las pide una pieza real |
| 7 | **Datos de fuera**: pasar el texto de un SVG o DXF al diseño por `forge.create`/`forge.edit` sin que quede pegado en su texto | Un DXF grande se cambia sin tocar el diseño |

## Qué le falta frente a Partdown
Contornos con restricciones, chapa, superficies, esculpido, texturas y conjuntos. **Hoy ForgeDown es más corto.** Lo que tiene de más es estar unido a la física, la resistencia y la fabricación de Agent3D, y probar sus propios márgenes.

## Dudas abiertas
- Piezas grandes: lo probado llega a unas decenas de pasos.
- Engranajes: 20 dientes tardan medio segundo y 100 unos dos segundos y medio, casi todo en el núcleo al comprobar el sólido (un análisis por cada una de las caras). Una rueda no sabe con qué engrana: el socavado se niega en la rueda sola, pero el choque de puntas de un par (un piñón de pocos dientes con una corona interior) lo tiene que ver quien lo coloca.
- El engranaje es de dientes rectos: no hay helicoidal. Tampoco lleva chavetero, radio de acuerdo en el fondo del diente (es una recta radial desde el círculo base) ni rebaje en la punta.
- Una corona interior no lleva desplazamiento de perfil (`shift` se niega) ni agujero (`bore`); su diente es el hueco de una rueda recta del mismo número de dientes.
- `thread` tarda más de un segundo por rosca, y un muelle de muchas vueltas otro tanto.
- Un muelle es una superficie de spline: al sumarlo o restarlo de una pieza pequeña, el volumen que da OpenCascade sin precisión se va un 3 % y `combine` lo rechaza. Ahí se mide con precisión (`body.volume`); si vuelve a pasar, es que el núcleo geométrico no da más.
- El recorrido es una línea de puntos: no hay curvas dadas por su centro y radio, y un quiebro sin `bend` se niega en vez de hacerse vivo.
- Un diseño por pieza: los conjuntos necesitan decidir quién manda si dos piezas piden medidas distintas.
- Un DXF o SVG entra como texto: el diseño aguanta 60 000 caracteres y un DXF con muchas entidades puede pasar. Se pasa como valor de un `param`; `with_params` lo escribe en el diseño. Haría falta pasar datos de fuera sin escribirlos en el diseño.
- Un redondeo de 2D sobre un contorno con esquinas ya redondeadas sigue la tangente y redondea el borde entero, igual que `round` en 3D.
- El offset de 2D redondea con arcos las esquinas de fuera y deja rectos los rincones. Hacia dentro se niega si lo come todo o si desaparece un paso estrecho entre dos partes; si parte la figura en dos trozos, al levantar la pieza se niega como dos trozos sueltos.
