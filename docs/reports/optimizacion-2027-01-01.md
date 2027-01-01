# Comprobar más rápido: 1 de enero de 2027

Cada cambio en la caja automática obligaba a repetir todas las comprobaciones, también las de piezas que nadie había tocado. Ahora solo se mide lo que cambia, y medirlo cuesta menos.

Equipo: contenedor Linux de 4 núcleos, sin tarjeta gráfica. Proyecto: `examples/caja-automatica` (103 piezas, 36 pasos, 3 estudios de resistencia). Tiempos en segundos, una pasada;
entre pasadas varían hasta un 20 %.

| Qué | Antes | Ahora, la primera vez | Ahora, repetido |
|---|---|---|---|
| Revisar piezas, holguras y choques (`verify.run`) | 39,5 | 17,4 | 0,1 |
| Recorrer las juntas de tope a tope | 22,8 | 9,4 | 1,5 |
| Comprobar el montaje, 36 pasos | 13,3 | 8,8 | 2,4 |
| Resistencia y pandeo, 3 estudios | 321 | 189 | 3,3 |
| **Prueba final entera (`checks.final`)** | **359** | **227** | **2,7** |

«Repetido» es cerrar Agent3D, abrirlo otra vez y pedir lo mismo. Tras mover una tapa, la prueba final entera tarda **5,6 s**: solo se miden otra vez sus parejas,
sus recorridos y sus pasos. Si cambia la forma de una pieza con estudio de resistencia, ese estudio sí se calcula de nuevo entero.

## Qué se hizo

- **Recordar lo calculado** (`core/remember.py`, archivo `cache/calculos.db`, 512 MB como mucho; se tira lo que lleva más tiempo sin usarse). Cada pareja de piezas, cada pared, cada recorrido, cada malla y
  cada cálculo se guardan por la huella de todo aquello de lo que dependen: forma exacta, sitio, límites y el propio código. Un cambio en cualquiera da otra huella y se calcula de nuevo.
- **Descartar antes de medir.** Las cajas de las piezas en todas las posiciones se comparan de una vez; antes, una a una (638 000 llamadas en el montaje). En las holguras, cada rayo mira solo los triángulos que puede tocar.
- **Hilos que no estorban.** OpenBLAS deja sus hilos girando en vacío al acabar cada cuenta, y les quitaban núcleos a los del cálculo de resistencia. Dormidos (`OPENBLAS_THREAD_TIMEOUT`), resolver pasa de 28,8 a 13,2 s
  en un estudio y de 33 a 17 s en otro. En Windows esos hilos ya esperan de otra forma: allí no se ha medido.
- El pandeo resolvía otra vez el caso lineal que la resistencia acababa de resolver. Ya no.

## Un fallo que apareció midiendo

El CalculiX 2.21 que traen Debian y Ubuntu, con 3 hilos o más, da **factores de pandeo falsos y distintos cada vez**: 1,5, 5,6 o 78 en una pieza cuyo factor es 122. Con 1 y 2 hilos da siempre 122. El que descarga Agent3D
(2.24) acertó con 1, 2, 3, 4 y 8 hilos. Agent3D prefiere el suyo, pero si no está usa el del sistema: ahora ese va siempre con un hilo. La resistencia y las vibraciones salen iguales con cualquier número de hilos.

## Cómo se comprobó

- Resultados completos del código anterior contra los del nuevo, dato a dato, en la caja automática y en la prensa: **0 diferencias** en piezas, holguras, choques, recorridos, montaje e impresión, tanto al calcular como al repetir.
- Resistencia: repetir da lo mismo, dato a dato. Entre dos cálculos desde cero hay diferencias pequeñas (en el tercer estudio, factor 5,82 o 5,87), y **ya las había**: Gmsh no hace dos veces la misma malla, de unos
  101 600 nodos, y cambian una decena. Con la misma malla, el código anterior y el nuevo dan la misma flecha en todas las cifras escritas. Como la malla ahora se guarda, al repetir ya no baila.
- `tests/core/test_remember.py`: igual en frío, repetido y sin memoria; tras mover una pieza solo se miden sus parejas y lo mezclado coincide con medirlo todo; otra tolerancia, otro sitio, otro límite o una última cifra distinta
  no reutilizan nada; un error no se guarda; un archivo roto se ignora; un cambio en el programa lo olvida todo.

## Lo que se probó y se dejó

- Precisión simple en la parte aproximada del cálculo de resistencia: ganaba menos de un 10 % y en un caso pedía más vueltas.
- Gmsh malla la superficie hasta 6 veces para ajustar el tamaño antes de llenar la pieza: 14 s de los 34 de un estudio. Acortarlo cambiaría las mallas y los resultados; con la malla guardada solo se paga la primera vez.
- No se tocó ninguna tolerancia. No se ha medido en Windows.
