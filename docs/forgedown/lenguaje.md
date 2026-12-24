# El lenguaje, versión 1

Especificación. Los campos de cada operación están en la [referencia](referencia.md).

## Estructura
```
forgedown 1                       // siempre la primera línea

component poste(alto: 20 mm) {    // opcional: trozos que se reutilizan
  cuerpo = add cylinder d 8 mm h alto at [0, 0, 0]
}

part "Caja" {                     // una sola por diseño
  …
}
```
Una orden por línea; dentro de paréntesis o corchetes puede seguir en la siguiente. `//` empieza un comentario. Los nombres admiten tildes y no se repiten. Todo se define antes de usarse.

## Órdenes
| Orden | Qué hace |
|---|---|
| `param x = 40 mm in 20..80 "Etiqueta"` | Medida que se puede cambiar. El margen toma su unidad |
| `param t = M4 of [M3, M4, M5]` | Medida que se elige de una lista |
| `let x = fórmula` | Valor calculado: número, punto o lista |
| `nombre = operación …` | Un paso |
| `must mass < 60 g "motivo"` | Regla. Se comprueba siempre y no impide crear la pieza |
| `material pla` · `color "#3366cc"` · `supply print` | Ficha de la pieza |

## Un paso
`nombre = operación términos… [when condición]`

Los términos van separados por espacios. Un nombre de campo toma el término siguiente; un campo de tipo *palabra suelta* no toma nada; lo demás va a los campos que admiten ir sin nombre, en orden.

```
ranura = cut slot length 20 mm width 5 mm on tapa.top at [0, 10 mm] turn 90 deg when largo > 30 mm
```

Un signo con espacio delante y sin espacio detrás empieza otro término: `by -2 mm` es un valor negativo. Dentro de paréntesis, corchetes, `param`, `let` y `must` es siempre una resta.

## Unidades
- Longitudes y ángulos llevan unidad. Un número suelto es una cantidad o una proporción.
- `[0, 10, 5] mm` da la unidad a los que no la llevan.
- Sumar o comparar magnitudes distintas es un error. Multiplicar y dividir las combina: `mm * mm` es un área.
- Un cero vale en cualquier sitio.

Por dentro todo son mm, grados, gramos y segundos.

## Sitio
Ejes de la pieza: X a la derecha, Y hacia atrás, Z arriba.

| Se escribe | Significa |
|---|---|
| `at [x, y, z]` | El centro de la base está ahí y la forma crece hacia `dir` (por defecto, arriba) |
| `on pie.top at [x, y]` | Apoyada en esa cara. Se cuenta desde el centro **con el que nació** la cara: un corte a un lado no lo mueve |
| `on xy`, `on xz`, `on yz` | Apoyada en ese plano, que mira a +Z, −Y y +X |
| `at [[…], […]]`, `row`, `grid`, `ring` | Se repite en cada punto |

De frente a la cara, `x` va a la derecha e `y` hacia arriba. En una cara horizontal, `x` es la X de la pieza. `add` sale de la cara; `cut` y `hole` entran.

## Recorridos
`tube`, `sweep` y `coil` son formas como las demás: valen en `add`, `cut` y `keep`, se colocan con `at`/`on` y nombran sus caras.

```
tubo   = add tube [[0, 0, 0], [0, 0, 40], [40, 0, 40]] mm d 10 mm hole 6 mm bend 12 mm at [0, 0, 0]
barra  = add sweep [[-4, -2], [4, -2], [4, 2], [-4, 2]] mm path [[0, 0, 0], [0, 0, 40]] mm bend 10 mm at [0, 0, 0]
muelle = add coil 20 mm pitch 4 mm turns 6.5 wire 2 mm at [0, 0, 0]
```

El recorrido son puntos `[x, y, z]` en los ejes de la forma, como el contorno de `profile`: lo que se coloca con `at` es su origen. Los quiebros se redondean con `bend`; sin él, en un `tube` vale el diámetro y en un `sweep` el doble del punto más alejado del contorno. Un corte que entra en una cara recorre los puntos hacia dentro, igual que `h` en las demás formas. Si el último punto repite el primero, el recorrido se cierra como un anillo.

Sus caras: `start` y `end` son las bocas, `sides` las de fuera, `side[0]` la pared de cada tramo del recorrido y, si hay hueco, `bore` la de dentro (el hueco no se llama `sides`). En un `coil`, `start` y `end` son los dos extremos del hilo.

Se niegan: un radio de doblado que no cabe en su tramo o que no deja sitio a la sección, un recorrido que se cruza o pasa tan cerca de sí mismo que se tocaría, y un muelle con espiras que se tocan (paso no mayor que el hilo).

## Caras
Todo paso que crea caras les pone nombre: `paso.cara`.

- `start` es la base, `end` el otro extremo, `sides` las de alrededor, `side[0]` cada una.
- `top bottom left right front back` según hacia dónde miraban **al crearse**, en los ejes de su bloque.
- En un corte son las de lo que se quita: el fondo de un hueco vertical es `bottom`.
- Las copias se numeran: `mas[2].top`. Sin número, todas.
- Lo de dentro de un componente: `caja.poste.top`.
- El nombre del paso solo vale por todas sus caras.

Una cara partida en dos sigue siendo un nombre con dos trozos. Dos caras que se funden conservan los dos nombres. Si una cara desaparece, usarla es un error que lista las que quedan. Varias se unen con `+`.

## Aristas
| | |
|---|---|
| `a.top & b.front` | Donde se tocan esas caras |
| `a & b + c & d` | Dos parejas |
| `a.sides & a.sides` | Las esquinas entre sus propios lados |
| `a.top` | Todas las de esa cara |
| `all` | Todas las de la pieza |

`convex` y `concave` dejan solo cantos o solo rincones.

## Componentes
Son trozos de diseño con sus medidas y sus propios ejes. Se usan como una operación y se colocan como una forma: `p = poste alto 30 mm on tapa.bottom at [10, 10] mm`. Solo ven sus medidas, no las de fuera. No pueden usarse a sí mismos.

## Piezas importadas
`base = import original` parte de la forma con la que llegó un STEP. Sus caras son `base.top` y las otras cinco direcciones (la más saliente), o `base.f_…` con el id de `measure.entities`. `apoyo = face near [0, 0, 12] mm` pone nombre a la que pasa por un punto. Las medidas originales no se recuperan.

## Compatibilidad
Un diseño dice su versión y siempre se lee con las reglas de esa versión. Qué se puede cambiar dentro de la 1 y qué obliga a una 2 está en [ampliar.md](ampliar.md#versiones).

## Gramática
```
diseño     = "forgedown" entero { componente } parte { componente }
componente = "component" nombre "(" [ nombre ":" fórmula { "," … } ] ")" bloque
parte      = "part" texto bloque
bloque     = "{" { orden fin-de-línea } "}"
orden      = param | let | must | ajuste | paso
param      = "param" nombre "=" fórmula [ "in" fórmula ".." fórmula | "of" lista ] [ texto ]
let        = "let" nombre "=" comparación
must       = "must" comparación [ texto ]
ajuste     = ( "material" | "color" | "supply" ) valor
paso       = nombre "=" operación { fórmula } [ "when" comparación ]
comparación= fórmula [ ( "<" | ">" | "<=" | ">=" | "==" | "!=" ) fórmula ]
fórmula    = cruce { ( "+" | "-" ) cruce }
cruce      = producto { "&" producto }
producto   = signo { ( "*" | "/" ) signo }
signo      = [ "-" ] átomo
átomo      = número [ unidad ] | texto | lista [ unidad ] | "(" comparación ")" | nombre [ "(" argumentos ")" ] { "." nombre | "[" fórmula "]" }
lista      = "[" [ fórmula { "," fórmula } ] "]"
```
