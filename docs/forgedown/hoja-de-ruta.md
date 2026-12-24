# Hoja de ruta

**Hecho (24-12-2026):** medidas con unidad y margen, fórmulas, caras con nombre, 10 formas, 18 operaciones, componentes, reglas `must`, partir de un STEP y prueba de márgenes.
**Hecho (24-12-2026):** recorridos: `tube` (tubo o barra, con hueco), `sweep` (un contorno que sigue el recorrido) y `coil` (muelle). 13 formas. Tres muestras: un asa, un codo de tubo hueco y un muelle.

**Editor (24-12-2026):** panel «Diseño» en Modelo. Barras para las medidas con la pieza cambiando a la vez, reglas, pasos que iluminan sus caras y, en la vista avanzada, el texto. Una medida se ve en 140 ms de mediana en los 21 diseños de muestra; el 15 % de las veces pasa de 300 ms (las peores, `placa_texto`, `caja` y algún caso de `tolva`, 0,9 s).

## Lo siguiente, en orden
| | Qué | Se da por bueno si |
|---|---|---|
| 2 | **Contornos planos**: dibujar, unir, restar y redondear en 2D antes de levantar; importar SVG y DXF | Una placa con forma libre se describe sin calcular puntos |
| 3 | **Transiciones entre varios contornos** y recorridos que no son una línea: curvas de Bézier o por puntos de paso | Un codo que se estrecha y un asa de sección variable |
| 4 | **Conjuntos** (`assembly`): varias piezas con medidas compartidas y sus juntas | Cambiar un eje cambia su agujero, y el mecanismo sigue moviéndose |
| 5 | **Biblioteca** de componentes: bisagras, cajas, soportes de motor, encajes a presión | Se usan sin copiarlos en cada diseño |
| 6 | Más reglas `must`: pared mínima, resistencia y choques, con los cálculos que Agent3D ya tiene | Un borrador se dice borrador |
| 7 | Chapa, engranajes, superficies libres y texturas | Las pide una pieza real |

## Qué le falta frente a Partdown
Contornos planos con restricciones, chapa, engranajes, superficies, esculpido, texturas y conjuntos. **Hoy ForgeDown es más corto.** Lo que tiene de más es estar unido a la física, la resistencia y la fabricación de Agent3D, y probar sus propios márgenes.

## Dudas abiertas
- Piezas grandes: lo probado llega a unas decenas de pasos.
- `thread` tarda más de un segundo por rosca, y un muelle de muchas vueltas otro tanto.
- Un muelle es una superficie de spline: al sumarlo o restarlo de una pieza pequeña, el volumen que da OpenCascade sin precisión se va un 3 % y `combine` lo rechaza. Ahí se mide con precisión (`body.volume`); si vuelve a pasar, es que el núcleo geométrico no da más.
- El recorrido es una línea de puntos: no hay curvas dadas por su centro y radio, y un quiebro sin `bend` se niega en vez de hacerse vivo.
- Un diseño por pieza: los conjuntos necesitan decidir quién manda si dos piezas piden medidas distintas.
