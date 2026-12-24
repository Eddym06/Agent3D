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
Una orden por línea; dentro de paréntesis o corchetes puede seguir en la siguiente. `//` empieza un comentario. Los nombres admiten tildes y no se repiten. Todo se define antes de usarse. Un texto va entre comillas dobles; dentro valen `\n`, `\"` y `\\` (y un texto puede ocupar varias líneas).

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

## Dibujo plano
Un paso que empieza por una de las operaciones de dibujo no cambia la pieza: crea un **dibujo plano** en z=0 que después se usa.
Sigue siendo `nombre = operación términos`.

```
  cuerpo   = rect [100, 60] mm r 6 mm
  oreja    = circle d 30 mm at [50, 0] mm
  forma    = join cuerpo oreja
  alivio   = capsule length 24 mm width 8 mm at [-25, 0] mm
  taladro  = circle d 10 mm at [10, 0] mm
  huecos   = join alivio taladro
  plantilla = minus forma huecos
  placa    = add plantilla h 5 mm at [0, 0, 0]
```

| Operación | Qué hace |
|---|---|
| `rect [ancho, alto] mm` | Rectángulo centrado. Con `r` redondea sus cuatro esquinas |
| `circle d 20 mm` | Círculo |
| `polygon sides 6 across 20 mm` | Polígono regular, por la medida entre caras opuestas |
| `capsule length 30 mm width 8 mm` | Ranura de puntas redondas; `length` es el largo total |
| `trace [[x, y], …] mm` | Trazado de rectas y arcos: un tercer valor en un punto redondea esa esquina, como en `profile`. Se cierra solo |
| `svg "M … Z"` | Contorno de un trazado SVG: el texto de su atributo `d` (M, L, H, V, C, Q, A y Z), o un SVG entero con sus `path`, `rect`, `circle`, `ellipse`, `polygon`, `polyline` y `line`. Una medida sin unidad es 1 mm y las que la llevan (`20mm`, `1in`) se respetan. Se ve como en pantalla: la y de un SVG va hacia abajo, así que el dibujo queda por debajo de su origen |
| `dxf contenido` | Contorno de un DXF de texto: LINE, ARC, CIRCLE, LWPOLYLINE, POLYLINE, ELLIPSE y SPLINE. Si el archivo dice su unidad (pulgadas, cm…) se pasa a mm y se dice; si no, son mm. Las splines se aproximan a 0,02 mm y se dice; las demás entidades de curva (INSERT, HATCH…) se niegan |
| `join a b` · `minus a b` · `common a b` | Unir, restar y dejar lo común |
| `fillet a 4 mm` | Redondea las esquinas de fuera; con `concave`, las de dentro (huecos y rincones) |
| `offset a by 2 mm` | Aparta el borde: positivo hacia fuera (redondea las esquinas de fuera con arcos del radio), negativo hacia dentro |

Todas llevan `at [x, y]` y `turn`. Si `at` es una lista de puntos, se repiten y se unen; entonces sus nombres llevan el número de copia, como `agujeros[1].side[0]`. En `svg` y `dxf`, un contorno dentro de otro es su hueco; dos contornos que se tocan o se superponen se niegan.
El dibujo se coloca después donde se use: en `add`, `cut` y `keep` con `h` (sin `h`, un corte o un `keep` atraviesan de lado a lado), en `revolve` como el contorno que gira (`x` es el radio e `y` el alto) y en `sweep` como la sección que sigue el recorrido.

**Nombres del borde.** Cada tramo del borde lleva nombre desde que nace: `base.side[0]`, `base.corner[0]` en los arcos. Al combinar, un tramo que sigue por el mismo sitio conserva el nombre (aunque se parta en dos o se una a otro); si hay duda, lo pierde y toma uno nuevo del paso que lo crea. Al levantar el dibujo, **cada tramo da una cara** con ese nombre: `placa.base.side[0]`, `placa.cuerpo.corner[1]`, `placa.taladro.side[0]`; además tiene las seis direcciones (`top`, `bottom`, `left`…) y `sides`.

**Texto SVG y DXF.** El lenguaje no lee archivos. El texto va dentro del diseño, en un texto entre comillas, o en un `param` de texto al que se lo pasa quien llama (y que se cambia con `params` al editar). En un texto valen `\n`, `\"` y `\\`, y puede ocupar varias líneas si se pega tal cual. El valor de partida del `param` tiene que dar un contorno válido. Un diseño admite 60 000 caracteres: un DXF mayor se pasa al calcularlo como valor del `param`, sin escribirlo en el diseño.

Se niegan: un contorno abierto, uno que se cruza o se toca consigo mismo, dos contornos que se superponen, una resta o una común que quedan vacías, un redondeo o un desplazamiento que no cabe, y un radio negativo en `revolve`.

## Engranajes

`gear` es una rueda recta de perfil de evolvente: `module` (módulo), `teeth` (dientes), `h` (ancho), `pressure` (ángulo de presión, 20° por defecto), `gap` (holgura entre dientes), `shift` (desplazamiento de perfil, en módulos) y `bore` (agujero del eje).

```
rueda = add gear module 2 mm teeth 20 h 8 mm bore 6 mm gap 0.1 mm at [0, 0, 0]
```

| Cuenta | Vale |
|---|---|
| Diámetro de paso | `module × teeth` |
| Diámetro exterior | `module × (teeth + 2 + 2·shift)` |
| Diámetro de fondo | `module × (teeth − 2.5 + 2·shift)` |
| Grosor del diente en el círculo de paso | `module·π/2 + 2·module·shift·tan(pressure) − gap` |

Los dientes son evolventes de verdad: cada flanco es la evolvente del círculo base (`radio de paso × cos(pressure)`) y se dibuja con una sola curva que se aparta de ella **menos de 0,002 mm**; la punta y el fondo son arcos exactos. Por debajo del círculo base el flanco baja en recta hasta el fondo. `gap` estrecha cada diente en el círculo de paso: dos ruedas con la misma holgura dejan entre sus dientes el doble.

Con pocos dientes el diente quedaría socavado y se niega: dice el `shift` mínimo (`1 − teeth·sen²(pressure)/2`) y los dientes que hacen falta (18 a 20° sin desplazamiento). También se niegan un diente que acaba en punta antes de su altura, unos dientes que se tocan en el fondo, un agujero que llega al fondo del diente y una holgura que se come el diente.

`internal` hace una corona interior: los dientes miran al centro, la punta queda a `module × (teeth/2 − 1)` y el fondo a `module × (teeth/2 + 1.25)`. Necesita `outer`, su diámetro de fuera, y no lleva `shift`, `bore` ni `back`. La punta ha de quedar fuera del círculo base: con 20° hacen falta 34 dientes. Engrana con un piñón a `module × (teeth − teeth_piñón) / 2`, girando los dos hacia el mismo lado; `ring_pinion(teeth)` dice con cuántos dientes como mínimo gira un piñón dentro: 24 en una corona de 40, 21 en una de 60 y 19 en una de 100, a 20°. Con dos o tres menos el roce es de centésimas de milímetro y lo absorbe un `gap` normal.

`rack` hace una cremallera: la línea de paso es el eje X, los dientes miran a +Y y el cuerpo baja hacia −Y. Mide de largo `teeth × π·module` y `back` es lo que baja el cuerpo bajo el fondo de los dientes (sin él, dos módulos). Sus flancos son rectos, inclinados `pressure` respecto de la normal a la línea de paso: no hay aproximación.

Sus caras: `start` y `end` son las dos planas, `sides` los flancos y las puntas, `bore` la pared del agujero y `outer` la de fuera de una corona.

`axis_distance(module, dientes1, dientes2 [, shift1, shift2 [, pressure]])` da la distancia entre los ejes de dos ruedas exteriores que engranan: `module·(z1 + z2)/2` sin desplazamiento y, con él, `inv(αw) = inv(α) + 2·tan(α)·(x1 + x2)/(z1 + z2)` y `a = a0·cos(α)/cos(αw)`. Se niega si las puntas tocarían el fondo de la otra rueda o si no hay ángulo de trabajo.

Es geometría para prototipos: no se comprueba ninguna norma (ISO, DIN…) ni la resistencia, la carga o el desgaste del diente.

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
