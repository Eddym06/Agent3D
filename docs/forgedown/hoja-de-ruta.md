# Hoja de ruta

**Hecho (24-12-2026):** medidas con unidad y margen, fórmulas, caras con nombre, 10 formas, 18 operaciones, componentes, reglas `must`, partir de un STEP y prueba de márgenes.

## Lo siguiente, en orden
| | Qué | Se da por bueno si |
|---|---|---|
| 1 | **Editor**: deslizadores para las medidas, lista de pasos que ilumina sus caras, y el texto en la vista avanzada | Mover una medida de una pieza normal se ve en menos de 300 ms |
| 2 | **Contornos planos**: dibujar, unir, restar y redondear en 2D antes de levantar; importar SVG y DXF | Una placa con forma libre se describe sin calcular puntos |
| 3 | **Recorridos**: tubos y barridos, transiciones entre varios contornos | Un asa, un muelle y un codo |
| 4 | **Conjuntos** (`assembly`): varias piezas con medidas compartidas y sus juntas | Cambiar un eje cambia su agujero, y el mecanismo sigue moviéndose |
| 5 | **Biblioteca** de componentes: bisagras, cajas, soportes de motor, encajes a presión | Se usan sin copiarlos en cada diseño |
| 6 | Más reglas `must`: pared mínima, resistencia y choques, con los cálculos que Agent3D ya tiene | Un borrador se dice borrador |
| 7 | Chapa, engranajes, superficies libres y texturas | Las pide una pieza real |

## Qué le falta frente a Partdown
Contornos planos con restricciones, barridos, chapa, engranajes, superficies, esculpido, texturas y conjuntos. **Hoy ForgeDown es más corto.** Lo que tiene de más es estar unido a la física, la resistencia y la fabricación de Agent3D, y probar sus propios márgenes.

## Dudas abiertas
- Piezas grandes: lo probado llega a unas decenas de pasos.
- `thread` tarda más de un segundo por rosca.
- Un diseño por pieza: los conjuntos necesitan decidir quién manda si dos piezas piden medidas distintas.
