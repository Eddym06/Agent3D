# Hoja de ruta

**Hecho (24-12-2026):** medidas con unidad y margen, fórmulas, caras con nombre, 10 formas, 18 operaciones, componentes, reglas `must`, partir de un STEP y prueba de márgenes.
**Hecho (24-12-2026):** recorridos: `tube` (tubo o barra, con hueco), `sweep` (un contorno que sigue el recorrido) y `coil` (muelle). 13 formas. Tres muestras: un asa, un codo de tubo hueco y un muelle.
**Hecho (24-12-2026):** dibujo plano: `rect`, `circle`, `polygon`, `capsule`, `trace`, `svg` y `dxf`; `join`, `minus`, `common`, `fillet` y `offset`; se usan en `add`, `cut`, `keep`, `revolve` y `sweep`. Cada tramo del borde da una cara con nombre. Muestra nueva: una placa de silueta libre con dos huecos (`placa_libre.forge`).
**Hecho (24-12-2026):** engranajes: `gear` (rueda recta de evolvente con módulo, dientes, ancho, ángulo de presión, holgura, desplazamiento de perfil y agujero; corona interior con `internal` y `outer`; cremallera con `rack` y `back`) y `axis_distance`. Cada flanco es una curva a menos de 0,002 mm de la evolvente (medido); el socavado y la punta se niegan diciendo el `shift` o los dientes que hacen falta. Dos ruedas de 20 y 40 dientes no se cortan en 8 posiciones de giro a su distancia; una corona de 48 y un piñón de 36 tampoco; la cremallera rueda con un piñón de 20. Muestra nueva: `engranaje.forge`. Es geometría para prototipos: no se comprueba ninguna norma.
**Hecho (24-12-2026):** conjuntos: bloque `assembly` con medidas comunes, piezas (`piece`), colocación respecto a una cara o un eje de otra pieza (`place`), uniones `fixed`, `revolute` y `slider` con su eje y topes (`joint`) y encajes entre eje y agujero con holgura explícita (`fit`). El motor niega piezas que se cortan, encajes con otra holgura o mal alineados y uniones imposibles; devuelve las piezas colocadas, sus uniones y encajes como datos con `engine.make_assembly`. Dos muestras nuevas: una bisagra de tres piezas (`bisagra_tres.forge`) y un eje con dos soportes (`eje_soportes.forge`); al cambiar el diámetro común se rehacen el eje y sus agujeros y los encajes siguen en su holgura.

**Hecho (24-12-2026):** chapa: `sheet` (base plana de grosor constante y factor K, por defecto 0,4), `bend` (pestaña en un canto con ángulo, largo recto y radio interior), `relief` (alivio redondo en una esquina antes de doblar) y `unfold` (desplegado como dato: contorno exacto con rectas y arcos, líneas de pliegue, ángulos y allowance). Los agujeros valen antes o después de doblar. El volumen y el área del desplegado coinciden con la cuenta a mano en un ángulo, una caja abierta y una caja con cuatro alivios; el grosor medido en la base y en las cuatro paredes es el mismo; el desplegado avisa de que es un borrador. Se niegan pestaña corta, pestañas que chocan, grosor distinto, alivio que no cabe o después de doblar y K fuera de rango. Dos muestras nuevas: `chapa_angulo.forge` y `caja_chapa.forge`.

**Editor (24-12-2026):** panel «Diseño» en Modelo. Barras para las medidas con la pieza cambiando a la vez, reglas, pasos que iluminan sus caras y, en la vista avanzada, el texto. Una medida se ve en 140 ms de mediana en los 21 diseños de muestra; el 15 % de las veces pasa de 300 ms (las peores, `placa_texto`, `caja` y algún caso de `tolva`, 0,9 s).

## Lo siguiente, en orden
| | Qué | Se da por bueno si |
|---|---|---|
| 2 | **Transiciones entre varios contornos** y recorridos que no son una línea: curvas de Bézier o por puntos de paso | Un codo que se estrecha y un asa de sección variable |
| 3 | **Biblioteca** de componentes: bisagras, cajas, soportes de motor, encajes a presión | Se usan sin copiarlos en cada diseño |
| 4 | Más reglas `must`: pared mínima, resistencia y choques, con los cálculos que Agent3D ya tiene | Un borrador se dice borrador |
| 5 | Superficies libres y texturas; engranaje helicoidal | Las pide una pieza real |
| 6 | **Datos de fuera**: pasar el texto de un SVG o DXF al diseño por `forge.create`/`forge.edit` sin que quede pegado en su texto | Un DXF grande se cambia sin tocar el diseño |

## Qué le falta frente a Partdown
Contornos con restricciones, superficies, esculpido y texturas. **Hoy ForgeDown es más corto.** Lo que tiene de más es estar unido a la física, la resistencia y la fabricación de Agent3D, y probar sus propios márgenes.

## Dudas abiertas
- Piezas grandes: lo probado llega a unas decenas de pasos.
- Engranajes: el tiempo crece con los dientes, casi todo al comprobar el sólido cara por cara. Una rueda no sabe con qué engrana: el socavado se niega en la rueda sola, pero el choque de puntas de un par (un piñón de pocos dientes con una corona interior) lo tiene que ver quien lo coloca.
- El engranaje es de dientes rectos: no hay helicoidal. Tampoco lleva chavetero, radio de acuerdo en el fondo del diente (es una recta radial desde el círculo base) ni rebaje en la punta.
- Una corona interior no lleva desplazamiento de perfil (`shift` se niega) ni agujero (`bore`); su diente es el hueco de una rueda recta del mismo número de dientes.
- `thread` tarda más de un segundo por rosca, y un muelle de muchas vueltas otro tanto.
- Un muelle es una superficie de spline: al sumarlo o restarlo de una pieza pequeña, el volumen que da OpenCascade sin precisión se va un 3 % y `combine` lo rechaza. Ahí se mide con precisión (`body.volume`); si vuelve a pasar, es que el núcleo geométrico no da más.
- El recorrido es una línea de puntos: no hay curvas dadas por su centro y radio, y un quiebro sin `bend` se niega en vez de hacerse vivo.
- Al mover una medida de un conjunto en el editor solo se ve cambiar la pieza elegida; las demás se ponen al día al soltar.
- Las medidas (`param`) declaradas dentro de una `piece` no salen en el editor ni en `params`: se cambian en el texto. Las que importan van arriba.
- El conjunto comprueba que las piezas no se cortan en su posición de montaje; no recorre los topes de sus uniones para buscar choques en todo el movimiento.
- Un DXF o SVG entra como texto: el diseño aguanta 60 000 caracteres y un DXF con muchas entidades puede pasar. Se pasa como valor de un `param`; `with_params` lo escribe en el diseño. Haría falta pasar datos de fuera sin escribirlos en el diseño.
- Chapa: las pestañas solo se doblan en los cuatro cantos de la base (una por canto), no sobre otra pestaña; el desplegado lleva los agujeros y recortes de la base y de las pestañas, pero un corte sobre el propio pliegue no: se avisa y sale en `cut_bends`; los avellanados se dan a medio grosor; el alivio se corta antes de doblar. El factor K es un borrador: depende del material y de la plegadora.
- Un redondeo de 2D sobre un contorno con esquinas ya redondeadas sigue la tangente y redondea el borde entero, igual que `round` en 3D.
- El offset de 2D redondea con arcos las esquinas de fuera y deja rectos los rincones. Hacia dentro se niega si lo come todo o si desaparece un paso estrecho entre dos partes; si parte la figura en dos trozos, al levantar la pieza se niega como dos trozos sueltos.
