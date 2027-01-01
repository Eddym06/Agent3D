# El lenguaje, versión 1

Especificación. Los campos de cada operación están en la [referencia](referencia.md).

## Estructura
```
forgedown 1                       // siempre la primera línea

component poste(alto: 20 mm) {    // opcional: trozos que se reutilizan
  cuerpo = add cylinder d 8 mm h alto at [0, 0, 0]
}

assembly pinza "Pinza" {          // opcional: subconjunto con medidas de entrada
  param largo = 24 mm
  …
}

part "Caja" {                     // una pieza, o un assembly de varias
  …
}
```
Un diseño lleva **una `part` o un `assembly` principal**, no las dos cosas. Puede declarar además componentes y subconjuntos con nombre antes, fuera del principal. Una orden por línea; dentro de paréntesis o corchetes puede seguir en la siguiente. `//` empieza un comentario. Los nombres admiten tildes y no se repiten. Todo se define antes de usarse. Un texto va entre comillas dobles; dentro valen `\n`, `\"` y `\\` (y un texto puede ocupar varias líneas).

## Órdenes
| Orden | Qué hace |
|---|---|
| `param x = 40 mm in 20..80 "Etiqueta"` | Medida que se puede cambiar. El margen toma su unidad |
| `param t = M4 of [M3, M4, M5]` | Medida que se elige de una lista |
| `let x = fórmula` | Valor calculado: número, punto o lista |
| `nombre = operación …` | Un paso |
| `must mass < 60 g "motivo"` | Regla. Se comprueba siempre y no impide crear la pieza |
| `material pla` · `color "#3366cc"` · `supply print` | Ficha de la pieza |
| `finish matte`, `satin`, `gloss`, `mirror`, `rubber` o `translucent` | Acabado: mate, satinado, brillante, espejo, goma o translúcido. Solo cambia el aspecto. Sin él, el del material |

## Un paso
`nombre = operación términos… [when condición]`

Los términos van separados por espacios. Un nombre de campo toma el término siguiente; un campo de tipo *palabra suelta* no toma nada; lo demás va a los campos que admiten ir sin nombre, en orden.

```
ranura = cut slot length 20 mm width 5 mm on tapa.top at [0, 10 mm] turn 90 deg when largo > 30 mm
```

**Paredes.** `must wall >= 1.2 mm "motivo"` mide la pared más fina de la pieza. Sale de unas 800 muestras de la superficie, así que es una comprobación aproximada: una zona de menos de 15 mm² (un 2 % en piezas pequeñas) no cuenta, para no avisar por un pico de una letra; `verify.run` sí las busca. Sin esa regla, `forge.create` y `forge.edit` avisan solos si una pieza que se imprime tiene una pared de menos de dos líneas de la boquilla de tu impresora (0,8 mm con una de 0,4, que es la que se supone si no hay impresora elegida).

Un signo con espacio delante y sin espacio detrás empieza otro término: `by -2 mm` es un valor negativo. Dentro de paréntesis, corchetes, `param`, `let` y `must` es siempre una resta.

## Unidades
- Longitudes y ángulos llevan unidad. Un número suelto es una cantidad o una proporción.
- Una lista escrita con números sueltos, `[0, 10, 5]`, son milímetros; `[0, 1, 2] cm` da otra unidad a los que no la llevan. Las opciones de `param … of [1, 1.25]` toman la de su valor.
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
| `at [[…], […]]`, `row`, `grid`, `ring` | Se repite en cada punto (también en una pieza colocada con `place`) |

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

## Piezas largas
`strand` hace bandas, correas, hilos, cuerdas, mangueras, juntas, asas, varillas y molduras: se da el perfil, por dónde pasa y las medidas. La curva la calcula Agent3D. **Es una forma fija:** ni se estira ni se mueve como goma o cuerda de verdad.

```
manguera = add strand tube d 12 mm wall 2 mm through [[0, 0, 0], [40, 0, 25], [80, 0, 0]] mm
correa   = add strand flat wide [20, 16] mm thick 2 mm r 0.5 mm through [[0, 0, 0], [120, 0, 0]] mm
burlete  = add strand profile mi_dibujo bend 12 mm closed through [[0, 0, 0], [60, 0, 0], [60, 40, 0], [0, 40, 0]] mm
cuerda   = add strand rope d 8 mm strands 3 pitch 25 mm through [[0, 0, 0], [40, 0, 25], [80, 0, 0]] mm
```

| Qué | Cómo |
|---|---|
| **Perfil** | `round` (d), `tube` (d, wall), `flat` (wide, thick, r), `oval` (wide, thick), `square` (wide), `rect` (wide, thick), `hex` (wide), `dshape` (wide, high), `channel` y `angle` (wide, high, wall), `rope` (d, strands, pitch) o `profile` con un dibujo plano, huecos incluidos. Los de la lista llevan el recorrido por el centro de su área; un dibujo, por su `[0, 0]` |
| **Medidas** | Una sola, dos (principio y final) o una por punto. Entre medias cambian poco a poco |
| **Recorrido** | Una curva suave que pasa por los puntos. Los de una circunferencia dan ese arco. `bend` lo cambia por rectas con esquinas redondeadas; `closed` lo cierra |
| **Orientación** | Una cinta dobla por su lado fácil y no gira sola. `up` dice hacia dónde mira el lado ancho, `edge` la pone de canto y `twist` la retuerce: el total, o un ángulo por punto |
| **Extremos** | `head` (principio) y `tail` (final): `flat`, `round` o `point`. Ocupan medio ancho y cuentan en el largo. Valen en `round`, `flat`, `oval`, `square`, `rect`, `hex` y `dshape` |
| **Largo** | Cada paso devuelve `route` con `length_mm`, `min_radius_mm` y dónde. `length` lo fija: los extremos no se mueven y los puntos de en medio se acercan o se apartan; si no puede, dice cuánto falta o sobra. `hang` cuelga entre dos extremos como un hilo sin rigidez, y va marcado como borrador |

### A lo largo
Sobre una cara de una pieza larga (`on correa.over`), `at` son dos medidas: lo recorrido desde el principio y cuánto hacia un lado. Lo que se pone sigue la curva, con su `x` a lo largo. `every(5 mm)` reparte uno cada 5 mm y `every(12)`, doce; en una pieza cerrada ajusta la separación para que cierre y lo dice.

```
agujeros = hole 2 mm on correa.over at row([70 mm, 0], [106 mm, 0], 7)
dientes  = add box [2.5, 10, 1.5] mm on banda.over at every(5 mm)
```

Una franja o un filo de otro color es otra pieza, porque una pieza solo tiene un color. `along` le da el mismo recorrido, apoyado en una cara: `through [along(correa.banda.over, 5 mm)]`. El otro canto es `along(correa.banda.edge, back)`.

### De una pieza a otra
En un conjunto, `through` nombra también lo que hay en otras piezas:

| Se escribe | Pasa |
|---|---|
| `bomba.boca.end`, una cara plana | Sale o llega de frente a su centro |
| `spot(caja.tapa.top, [15, 10] mm)` | Lo mismo en otro punto de esa cara plana, contado desde su centro como en `at`. Para una cara que tiene algo en medio |
| `placa.taladro.side`, un agujero | Lo cruza por su eje, de un lado al otro |
| `placa.ranura`, un paso sin cara | Por el centro de ese paso |
| `around(polea.rueda.side)` | Rodea el cilindro tangente a él. `around(…, back)` pasa por el otro lado, como un tensor |
| `[x, y, z] mm` | Por ese punto del conjunto |

La pieza con ese recorrido **no lleva `place`**: ya está donde tiene que estar. Las demás se colocan antes. Si cambia una medida, el recorrido se rehace. Si alguien mueve a mano una de esas piezas, también: es el mismo paso de deshacer, el texto no cambia, y si no puede seguirla conserva su forma y lo avisa. No sigue a una junta mientras gira.

Se niega, y dice dónde, cuánto y qué valor cabría, si se cruza consigo misma, si la curva es más cerrada que el perfil o si atraviesa otra pieza. Si el material tiene límite elástico y rigidez, avisa cuando doblarla así desde recta la dejaría marcada. Una trenza de verdad no está: `rope` son cabos torcidos.

Ejemplos: `manguera`, `banda_poleas`, `correa_reloj`, `correa_dentada`, `junta`, `cuerda` y `asa_curva`, en `examples/forgedown/`.

## Contornos suaves
```
hueco = cut profile [[-20, -10], [0, -14], [20, -10], [24, 0], [10, 12], [-14, 14], [-26, 2]] mm smooth h 9 mm at [0, 0, -2] mm
```

Con `smooth`, `profile` pasa por los puntos con una sola curva cerrada, sin picos ni tramos rectos: la pared es una cara. Los puntos no llevan radio. Se niega si la
curva se cruza o si hay dos puntos en el mismo sitio. Es lo que escribe `forge.lighten`, y mover un punto cambia solo su hueco.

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
| `constrain a [relaciones…]` | Fija relaciones entre sus tramos y puntos; resuelve y da el dibujo |

Todas llevan `at [x, y]` y `turn`. Si `at` es una lista de puntos, se repiten y se unen; entonces sus nombres llevan el número de copia, desde 0, como `agujeros[1].side[0]`, el segundo. En `svg` y `dxf`, un contorno dentro de otro es su hueco; dos contornos que se tocan o se superponen se niegan.
El dibujo se coloca después donde se use: en `add`, `cut` y `keep` con `h` (sin `h`, un corte o un `keep` atraviesan de lado a lado), en `revolve` como el contorno que gira (`x` es el radio e `y` el alto) y en `sweep` como la sección que sigue el recorrido.

**Nombres del borde.** Cada tramo del borde lleva nombre desde que nace: `base.side[0]`, `base.corner[0]` en los arcos. Al combinar, un tramo que sigue por el mismo sitio conserva el nombre (aunque se parta en dos o se una a otro); si hay duda, lo pierde y toma uno nuevo del paso que lo crea. Al levantar el dibujo, **cada tramo da una cara** con ese nombre: `placa.base.side[0]`, `placa.cuerpo.corner[1]`, `placa.taladro.side[0]`; además tiene las seis direcciones (`top`, `bottom`, `left`…) y `sides`.

**Texto SVG y DXF.** El lenguaje no lee archivos. El texto va dentro del diseño, en un texto entre comillas, o en un `param` de texto al que se lo pasa quien llama (y que se cambia con `params` al editar). En un texto valen `\n`, `\"` y `\\`, y puede ocupar varias líneas si se pega tal cual. El valor de partida del `param` tiene que dar un contorno válido. Un diseño admite 60 000 caracteres: un DXF mayor se pasa al calcularlo como valor del `param`, sin escribirlo en el diseño.

Se niegan: un contorno abierto, uno que se cruza o se toca consigo mismo, dos contornos que se superponen, una resta o una común que quedan vacías, un redondeo o un desplazamiento que no cabe, y un radio negativo en `revolve`.

## Restricciones en el dibujo

Un dibujo de rectas y arcos circulares se puede fijar por relaciones en vez de por coordenadas con `constrain`. Las relaciones se resuelven todas juntas en un solo paso:

```
torcida = trace [[2 mm, -1 mm, 8 mm], [73 mm, 2 mm], [69 mm, 46 mm], [-2 mm, 43 mm]]
base = constrain torcida [
  horizontal(side[0]), horizontal(side[2]), vertical(side[1]), vertical(side[3]),
  tangent(corner[0], side[0]), tangent(corner[0], side[3]), radius(corner[0], 8 mm),
  distance(side[2], 70 mm), distance(side[1], 44 mm),
  distance(origin, side[0], 0 mm), distance(origin, side[3], 0 mm),
]
```

| Relación | Qué exige |
|---|---|
| `horizontal(recta)` · `vertical(recta)` | La recta, de su `start` a su `end`, horizontal o vertical |
| `parallel(a, b)` · `perpendicular(a, b)` | Dos rectas paralelas o perpendiculares |
| `tangent(a, b)` | Una recta y un arco o círculo, o dos arcos o círculos. Si comparten extremo, son tangentes ahí; si no, la recta toca al círculo del lado en que estaba al escribir, y dos círculos se tocan por fuera o por dentro según el dibujo de partida |
| `equal(a, b)` | Dos rectas de igual largo, o dos arcos o círculos de igual radio |
| `coincident(p, q)` | Dos puntos en el mismo sitio |
| `distance(tramo, medida)` | El largo de una recta |
| `distance(p, q, medida)` | La distancia entre dos puntos |
| `distance(p, recta, medida)` | La distancia perpendicular del punto a la recta, del lado en que estaba al escribir; si estaba sobre ella, a su izquierda |
| `angle(a, b, ángulo)` | El ángulo en grados de la dirección de `a` a la de `b`, de −180 a 180°, en sentido antihorario |
| `radius(arco, medida)` | El radio de un arco o círculo |
| `symmetry(p, q, eje)` | `p` y `q` simétricos respecto de la recta `eje`: su punto medio cae en ella y el segmento `pq` es perpendicular |

**Puntos y nombres.** Cada tramo se nombra como al crearse (`side[i]`, `corner[i]`, o completo: `raw.side[0]`, `h[1].side[0]`). Un tramo de recta o arco tiene `.start` y `.end`; un arco o un círculo, `.center`. Un círculo entero no tiene extremos. `origin` es el punto fijo `[0, 0]`; `x` e `y` son los ejes que pasan por él y valen como rectas en `parallel`, `perpendicular`, `angle`, `distance(p, recta, …)` y `symmetry`. Si un nombre corto es ambiguo (dos círculos dentro de una placa), hay que escribir el completo. Los nombres de los tramos se conservan: la placa lleva `placa.raw.side[0]`, como antes de restringir.

**Cómo se resuelve.** Es un ajuste por mínimos cuadrados con `scipy`: el mismo texto da siempre lo mismo. El punto de partida es el dibujo tal como se escribió y la solución es la más cercana que cumple todas las relaciones. Se avanza poco a poco desde lo escrito, así que una medida muy distinta no salta a la figura en espejo; si las relaciones obligan a darle la vuelta, se niega. Si faltan relaciones, el dibujo sale igualmente con esa solución más cercana y se dice en el aviso (y en el texto del paso) cuántos grados de libertad quedan y qué puntos o radios pueden moverse. Si las relaciones se contradicen, o alguna queda sin cumplir a 0,001 mm, es un error que dice cuáles fallan y cuánto (las relaciones de ángulo se miden como desvío en mm a lo largo de sus rectas). Nunca se da por bueno un resultado aproximado.

Solo se pueden restringir dibujos de rectas y arcos circulares (no elipses, splines ni otros contornos de `svg` o `dxf`). El resultado tiene que seguir siendo un contorno válido: se niegan un tramo de longitud cero, un arco sin recorrido o despegado de sus extremos, un contorno que se cruza o se toca consigo mismo y un hueco que sale de su contorno o lo toca.

## Superficies

Formas suaves sin esculpido libre: una transición entre varios contornos, una rejilla de alturas y el grosor de una superficie. `skin` no cambia la pieza: deja una **superficie abierta** que después se engrosa con `thicken`.

```
piel = skin [base, media, boca] h 30 mm levels [10 mm, 30 mm] guides [[[0, -20, 0], [0, -12, 10], [0, -8, 30]], …]
cuenco = add thicken piel by 3 mm at [0, 0, 0]
colina = add heightmap [[1, 2, 1], [2, 4, 2], [1, 2, 1]] mm size [60, 40] mm at [0, 0, 0]
tolva = add loft points base to [media, boca] levels [10 mm, 30 mm] h 30 mm guides [[[x, y, z], …], …] at [0, 0, 0]
```

| Operación | Qué hace |
|---|---|
| `loft points … to … h … [levels …] [guides …]` | Transición cerrada entre dos o más contornos. Con un solo `to`, dos contornos, es la transición recta de siempre; con varios contornos o guías, la superficie pasa por todos ellos. `to` puede ser una lista de contornos o dibujos planos. `levels` da la altura de cada contorno de `to` (la última es `h`); sin él se reparten a igual distancia. |
| `skin [contornos…] h … [levels …] [guides …]` | La misma transición, pero **abierta** (sin las tapas), lista para darle grosor. El primer contorno puede ser un solo punto `[x, y]`. |
| `thicken superficie by 3 mm` | Forma para `add`, `cut` o `keep`: da grosor a una superficie hecha con `skin` y la cierra en un sólido. Positivo hacia la normal de la superficie y negativo al otro lado. |
| `heightmap [[alturas…], …] size [ancho, fondo]` | Sólido entre una base plana en `z=0` y la superficie que **pasa por** la rejilla de alturas: cada fila es una `y` y cada columna una `x`, en mm. Todas las alturas son de 0 en adelante. Se coloca con `at`, `turn`, etc., como las demás formas. |

**Caras.** `heightmap` nombra `surface` (la cara de arriba), `bottom` (la base), `sides` y `side[0]`…`side[3]` (delante, derecha, detrás e izquierda). `thicken` nombra `skin` (la superficie original), `offset` (la desplazada) y `rim` (los cantos que cierran el grosor); además tiene las seis direcciones cuando son planas. `loft` conserva `start`, `end`, `sides` y las seis direcciones.

**Guías.** Cada guía es un camino `[[x, y, z], …]` de abajo arriba que pasa por todos los contornos y no se cruza con otra. Con guías, cada tramo de un contorno entre dos guías tiene que ser una sola recta o arco: pon las guías en los vértices (o quita `guides` y deja que la superficie pase por los contornos sin guías).

Se niegan: guías que no tocan un contorno, se cruzan o siguen otro orden; un contorno que se cruza; superficies que se atraviesan a sí mismas; una rejilla que se dobla o se hunde por debajo de la base, una con alturas negativas o todas cero; un grosor de cero o **mayor que el radio de curvatura** de la superficie; y un sólido que no cierra. La comprobación de que una superficie no se atraviesa se hace sobre su malla, con la tolerancia de la pieza; un cruce más pequeño que esa tolerancia puede pasar. El radio de curvatura se mide por muestreo denso de la superficie.

## Esculpir

Formas orgánicas (un mango, una figura, un guijarro) descritas con texto: **masas** que se funden y **retoques** encima. El resultado es una pieza de **malla, no exacta**.

```
forgedown 1
part "Pájaro" {
  cuerpo = blob ellipsoid [30, 42, 30] mm at [0, 0, 15] mm detail 0.6 mm
  cabeza = blob sphere 22 mm at [0, -16, 34] mm soft 5 mm
  cola   = blob limb [[0, 16, 14], [0, 30, 24], [0, 36, 34]] mm d [14, 9, 4] mm soft 4 mm
  pico   = pull at [0, -27, 34] mm r 8 mm by [0, -4, -1] mm
  ojos   = carve sphere 4 mm at [8, -23.5, 38] mm soft 0.6 mm mirror x
  base   = cut box [80, 80, 20] mm at [0, 0, -18] mm
}
```

| Paso | Qué hace |
|---|---|
| `blob MASA …` / `carve MASA …` | Suma o quita una masa. `soft r` es el radio del empalme con lo que ya hay; `mirror x\|y\|z` la repite en espejo. `detail` (solo en el primer `blob`) es el lado de la celda del mallado. |
| `swell` / `dent` | Infla (`by`) o hunde (`depth`) a lo largo de la normal, como mucho 0,5 del radio de la zona. |
| `pull by [x, y, z]` / `pinch by h` | Arrastra (hasta 0,55 r) o levanta un filo suave de altura `h` a lo largo del punto o recorrido (hasta 0,35 r). |
| `smooth [by s]` / `smooth all [by s]` / `flatten [dir d]` | Redondea con radio `s` las aristas y rincones de la zona, o de toda la pieza; `flatten` aplana una zona en el plano que pasa por el punto. Sin `s`, el radio es `r/3`; con `all`, 1 mm o 1,5 celdas. |
| `ribs pitch p depth h` / `flutes count n depth h` / `grain pitch p depth h` | Anillos, canales alrededor de un eje y rugosidad de agarre. `h` como mucho `p/2`; el paso, 4 celdas o más. |

Los retoques y las texturas llevan `r` (radio de la zona) y `at` (uno o varios puntos) o `path` (un recorrido). `smooth` admite además `all` en vez de zona: alisa toda la pieza un poco, sin `at`, `path`, `r` ni `mirror`.

**Cómo alisa `smooth`.** El radio de la zona `r` ha de ser al menos el del redondeo `by`; sin `by`, es `r/3` (antes era `r/5` y apenas se notaba). Promedia el campo en cuarenta puntos repartidos por una bola alrededor de cada sitio, en parejas opuestas, y pesa ese cambio con una ventana de primera y segunda derivada nulas en el borde de la zona: quita la arista viva o el rincón, también los de dentro, y deja quieta la superficie fuera de la zona. El radio que queda es aproximado: pedidos 2, 4 y 6 mm en un cubo de 40 mm, miden 1,94, 4,03 y 6,04, y la ondulación de la segunda diferencia en el borde es menor que 0,01 mm. `pinch` levanta un filo de altura `by` (medido 2,99 mm para 3 mm pedidos en una bola) que baja a cero con la segunda derivada nula, sin dientes.

**Masas.** `sphere d`, `ellipsoid [x, y, z]`, `cushion [x, y, z] r` (caja redondeada), `limb [puntos] mm d [diámetros] [straight]` (grosor variable) y cualquier forma de `add` o dibujo plano (`cylinder`, `cone`, `revolve`, `gear`…).

**Sobre la piel.** En vez de `at`, los retoques, `blob` y `carve` admiten `side d along s [axis x|y|z] [shift m]`: desde qué lado se mira la pieza y a qué parte de su largo (de 0 a 1, o una lista). El punto es el primero que se toca mirando al centro de la sección a esa altura, así que sigue a la piel cuando cambian las medidas: `dedos = dent side -y along [0.2, 0.4, 0.6] r 12 mm depth 2 mm`. `blob` y `carve` se orientan hacia fuera de la piel. Solo vale mientras se esculpe, antes de lo exacto.

**Óvalos.** `ovals [[altura, ancho x, ancho y], …]` da una piel lisa que pasa por esos óvalos; con cinco valores, los dos últimos son su centro. Sirve de masa y también en `add`, `cut` y `keep`, donde es exacta.

**Vaciar.** `hollow 3 mm open base.end`, después de esculpir, deja esa pared y abre por la cara plana de un corte. La distancia se mide a la malla, no al campo: pedidos 2 y 3 mm en un huevo de 60 × 50 × 90 mm, la pared mide 2,00 y 3,00 de mediana. Sin `open` el hueco queda cerrado, y lo dice. La pared, de 1,5 celdas como poco.

**Lo exacto, después.** Sobre lo esculpido valen `add`, `cut`, `keep`, `hole`, `hollow` y `repeat`, `spin`, `mirror` de esos pasos. Se hacen como operaciones booleanas de malla con las herramientas exactas teseladas a 0,002 mm: un `hole 8 mm` mide 8 mm de diámetro (la pared queda entre 3,998 y 4,001 mm de radio, medido) y un corte plano es plano. Ningún paso de esculpir puede ir después.

**Caras.** Cada masa da `paso.skin`; los cortes y añadidos dan sus caras de siempre (`base.end`, `taladro.side`), y sobre una plana se puede colocar otro `hole`.

**En un `assembly`** va como cualquier otra: se coloca, encaja y gira por sus caras exactas. Dale un corte plano donde apoya y un taladro donde gira, y usa esas caras en `place`, `joint` y `fit`; la piel esculpida no sirve de referencia. Dos caras que solo se tocan no cuentan como choque aunque sus mallas se crucen unas milésimas (hasta 0,006 mm). Muestra: `pinza_organica.forge`.

**Se niega**, diciendo por qué: `round`, `chamfer`, `push`, `sheet`, copiar la pieza entera, ser la pieza de un `pocket` y STEP; también un `soft` mayor que la masa, una masa que no cambia nada, un retoque que no toca la superficie, fuerzas que romperían la forma, detalles más finos que la celda, trozos sueltos y piezas que no caben en la rejilla; y, en `smooth`, un redondeo mayor que su zona, uno menor que la celda, otro `r` con `all` o un `by` sin `r` ni `all`.

**Precisión y coste.** Frente a la cuenta a mano, una bola de 40 mm mide 33 505,6 mm³ (33 510,3) y una cápsula de 30 × 60 mm, 56 536 (56 549). La desviación habitual de las muestras respecto de su campo es de 0,04 a 0,06 mm y la peor, 0,2 mm, en aristas vivas. El redondeo de `smooth` es aproximado (el radio pedido frente al medido se aparta alrededor de un 3 % en ángulos rectos) y la altura de `pinch`, menos de un 5 %; las dos cifras se midieron en el campo y en la malla. El tope es de 400 000 triángulos (unas seis veces la muestra mayor: por encima, el archivo, el visor y la física se vuelven pesados sin ganar nada visible a ese tamaño). Las muestras tardan de 1 a 4 s; al arrastrar una medida se usa una celda 2,4 veces mayor y tardan de 0,2 a 1 s.

**Cómo está hecho.** Cada masa y retoque es un campo de distancia evaluado con numpy y mallado con redes de superficie (`clay/`). Se eligió el campo porque funde masas y retoca sin fallos topológicos; con superficies B-Rep, fundir y esculpir fallaría a menudo. `manifold3d.level_set` se descartó porque pide los puntos de uno en uno desde Python.

## Chapa

Piezas de grosor constante: una base plana, pestañas dobladas en sus cantos y su desplegado.

```
chapa  = sheet [60, 40] mm thickness 2 mm k 0.4 at [0, 0, 0]
alivio = relief chapa.side[0] & chapa.side[1] d 4 mm
frente = bend chapa.side[0] angle 90 deg length 15 mm radius 2 mm
taladro = hole 4 mm on frente.outer
plano  = unfold
```

| Operación | Qué hace |
|---|---|
| `sheet [ancho, fondo] mm thickness t k 0.4 at [x, y, z]` | Empieza la pieza: una base plana de grosor constante `t`, con la base en `z=0` y los ejes de la chapa. `k` es el factor K del desplegado, de 0 a 1; por defecto 0,4 |
| `bend cara angle a deg length L mm radius r mm [width ancho] [shift d] [down]` | Dobla una pestaña en un canto (`side[0]`…`side[3]`) de la base. `a` va de 0 a 180°: positivo dobla hacia la cara de arriba y `down` hacia abajo. `r` es el radio interior y `L` el tramo recto de la pestaña después del pliegue. `width` y `shift` eligen un trozo del canto; sin ellos, todo el canto |
| `relief cara & cara d diámetro` | Corta un alivio redondo en la esquina plana donde se juntan dos cantos (dos caras seguidas de la base). Va antes de doblar |
| `unfold [k valor]` | No cambia la pieza: deja como dato el desplegado, con el `k` de la chapa o el que se le dé |

La pestaña necesita un tramo recto de al menos `r + 2·t` para que la plegadora la sujete. El alivio no puede comerse ninguno de sus dos cantos. Solo hay una pestaña por canto y se dobla en un canto de la base.

**Geometría.** El grosor es el mismo en la base, en el arco del pliegue (entre `r` y `r + t`) y en la pestaña. La pestaña sale hacia fuera del canto de la base: la cara exterior del tramo recto queda a `r + t` del canto y la interior a `r`. Las caras de cada pestaña se llaman `bend_in` y `bend_out` (el arco), `inner` y `outer` (las caras grandes del tramo recto), `end` (el extremo libre) y `side[0]`, `side[1]` (los cantos); además llevan las seis direcciones. `hole` y `cut` valen antes o después de doblar: un agujero en la base sobrevive al pliegue y uno en `pestana.outer` se hace en la pestaña ya doblada.

**Desplegado.** Con `unfold` el resultado queda en `flat` (en `Result.flat` y en el paso, y en `read` dentro de `steps`) con esta forma:

```
{"step": "plano", "k": 0.4, "thickness_mm": 2, "draft": true,
 "contour": [{"kind": "line", "from": [x, y], "to": [x, y]}, {"kind": "arc", "from": …, "to": …, "center": [x, y], "radius": r}, …],
 "holes": [[{"kind": "circle", "center": [x, y], "radius": r}], …],
 "bends": [{"step": "frente", "line": [[x0, y0], [x1, y1]], "edge": …, "angle_deg": 90, "radius_mm": 2, "length_mm": 15,
            "allowance_mm": 4.398, "direction": "up"}],
 "reliefs": [{"step": "alivio", "corner": 1, "diameter_mm": 4}],
 "area_mm2": …, "bounds": [x0, y0, x1, y1], "size_mm": [ancho, alto],
 "note": "Borrador: depende del material y de la plegadora."}
```

Sale de la pieza tal como está, cortada a medio grosor: los agujeros y recortes de la base y de las pestañas aparecen donde hay que hacerlos. Un corte que atraviesa el propio pliegue no se puede llevar al plano: se avisa y su paso sale en `cut_bends`. Una pestaña hecha con una copia o una simetría se niega. El contorno es exacto: rectas y arcos, en los ejes planos de la base (x a lo largo de su ancho, y de su fondo). Cada pliegue alarga el plano `allowance = θ_rad · (r + k·t)` (el ángulo en radianes, el arco del eje neutro). `edge` es la línea del canto de la base y `line` la línea de pliegue, a mitad de ese arco. Los alivios recortan un cuarto de círculo en cada esquina y acortan los cantos lo mismo que su radio. **El desplegado es un borrador**: depende del material y de la plegadora; no lleva los agujeros y no sustituye la prueba en la máquina.

Se niegan: una pestaña más corta que `r + 2·t`, dos pestañas que se solapan (se dice cuánto), un grosor distinto en la misma pieza (otra `sheet`, o sumar una forma con `add`), un alivio que no cabe o que se corta después de doblar, una pestaña más ancha que su canto o desplazada fuera de él, y un factor K fuera de 0…1.

## Engranajes

`gear` es una rueda de perfil de evolvente, recta si no se dice otra cosa: `module` (módulo), `teeth` (dientes), `h` (ancho), `pressure` (ángulo de presión, 20° por defecto), `gap` (holgura entre dientes), `shift` (desplazamiento de perfil, en módulos) y `bore` (agujero del eje).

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

**Helicoidales y en espiga.** `helix` es el ángulo de la hélice (positivo a derechas, hasta 45°) y `herringbone` lo pone en espiga, media altura a cada lado. `module` y `pressure` son los del plano de giro: diámetros y distancias entre ejes son los mismos que en una rueda recta, y el módulo de la fresa es `module·cos(helix)`. Dos ruedas exteriores llevan signos contrarios; una corona y su piñón, el mismo. Un helicoidal empuja a lo largo del eje con `fuerza tangencial · tan(helix)`: ponle un tope o un rodamiento que lo aguante, o usa la espiga, que no empuja.

```
pinon = add gear module 2 mm teeth 20 h 12 mm helix 20 deg at [0, 0, 0]
```

**Cónicos.** `bevel` es cuántos dientes tiene la otra rueda y `axes` el ángulo entre los ejes (90° si no se dice). `module` es el del extremo de fuera y `h`, el largo del diente: como mucho la mitad del cono, y lo normal es un tercio. Los dientes son rectos, de evolvente esférica, así que la relación es exacta. La base de la pieza es la cara ancha, plana, y el vértice queda por encima; `back` es lo que baja el cuerpo bajo los dientes. No llevan `shift`, `helix`, `rack` ni `internal`.

```
corona = add gear module 2 mm teeth 40 h 12 mm bevel 20 bore 8 mm at [0, 0, 0]
```

`mesh` los coloca con el vértice común y `couple … gear` comprueba que coinciden. En la pareja, cada una lleva en `bevel` los dientes de la otra.

`axis_distance(module, dientes1, dientes2 [, shift1, shift2 [, pressure]])` da la distancia entre los ejes de dos ruedas exteriores que engranan: `module·(z1 + z2)/2` sin desplazamiento y, con él, `inv(αw) = inv(α) + 2·tan(α)·(x1 + x2)/(z1 + z2)` y `a = a0·cos(α)/cos(αw)`. Se niega si las puntas tocarían el fondo de la otra rueda o si no hay ángulo de trabajo.

Es geometría para prototipos: no se comprueba ninguna norma (ISO, DIN…) ni la resistencia, la carga o el desgaste del diente.

## Caras
Todo paso que crea caras les pone nombre: `paso.cara`.

- `start` es la base, `end` el otro extremo, `sides` las de alrededor, `side[0]` cada una.
- `top bottom left right front back` según hacia dónde miraban **al crearse**, en los ejes de su bloque.
- En un corte son las de lo que se quita: el fondo de un hueco vertical es `bottom`.
- Lo que se repite se numera desde 0 en el orden de sus puntos: `taladro[2].side` es el tercero. Sin número, todas. En `repeat` y `spin` el 0 es el original, que no se rehace: su primera copia es `mas[1]`.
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

## Conjuntos
Un `assembly` declara varias piezas que comparten las medidas de arriba y se colocan unas respecto de otras. Cambiar una medida común cambia a la vez todas las piezas que la usan.

```
assembly "Bisagra" {
  material pla
  param eje = 5 mm in 4..8 "Eje"
  param holgura = 0.25 mm in 0.1..0.5 "Holgura por lado"
  let agujero = eje + 2 * holgura

  piece hoja "Hoja" {
    rulo = add cylinder d eje + 5 mm h 30 mm at [0, 0, 0]
    taladro = cut cylinder d agujero h 32 mm at [0, 0, -1 mm]
  }
  piece pasador "Pasador" {
    cuerpo = add cylinder d eje h 30 mm at [0, 0, 0]
  }

  place hoja at [0, 0, 0] dir x
  place pasador on axis hoja.rulo.side

  joint giro = revolute hoja pasador on pasador.cuerpo.side limits -90 deg to 90 deg
  fit encaje = pasador.cuerpo.side in hoja.taladro.side kind turn clearance holgura
}
```

Las **medidas comunes** (`param`, `let`, `must`, `material`, `color`, `finish`, `supply`) van arriba, antes de las piezas. Cada `piece nombre "Etiqueta" { … }` tiene sus propios pasos y sus propias caras, que se nombran `pieza.paso.cara`, como `hoja.rulo.side[0]`. Ve las medidas comunes y puede añadir las suyas; no puede repetir un nombre común. Un conjunto lleva al menos dos piezas y cada pieza tiene que ser un solo cuerpo. El material y el color comunes valen en todas las piezas salvo que la pieza ponga los suyos. Un conjunto de cuatro piezas o más, todas del mismo material, da un aviso: se calla con un comentario que diga por qué, en la línea de `material` o en la de encima.

**Colocar.** Cada pieza se coloca con `place`, en orden: la pieza que sirve de referencia ya tiene que estar colocada. La orientación local de una pieza es su Z hacia arriba, como la de una forma.
| Se escribe | Significa |
|---|---|
| `place p at [x, y, z] [dir d] [turn a] [lift l] [as nombre]` | Su origen va en ese punto del conjunto, con su Z hacia `d` (por defecto Z). |
| `place p on otra.cara at [x, y] [turn a] [lift l] [as nombre]` | Apoyada en una cara plana de otra pieza. `at [x, y]` cuenta desde el centro de esa cara en los ejes del conjunto; `at [x, y, z]` es un punto del conjunto que se lleva al plano. |
| `place p on axis otra.cara at [x, y, z] [turn a] [lift l] [flip]` | Empieza donde empieza esa cara y su Z se alinea con el eje de una cara cilíndrica, cónica o toroidal de otra pieza. `at [x, y, z]` elige un punto del conjunto sobre ese eje; `lift` la desliza por él y `flip` la pone al revés. |

Si dos piezas se meten una en otra, se crean las dos y el choque queda pendiente: `overlaps` dice cuáles y cuánto se solapan. Tocar una cara no es cortarse.

**Un conjunto a medias.** Un fallo no tumba lo demás. `forge.create` y `forge.edit` crean las piezas que salen y devuelven juntos todos los errores:
- `failed`: qué falla, en qué línea, por qué y cómo se arregla.
- `omitted`: lo que solo esperaba a algo que falló (una pieza apoyada en ella, una unión, una regla de todo el conjunto). No cuenta como otro error.
- `overlaps`: parejas de piezas buenas que se cortan.
- `kept_last_shape`: al editar, las piezas que ahora fallan y conservan su última forma buena. Solo se borra una pieza que se quita del texto.

Mientras quede algo, el conjunto está incompleto: se ve en la pantalla, y exportar, imprimir o simular lo avisa. Si no sale ninguna pieza o el texto no se entiende, no cambia nada. En un conjunto de la biblioteca, un fallo deja fuera ese componente entero.

**Repetir una pieza.** Una pieza declarada una vez se coloca varias veces: `at` admite una lista de puntos o `row`, `grid` o `ring`. Las copias se numeran desde 0, como las de un taladro repetido y también si solo hay una, y se llaman `pata[0]`, `pata[1]`…; con `as nombre` se les da un nombre propio (con varios puntos, `nombre[0]`…). `turn` puede ser un ángulo para todas o una lista con uno por copia. La geometría se calcula una sola vez y todas las copias la comparten. Cada copia tiene su sitio, sus caras y sus uniones: `joint fija = fixed base pata[0]`, `fit encaje = pata[0].cuerpo.side in …`. Con el nombre del grupo vale para todas: `joint fija = fixed base pata` da `fija[0]`, `fija[1]`…, así que el número de copias puede ser una medida; dos grupos se unen por parejas y tienen que tener las mismas copias. Añadir una copia al final no cambia el nombre de las demás. Se niegan dos copias con el mismo nombre y las copias que se cortan.

**Pieza en espejo.** `piece derecha "Derecha" mirror izquierda across yz [shift 10 mm]` es la misma pieza al otro lado de un plano del conjunto. No lleva llaves ni `place`: su forma y su sitio salen de la original cada vez, así que cambia con ella. La original se escribe antes. Sus caras se llaman igual (`derecha.placa.top`) y vale en uniones, encajes y en el `place` de otras piezas; si la original está repetida, sale un espejo de cada copia (`derecha[0]`…). `shift` mueve el plano hacia donde mira (`xz` mira a −Y). Vale con piezas esculpidas y con engranajes, que cambian de mano; con roscas y textos avisa, porque la rosca queda a izquierdas y el texto al revés. No vale con piezas compradas ni con un subconjunto entero. La operación `mirror` de dentro de una pieza es otra cosa: copia pasos en esa misma pieza.

**Subconjuntos.** Un `assembly` con nombre y etiqueta, declarado fuera:
```
assembly pinza "Pinza" {
  param largo = 24 mm in 16..30 "Largo"
  param alto = 8 mm in 6..12 "Alto"
  piece cuerpo "Cuerpo" { c = add box [largo, 8 mm, alto] at [0, 0, 0] }
  piece dedo "Dedo" { c = add box [largo / 2, 6 mm, alto] at [0, 0, 0] }
  place cuerpo at [0, 0, 0]
  place dedo on cuerpo.c.top at [0, 0]
  joint dedo_fijo = fixed cuerpo dedo
}
```
se usa dentro de otro como un bloque con `use nombre = conjunto [medida valor …]`. Cada `use` es una copia del subconjunto; puede dar otras medidas, y las que no da toman su valor por defecto. Se coloca entero con `place nombre …` (en una cara, en un eje o con `at`), conserva sus uniones y encajes con el nombre prefijado (`pinza_izq.dedo_fijo`) y sus piezas se llaman `pinza_izq.cuerpo`, `pinza_izq.dedo`; sus caras, `pinza_izq.dedo.c.top`. Hasta tres niveles de subconjuntos. Se niega un subconjunto que se contenga a sí mismo, directa o indirectamente, y dos copias con el mismo nombre. `make_assembly` devuelve las piezas, uniones y encajes ya aplanados y en `shared` los grupos de piezas que comparten forma.

**Uniones.** `joint nombre = fixed|revolute|slider|ball|cylindrical padre hijo [on cara | axis d at [x, y, z]] [limits a to b] [slide a to b] [motor …] [spring … [rest …]]`. `fixed` es fija; `revolute` gira; `slider` desliza; `ball` es una rótula que gira en todas direcciones y `cylindrical` gira y avanza por el mismo eje. El padre es la pieza base y el hijo la que se mueve. Dos piezas llevan una sola unión. El eje y el origen salen de una cara (`on`): el eje de un cilindro o de una esfera, la normal de un plano, o de `axis` con un punto `at`. La cara tiene que ser del padre o del hijo. Los topes van con `limits`: grados en `revolute`, `ball` y en el giro de `cylindrical`, y milímetros en `slider`; en `cylindrical`, `slide` da los topes de su avance en milímetros. El de abajo va primero; sin `limits`, gira o desliza libre. Una unión fija no lleva topes, motor ni muelle.

**Motor.** Una unión móvil puede llevar un motor como dato: `motor torque 2 Nm speed 60 deg/s` en un giro o una `cylindrical`, y `motor force 20 N speed 30 mm/s` en un `slider`. El par (N·m) o la fuerza (N) es el máximo y la velocidad lleva su unidad. Una rótula no admite motor. Se guarda en la junta del proyecto y en `JointOut.motor`.

**Muelle.** Una unión móvil puede llevar un muelle: `spring 0.5 N/mm rest -8 mm` en un `slider` y `spring 0.01 Nm/deg rest -20 deg` en un giro o una `cylindrical`. Empuja hacia `rest`, la posición donde no hace fuerza (sin él, la de montaje). La precarga sale de poner `rest` más allá del tope: con `limits 0 mm to 10 mm`, ese muelle ya empuja con 4 N en reposo y con 9 N al fondo. Actúa en la simulación, en vivo y en `joints.hold`. Es lineal y no tiene masa ni forma: la pieza del muelle, si se quiere ver, se dibuja con `coil`. Al borrarlo del texto se quita de la junta, igual que el motor; el que se puso a mano, sin estar en el texto, se conserva.

**Acoplar uniones, colocar engranes ya engranados.**
```
mesh malla = entrada.rueda intermedio.grande [turn 0 deg]
place salida on gear intermedio.pinon with salida.rueda
couple etapa = gear g_entrada entrada.rueda g_inter intermedio.grande
couple cremallera = rack giro_pinon pinon.rueda desliza cremallera.rack
couple husillo = screw giro desliza pitch 2 mm
couple correa = belt giro1 rueda1 giro2 rueda2
couple manual = ratio giro1 giro2 2
```
Las dos uniones de un acople por dientes, correa o tornillo salen de la misma pieza (o de piezas fijas entre sí): sobre un brazo que también gira, la relación de los dientes no es la de las uniones. En un planetario con el brazo móvil, todas salen del brazo. También se comprueba que cada unión pasa por el centro de su rueda y que las ruedas están a la distancia de engranar.

`mesh` coloca la pieza del segundo engranaje respecto de la primera: calcula la distancia entre ejes (con corona interior y desplazamiento de perfil) y el giro inicial para que un diente entre en un hueco; `turn` elige la dirección alrededor del eje de la primera. `place … on gear` hace lo mismo desde `place` y `with` nombra el engranaje de la pieza colocada si tiene más de uno. `couple` declara la relación entre dos uniones: el valor de la segunda es la relación por el de la primera. `gear` saca la relación de los dientes (sentido contrario en dos ruedas exteriores y el mismo en una corona interior), `rack` de la rueda y la cremallera, `screw` del paso (mm por vuelta), `belt` de los dientes girando hacia el mismo lado o de un `ratio` escrito a mano, y `ratio` es la relación sin unidad entre dos uniones del mismo tipo. Si una pieza tiene varios engranajes, se nombran `pieza.paso`. En el proyecto cada acople liga sus dos juntas (`Document.couplings`): mover una mueve la otra, al colocarlas y en la física.

Un acople lleva, si se quiere, su juego y sus pérdidas al final: `backlash 0.5 deg` (milímetros si la segunda avanza) o `backlash auto`, que lo saca de la holgura `gap` de los dientes y de la distancia entre ejes, y `loss 0.03`, la parte del esfuerzo que se queda en rozamiento. Sin ellos la física los liga sin juego ni pérdidas, como siempre. `motion.simulate` devuelve en `teeth` lo peor que vieron los dientes de cada pareja: flexión (Lewis), presión entre flancos (Hertz) y calentamiento. Es un borrador para elegir módulo y ancho.

Sin simular nada, `forge.create` y `forge.edit` ya dan en `teeth` el par que aguanta cada pareja en quieto y el de la transmisión entera, y avisan si el motor puede más que los dientes o si una rueda rozaría el aro fijo de un rodamiento.

Se niega un lazo en el que las relaciones no vuelvan al mismo valor: un tren de tres ruedas sí vale, tres ruedas engranadas entre sí en triángulo no. También se niegan ejes no paralelos (salvo los de dos cónicos), hélices que no encajan, módulos o ángulos de presión distintos, dos coronas, dos cremalleras, una corona con cremallera y una relación nula.

**Encajes.** `fit nombre = cara_eje in cara_agujero kind press|snap|turn|slide clearance longitud`. Las dos caras son cilíndricas, de piezas distintas, tienen que estar en el mismo eje y solaparse a lo largo de él. La holgura es **por lado** (radio del agujero menos radio del eje), no puede ser negativa y tiene que ser la que mide de verdad: si el agujero no es el del eje más dos veces la holgura, el encaje se niega. `kind` es el mismo ajuste que usa el proyecto: `press`, `snap`, `turn` o `slide`.

Los `must` comunes se miden sobre el conjunto entero: `volume`, `area`, `size`, `wall` (la menor de sus piezas, sin las compradas) y, si todas las piezas tienen material, `mass`.

**Choques en todo el movimiento.** `clear nombre = [min longitud] [time segundos] ["etiqueta"]` recorre las uniones entre sus topes y busca choques. Las uniones acopladas se mueven juntas, y dos dientes que engranan no cuentan como holgura. Primero mueve cada unión por separado (41 posiciones) y sus extremos; después prueba combinaciones repartidas y repetibles (secuencia de Halton) y afina alrededor de lo más cercano a chocar. Devuelve `clashes` con las dos piezas, los valores de cada unión en el primer contacto (`values`), cuánto se meten (`depth_mm`, lo máximo confirmado, y `onset_depth_mm` en el contacto), el volumen y el punto; también la `clearance` mínima y dónde ocurre (`clearance_pair`, `clearance_point`, `clearance_values`) y `positions`, el número de posiciones miradas. `min` exige además una holgura mínima. Descarta por cajas, busca con mallas de error conocido (`mesh_error_mm`) y confirma cada choque con el sólido exacto; las piezas que siempre se tocan, como un eje y su soporte, no cuentan como choque, y las unidas por una unión se miran con la misma vara que en el montaje. `time` (15 s por defecto) corta la búsqueda: `truncated` es verdadero, `ok` es falso y el texto dice que está incompleto. Si las uniones forman un ciclo, se niega. **No encontrar un choque no demuestra que no exista en todo el movimiento**: el resultado es aproximado y lo dice en `note`.

**Alcance.** `reach nombre = cara [box|cloud] [samples n] [at [x, y, z]] [tolerance longitud] [time segundos] ["etiqueta"]` sigue una cara elegida en todo el movimiento de las uniones. Con `box` (por defecto) da la caja que barre (`box_min`, `box_max`); con `cloud` da hasta `samples` puntos (`points`, 256 por defecto). Con `at` dice si llega a ese punto (`reaches`), la distancia mínima (`distance_mm`), el punto más cercano de la cara y los valores de las uniones donde ocurre; `tolerance` (0,1 mm por defecto) decide qué es llegar. También dice `positions`, avisa de que es aproximado y de que no llegar en las posiciones miradas no demuestra que no llegue en todo el movimiento. Se niega un ciclo de uniones, una cara que no sea una sola y `clear` o `reach` dentro de un subconjunto reutilizable (se escriben en el conjunto principal).

## Biblioteca
Componentes de robótica listos, escritos en ForgeDown (`backend/agent3d/plugins/forge/biblioteca/*.forge`). Se piden por su nombre dentro de un `assembly`, sin copiar su texto:

```
use hombro = biblioteca.articulacion_giro recorrido 60 deg
use brazo  = biblioteca.eslabon_hueco largo 120 mm
place hombro at [0, 0, 0]
place brazo on hombro.rotor.plato.end
joint union = fixed hombro.rotor brazo.eslabon
```

Se comportan como un subconjunto: se dan las medidas que cambian, sus piezas se llaman `copia.pieza`, y las reglas `clear` y `reach` van en el conjunto principal. Sus rodamientos, servos y tornillos se compran: el componente deja los asientos y taladros, y dice en su encabezado dónde va cada cosa. `forge.learn` con el tema `biblioteca` lista cada uno con sus medidas, impresión, tornillos, montaje y caras.

| Nombre | Qué es |
|---|---|
| `soporte_servo_l`, `soporte_servo_u` | El servo cuelga de sus dos orejas, con pilotos en sus agujeros y ventana para el cuerpo |
| `articulacion_giro` | Dos rodamientos con hombros, rotor retenido en los dos sentidos y tope mecánico |
| `pinza_paralela` | Piñón y dos cremalleras sobre raíles, con tapa y servo debajo |
| `eslabon_hueco` | Tubo con paso de cables y brida en cada extremo, a juego con `articulacion_giro` |
| `asiento_rodamiento` | Rodamiento entre un hombro y un anillo atornillado |
| `reductora_una_etapa`, `reductora_dos_etapas`, `reductora_planetaria` | Carcasa y ejes apoyados en los dos extremos |
| `base_giratoria` | Plataforma sobre un rodamiento ancho, con brida |
| `rueda` | Buje en D con prisionero y neumático de TPU |
| `caja_electronica` | Caja, tapa y separadores para una placa |
| `bisagra`, `cierre_presion` | Tres nudillos con un M3 de pasador; pestaña elástica y marco |
| `bisagra_impresa` | Sale de la impresora ya montada y girando, sin tornillos ni soportes (`print.together`) |

Son geometría para prototipos: no se ha calculado carga, par ni desgaste, ni se han impreso. Un nombre que no existe se niega y dice cuáles hay; un fallo dentro de un componente empieza por `En la biblioteca «nombre»`.

## Piezas importadas
`base = import original` parte de la forma con la que llegó un STEP. Sus caras son `base.top` y las otras cinco direcciones (la más saliente), o `base.f_…` con el id de `measure.entities`. `apoyo = face near [0, 0, 12] mm` pone nombre a la que pasa por un punto. Las medidas originales no se recuperan.

### Mientras se ajusta
`clear` y `reach` son lo lento de un conjunto grande. `forge(do="edit", …, travels: false)` los deja para el final y los nombra en `skipped`; el último cambio se pasa sin esa opción. Si nada de lo que se mueve cambia, el resultado anterior se reaprovecha.

## Tornillería
`add screw M4 length 12 mm [head socket|button|flat|hex|none] [tapped]`, `add nut M4 [lock]`, `add washer M4` y `add insert M3` (de M2 a M8), de M2 a M12 con las medidas nominales de su norma y la rosca lisa: sirven para montar, pesar y buscar choques, no para imprimir una rosca (eso es `thread`). El origen es donde apoya la cabeza y la caña va hacia -z. La pieza sale comprada y de acero aunque el conjunto sea de plástico. El inserto metálico es de latón, va en un `hole M3 insert`, su origen es la boca del agujero y queda a ras. En un agujero roscado o piloto hace falta `tapped`, porque la caña es más ancha que el agujero.

## Piezas compradas
Dentro de un `assembly`, una pieza puede usar la forma de otra ya importada en el proyecto. El texto solo la nombra con un identificador; no abre archivos ni conoce rutas. En el proyecto, ese identificador es el nombre o el id de una pieza venida de un STEP: impórtala antes. El diseño recuerda la forma que tomó, así que la pieza de partida se puede borrar; si luego llega un STEP nuevo, `forge.edit` con `refresh` la toma otra vez. Quien ejecuta el diseño entrega la forma con una función `bought(identificador) -> Shape` que recibe `make_assembly` (o `make`).

```
piece servo "Servo" {
  cuerpo    = import bought "servo35"
  salida    = mount axis d 6 mm at [8 mm, 0 mm, 40 mm] dir z
  apoyo     = mount face dir -z at [0, 0, 0] mm
  tornillos = mount pattern d 3.2 mm dir z
}
piece soporte "Soporte" {
  bloque = add box [70, 48, 26] mm at [0, 0, -8 mm]
  hueco  = pocket servo clearance 0.25 mm
  taladros = pattern servo.tornillos d M3
}
```

`import bought "id"` va el primero de su pieza. La pieza comprada es **intocable**: después solo valen puntos de montaje (`mount`); cualquier operación que cambie su forma se niega. Lleva `supply buy` por defecto, salvo que la pieza diga otro `supply`. Si la forma no está, no es un sólido sano o tiene más de un sólido, se niega y lo explica.

**Puntos de montaje.** `nombre = mount axis|face|pattern …` añade un nombre a las caras que cumplen lo que son, nunca por su orden en el STEP:
- `axis`: una cara cilíndrica, cónica o toroidal; guarda su eje, dirección y radio.
- `face`: una cara plana; guarda su normal y un punto.
- `pattern`: una o varias caras cilíndricas con ejes paralelos; guarda una línea de eje por agujero.

Los criterios opcionales son `type` (`plane`, `cylinder`, `cone`, `sphere`, `torus`), `d` (diámetro de una cara redonda), `at` (un punto de la cara o del eje; en un `pattern`, un punto del eje de su centro) y `dir` (normal de la cara plana o dirección del eje). La tolerancia de cota es 0,001 mm y las direcciones han de coincidir. Si no queda ninguna candidata, o para `axis`/`face` queda más de una, se niega diciendo qué buscaba y qué hay. Los nombres anteriores de la pieza siguen valiendo. Los puntos se usan en el resto del conjunto: `place tapa on servo.apoyo`, `place eje on axis servo.salida`, `joint giro = revolute servo eje on servo.salida`, `fit …`.

**Hueco y patrón.** En otra pieza anterior del mismo conjunto:
- `hueco = pocket pieza clearance c` resta la forma de esa pieza dilatada `c` mm por lado (una holgura declarada; no puede ser negativa). El hueco queda en los ejes locales de la pieza alojada; `at` y `turn` lo desplazan o giran si hace falta.
- `agujeros = pattern pieza.punto d M3` taladra en esta pieza los ejes del patrón de la otra, con el diámetro de paso que se dé: una rosca (`M3` = de paso) o un diámetro. Atraviesa la pieza a lo largo de cada eje.

Las dos operaciones miran a piezas ya declaradas antes en el mismo `assembly`; el patrón tiene que ser de tipo `pattern`. El hueco y los taladros se construyen en los ejes locales de la pieza de origen, así que coloca el soporte y la comprada en el mismo sitio para que coincidan. Si los agujeros de `pattern` no quedan frente a los de la otra pieza, se avisa. Si la pieza comprada cambia de forma o de tamaño, las operaciones que la usan se rehacen con la nueva; si un punto de montaje ya no se encuentra o ahora es ambiguo, el diseño se niega y dice cuál falta. El hueco es la forma dilatada con las aristas exteriores redondeadas del radio de la holgura; con una holgura que no cabe se niega.

## Compatibilidad
Un diseño dice su versión y siempre se lee con las reglas de esa versión. Qué se puede cambiar dentro de la 1 y qué obliga a una 2 está en [ampliar.md](ampliar.md#versiones).

## Gramática
```
diseño     = "forgedown" entero { componente | subconjunto } ( parte | conjunto ) { componente | subconjunto }
componente = "component" nombre "(" [ nombre ":" fórmula { "," … } ] ")" bloque
subconjunto = "assembly" nombre [ texto ] conjunto-cuerpo
parte      = "part" texto bloque
conjunto   = "assembly" texto conjunto-cuerpo
conjunto-cuerpo = "{" { común } { pieza | uso } { orden-conjunto } "}"
pieza      = "piece" nombre [ texto ] ( bloque | "mirror" nombre "across" ( "xy" | "xz" | "yz" ) [ "shift" fórmula ] )
uso        = "use" nombre "=" [ "biblioteca" "." ] nombre { fórmula }
bloque     = "{" { orden } "}"
orden      = común | paso
común      = param | let | must | ajuste
orden-conjunto = colocar | engranar | unir | acoplar | encajar | comprobar
colocar    = "place" nombre { fórmula }
unir       = "joint" nombre "=" ( "fixed" | "revolute" | "slider" | "ball" | "cylindrical" ) fórmula fórmula { fórmula }
acoplar    = ( "couple" | "coupling" ) nombre "=" nombre { fórmula }
engranar   = "mesh" nombre "=" fórmula fórmula { fórmula }
encajar    = "fit" nombre "=" fórmula "in" fórmula "kind" nombre "clearance" fórmula
comprobar  = "clear" nombre "=" { fórmula } | "reach" nombre "=" fórmula { fórmula }
param      = "param" nombre "=" fórmula [ "in" fórmula ".." fórmula | "of" lista ] [ texto ]
let        = "let" nombre "=" comparación
must       = "must" comparación [ texto ]
ajuste     = ( "material" | "color" | "finish" | "supply" ) valor
paso       = nombre "=" operación { fórmula } [ "when" comparación ]
comparación= fórmula [ ( "<" | ">" | "<=" | ">=" | "==" | "!=" ) fórmula ]
fórmula    = cruce { ( "+" | "-" ) cruce }
cruce      = producto { "&" producto }
producto   = signo { ( "*" | "/" ) signo }
signo      = [ "-" ] átomo
átomo      = número [ unidad ] | texto | lista [ unidad ] | "(" comparación ")" | nombre [ "(" argumentos ")" ] { "." nombre | "[" fórmula "]" }
lista      = "[" [ fórmula { "," fórmula } ] "]"
```
