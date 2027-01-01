# Referencia de ForgeDown 1

La escribe `python -m agent3d.cli skill` a partir del registro (`backend/agent3d/plugins/forge/`). No la edites a mano.

## Operaciones

### `round`
Redondea aristas. Hazlo al final: no se puede copiar.

| Campo | Qué es | |
|---|---|---|
| `size` | Radio, o lado del chaflán. Longitud mayor que 0 | obligatorio; sin nombre |
| `edges` | a.top & b.front (entre dos caras), a.top (todas las suyas) o all. Aristas: a.top & b.front, a.top o all | obligatorio; sin nombre |
| `convex` | Solo las que sobresalen. Palabra suelta, sin valor |  |
| `concave` | Solo los rincones. Palabra suelta, sin valor |  |
| `fitting` | Donde quepa: deja vivas las aristas que no lo admiten y dice cuáles. Palabra suelta, sin valor |  |

Caras: `new`, las caras redondeadas.

```
pie = add box [40, 30, 10] mm at [0, 0, 0]
suave = round 2 mm edges pie.top
```

### `chamfer`
Achaflana aristas a 45°.

| Campo | Qué es | |
|---|---|---|
| `size` | Radio, o lado del chaflán. Longitud mayor que 0 | obligatorio; sin nombre |
| `edges` | a.top & b.front (entre dos caras), a.top (todas las suyas) o all. Aristas: a.top & b.front, a.top o all | obligatorio; sin nombre |
| `convex` | Solo las que sobresalen. Palabra suelta, sin valor |  |
| `concave` | Solo los rincones. Palabra suelta, sin valor |  |
| `fitting` | Donde quepa: deja vivas las aristas que no lo admiten y dice cuáles. Palabra suelta, sin valor |  |

Caras: `new`, los chaflanes.

```
pie = add box [40, 30, 10] mm at [0, 0, 0]
bisel = chamfer 1 mm edges pie.bottom
```

### `hollow`
Vacía la pieza y deja una pared. Va antes de lo que tenga que quedar macizo.

| Campo | Qué es | |
|---|---|---|
| `wall` | Grosor de la pared. Longitud mayor que 0 | obligatorio; sin nombre |
| `open` | Caras que quedan abiertas. Caras, unidas con + |  |

Caras: `new`, todas las caras de dentro; `bottom`, la de dentro de pie.bottom: el fondo. Cada una se llama como la de fuera.

```
pie = add box [40, 30, 10] mm at [0, 0, 0]
hueco = hollow 2 mm open pie.top
```

### `draft`
Inclina paredes, para que la pieza salga de un molde.

| Campo | Qué es | |
|---|---|---|
| `angle` | Inclinación. Ángulo | obligatorio; sin nombre |
| `faces` | Qué paredes. Caras, unidas con + | obligatorio |
| `from` | Cara plana que no cambia de tamaño. Una cara | obligatorio |

```
pie = add box [40, 30, 10] mm at [0, 0, 0]
molde = draft 3 deg faces pie.sides from pie.bottom
```

### `push`
Saca (+) o mete (−) una cara plana, con sus paredes.

| Campo | Qué es | |
|---|---|---|
| `face` | Cuál. Una cara | obligatorio; sin nombre |
| `by` | Cuánto. Longitud | obligatorio |

```
pie = add box [40, 30, 10] mm at [0, 0, 0]
mas = push pie.top by 3 mm
```

### `slice`
Corta por un plano y quita lo que queda hacia su dirección.

| Campo | Qué es | |
|---|---|---|
| `plane` | xy, xz o yz. Xy, xz o yz | obligatorio; sin nombre |
| `shift` | Mueve el plano: +z en xy, −y en xz, +x en yz. Longitud | por defecto 0.0 |
| `other` | Quita el otro lado. Palabra suelta, sin valor |  |

Caras: `new`, la cara del corte.

```
pie = add box [40, 30, 10] mm at [0, 0, 0]
plano = slice xy shift 6 mm
```

### `thread`
Talla una rosca de verdad en un agujero o un eje. Lento: solo si se va a imprimir.

| Campo | Qué es | |
|---|---|---|
| `face` | La pared redonda. Una cara | obligatorio; sin nombre |
| `screw` | Rosca de paso grueso. Rosca M2…M12 |  |
| `pitch` | Paso, si no es una métrica. Longitud mayor que 0 |  |
| `gap` | Holgura al imprimir, en el diámetro. Longitud | por defecto 0.0 |

Caras: `new`, las caras del filete.

```
pomo = add cylinder d 20 mm h 6 mm at [0, 0, 0]
vastago = add cylinder d 8 mm h 15 mm on pomo.top
rosca = thread vastago.side screw M8 gap 0.2 mm
```

### `import`
Parte de una forma original o comprada.

| Campo | Qué es | |
|---|---|---|
| `what` | original o bought. `original` o `bought` | obligatorio; sin nombre |
| `id` | Identificador de la comprada. Texto entre comillas | sin nombre |

Caras: `f_…`, cada cara por su id o su número; en una comprada, f_0, f_1…; `top`, la plana más alta, y lo mismo bottom, left, right, front y back.

```
base = import original
```

### `face`
Pone nombre a la cara que pasa por un punto, para usarla después.

| Campo | Qué es | |
|---|---|---|
| `near` | Un punto sobre ella, en los ejes del diseño. [x, y, z] | obligatorio |

Caras: `face`, esa cara; también vale el nombre solo.

```
pie = add box [40, 30, 10] mm at [0, 0, 0]
apoyo = face near [0, 0, 10] mm
taladro = hole 4 mm on apoyo
```

### `remove`
Quita un detalle (redondeo, saliente, agujero) y cierra la pieza.

| Campo | Qué es | |
|---|---|---|
| `faces` | Todas las caras del detalle. Caras, unidas con + | obligatorio; sin nombre |

```
pie = add box [40, 30, 10] mm at [0, 0, 0]
taladro = hole 5 mm on pie.top
fuera = remove taladro.side
```

### `resize`
Cambia el diámetro de un agujero o eje ya hecho. Útil en piezas importadas.

| Campo | Qué es | |
|---|---|---|
| `face` | Su pared redonda. Una cara | obligatorio; sin nombre |
| `d` | Diámetro nuevo. Longitud mayor que 0 | obligatorio |

Caras: `new`, la pared con su medida nueva.

```
pie = add box [40, 30, 10] mm at [0, 0, 0]
taladro = hole 5 mm on pie.top
mayor = resize taladro.side d 6 mm
```

### `sheet`
Chapa plana de grosor constante.

| Campo | Qué es | |
|---|---|---|
| `size` | [ancho, fondo] de la base. [x, y] | obligatorio; sin nombre |
| `thickness` | Grosor constante de la chapa. Longitud mayor que 0 | obligatorio |
| `k` | Factor K para el desplegado (0 a 1). Número sin unidad | por defecto 0.4 |
| `on` | Cara plana o plano donde se apoya. add sale de la cara; cut y hole entran. Una cara plana, xy, xz o yz |  |
| `at` | Centro de la base. Con `on`, [x, y] desde el centro de esa cara; sin él, [x, y, z] del diseño, o [x, y] con z = 0. Una lista de puntos la repite. [x, y], [x, y, z] o una lista de puntos |  |
| `dir` | Hacia dónde crece, si no hay `on`. Por defecto z. X, y, z, -x… o [x, y, z] |  |
| `turn` | Giro sobre su base. Ángulo | por defecto 0.0 |
| `lift` | Separa la base de su sitio, hacia donde crece; negativo la hunde. Longitud | por defecto 0.0 |

Caras: `start`, la base, por abajo; `end`, la de arriba; `sides`, los cuatro cantos; `side[0]`, delante, derecha, detrás e izquierda, de 0 a 3.

```
base = sheet [60, 40] mm thickness 2 mm at [0, 0, 0]
```

### `bend`
Dobla una pestaña en un canto.

| Campo | Qué es | |
|---|---|---|
| `face` | Canto de la chapa donde se dobla. Una cara | obligatorio; sin nombre |
| `angle` | Ángulo del pliegue (0 a 180°). Ángulo | obligatorio |
| `length` | Largo recto de la pestaña desde el pliegue. Longitud mayor que 0 | obligatorio |
| `radius` | Radio interior del pliegue. Longitud mayor que 0 | obligatorio |
| `width` | Ancho de la pestaña a lo largo del canto; sin él, todo el canto. Longitud mayor que 0 |  |
| `shift` | Desplaza la pestaña a lo largo del canto, de frente a la cara. Longitud | por defecto 0.0 |
| `down` | Dobla hacia abajo en vez de hacia arriba. Palabra suelta, sin valor |  |

```
b = sheet [60, 40] mm thickness 2 mm at [0, 0, 0]
p = bend b.side[0] angle 90 deg length 12 mm radius 2 mm
```

### `relief`
Alivio redondo en una esquina, antes de doblar.

| Campo | Qué es | |
|---|---|---|
| `corner` | Las dos caras que se juntan en la esquina: chapa.side[0] & chapa.side[1]. Aristas: a.top & b.front, a.top o all | obligatorio; sin nombre |
| `d` | Diámetro del alivio redondo. Longitud mayor que 0 | obligatorio; sin nombre |

Caras: `relief`, la cara del alivio.

```
b = sheet [60, 40] mm thickness 2 mm at [0, 0, 0]
r = relief b.side[0] & b.side[1] d 4 mm
```

### `unfold`
Desplegado de la pieza como está, con sus agujeros: contorno, pliegues y ángulos, como datos (borrador).

| Campo | Qué es | |
|---|---|---|
| `k` | Factor K para este desplegado; sin él, el declarado en la chapa. Número sin unidad |  |

```
b = sheet [60, 40] mm thickness 2 mm at [0, 0, 0]
p = unfold
```

### `add`
Suma una forma. La primera línea de una pieza es un add.

| Campo | Qué es | |
|---|---|---|
| `on` | Cara plana o plano donde se apoya. add sale de la cara; cut y hole entran. Una cara plana, xy, xz o yz |  |
| `at` | Centro de la base. Con `on`, [x, y] desde el centro de esa cara; sin él, [x, y, z] del diseño, o [x, y] con z = 0. Una lista de puntos la repite. [x, y], [x, y, z] o una lista de puntos |  |
| `dir` | Hacia dónde crece, si no hay `on`. Por defecto z. X, y, z, -x… o [x, y, z] |  |
| `turn` | Giro sobre su base. Ángulo | por defecto 0.0 |
| `lift` | Separa la base de su sitio, hacia donde crece; negativo la hunde. Longitud | por defecto 0.0 |
| `center` | La mitad a cada lado de su base. Palabra suelta, sin valor |  |

```
pie = add box [40, 60, 5] mm at [0, 0, 0]
```

### `cut`
Quita una forma. Sobre una cara entra; sin `h` atraviesa todo.

| Campo | Qué es | |
|---|---|---|
| `on` | Cara plana o plano donde se apoya. add sale de la cara; cut y hole entran. Una cara plana, xy, xz o yz |  |
| `at` | Centro de la base. Con `on`, [x, y] desde el centro de esa cara; sin él, [x, y, z] del diseño, o [x, y] con z = 0. Una lista de puntos la repite. [x, y], [x, y, z] o una lista de puntos |  |
| `dir` | Hacia dónde crece, si no hay `on`. Por defecto z. X, y, z, -x… o [x, y, z] |  |
| `turn` | Giro sobre su base. Ángulo | por defecto 0.0 |
| `lift` | Separa la base de su sitio, hacia donde crece; negativo la hunde. Longitud | por defecto 0.0 |
| `center` | La mitad a cada lado de su base. Palabra suelta, sin valor |  |

```
pie = add box [40, 60, 5] mm at [0, 0, 0]
hueco = cut box [20, 30, 2] mm on pie.top
```

### `keep`
Deja solo lo que cae dentro de la forma.

| Campo | Qué es | |
|---|---|---|
| `on` | Cara plana o plano donde se apoya. add sale de la cara; cut y hole entran. Una cara plana, xy, xz o yz |  |
| `at` | Centro de la base. Con `on`, [x, y] desde el centro de esa cara; sin él, [x, y, z] del diseño, o [x, y] con z = 0. Una lista de puntos la repite. [x, y], [x, y, z] o una lista de puntos |  |
| `dir` | Hacia dónde crece, si no hay `on`. Por defecto z. X, y, z, -x… o [x, y, z] |  |
| `turn` | Giro sobre su base. Ángulo | por defecto 0.0 |
| `lift` | Separa la base de su sitio, hacia donde crece; negativo la hunde. Longitud | por defecto 0.0 |
| `center` | La mitad a cada lado de su base. Palabra suelta, sin valor |  |

```
pie = add box [40, 60, 5] mm at [0, 0, 0]
redondo = keep cylinder d 44 mm h 20 mm at [0, 0, 0]
```

### `hole`
Agujero. M4 = de paso, el tornillo entra holgado; M4 tap = para roscarle el tornillo; o un diámetro. Sin `depth` atraviesa la primera pared.

| Campo | Qué es | |
|---|---|---|
| `d` | M4 (paso holgado) o un diámetro. Rosca M2…M12 o diámetro | obligatorio; sin nombre |
| `on` | Cara plana o plano donde se apoya. add sale de la cara; cut y hole entran. Una cara plana, xy, xz o yz |  |
| `at` | Centro de la base. Con `on`, [x, y] desde el centro de esa cara; sin él, [x, y, z] del diseño, o [x, y] con z = 0. Una lista de puntos la repite. [x, y], [x, y, z] o una lista de puntos |  |
| `dir` | Hacia dónde crece, si no hay `on`. Por defecto z. X, y, z, -x… o [x, y, z] |  |
| `depth` | Hondura. Longitud mayor que 0 |  |
| `all` | Atraviesa todas las paredes, no solo la primera. Palabra suelta, sin valor |  |
| `tap` | Diámetro para roscar. Palabra suelta, sin valor |  |
| `insert` | Para inserto térmico. Palabra suelta, sin valor |  |
| `nut` | Con hueco para la tuerca en la entrada. Palabra suelta, sin valor |  |
| `counterbore` | Con alojamiento para cabeza Allen. Palabra suelta, sin valor |  |
| `countersink` | Avellanado a 90°. Palabra suelta, sin valor |  |

Caras: `side`, la pared; `end`, el fondo, si no atraviesa; `seat`, el alojamiento de la cabeza o la tuerca.

```
pie = add box [40, 60, 5] mm at [0, 0, 0]
tornillos = hole M4 on pie.top at row([-12 mm, 0], [12 mm, 0], 2)
```

### `repeat`
Copia pasos en línea. `count` incluye el original.

| Campo | Qué es | |
|---|---|---|
| `steps` | Qué pasos se copian, unidos con +. Pasos anteriores, unidos con +, o all | obligatorio; sin nombre |
| `by` | Separación entre una y la siguiente. [x, y, z] con longitud | obligatorio |
| `count` | Cuántos en total. Número entero | obligatorio |

Caras: `[1].top`, las caras de cada copia, con su número desde 1; `top`, la misma cara en todas las copias.

```
pie = add box [60, 30, 5] mm at [0, 0, 0]
ranura = cut box [4, 20, 2] mm on pie.top at [-24, 0] mm
mas = repeat ranura by [8, 0, 0] mm count 7
```

### `spin`
Copia pasos alrededor de un eje. `count` incluye el original.

| Campo | Qué es | |
|---|---|---|
| `steps` | Qué pasos se copian, unidos con +. Pasos anteriores, unidos con +, o all | obligatorio; sin nombre |
| `count` | Cuántos en total. Número entero | obligatorio |
| `about` | Dirección del eje. X, y, z, -x… o [x, y, z] | por defecto (0, 0, 1) |
| `at` | Un punto del eje. [x, y, z] | por defecto (0.0, 0.0, 0.0) |
| `angle` | Ángulo que ocupan todas. Ángulo | por defecto 360.0 |

Caras: `[1].top`, las caras de cada copia, con su número desde 1; `top`, la misma cara en todas las copias.

```
disco = add cylinder d 60 mm h 5 mm at [0, 0, 0]
taladro = hole 5 mm on disco.top at [22, 0] mm
mas = spin taladro count 6
```

### `mirror`
Copia pasos, o toda la pieza con `all`, al otro lado de un plano.

| Campo | Qué es | |
|---|---|---|
| `steps` | Qué pasos se copian, unidos con +. Pasos anteriores, unidos con +, o all | obligatorio; sin nombre |
| `across` | xy, xz o yz. Xy, xz o yz | obligatorio |
| `shift` | Mueve el plano en su dirección. Longitud | por defecto 0.0 |

Caras: `[1].top`, las caras de cada copia, con su número desde 1; `top`, la misma cara en todas las copias.

```
pie = add box [60, 30, 5] mm at [0, 0, 0]
oreja = add cylinder d 10 mm h 12 mm on pie.top at [20, 0] mm
otra = mirror oreja across yz
```

## Piezas compradas y montajes

### `mount`
Punto de montaje con nombre sobre las caras de la pieza: axis (eje), face (cara de apoyo) o pattern (patrón de agujeros).

| Campo | Qué es | |
|---|---|---|
| `kind` | Qué punto es: axis, face o pattern. `axis` o `face` o `pattern` | obligatorio; sin nombre |
| `type` | Tipo de cara a buscar. `plane` o `cylinder` o `cone` o `sphere` o `torus` |  |
| `d` | Diámetro de una cara redonda. Longitud mayor que 0 |  |
| `at` | Un punto de la cara, del eje o del centro del patrón. [x, y, z] |  |
| `dir` | Normal de la cara plana o dirección del eje. X, y, z, -x… o [x, y, z] |  |

Caras: `axis`, la cara redonda del eje; `face`, la cara plana de apoyo; `pattern`, las caras de los agujeros del patrón.

```
pie = add box [40, 30, 10] mm at [0, 0, 0]
taladro = hole 5 mm on pie.top at [10, 0] mm
salida = mount axis d 5 mm dir -z
apoyo = mount face dir -z at [0, 0, 0] mm
```

### `pocket`
Hueco para alojar otra pieza anterior del conjunto, con la holgura declarada por lado.

| Campo | Qué es | |
|---|---|---|
| `piece` | Pieza anterior que se aloja. Nombre de otra pieza anterior del conjunto | obligatorio; sin nombre |
| `clearance` | Holgura por lado. Longitud | obligatorio |
| `at` | Dónde se lleva el origen de la pieza alojada. [x, y, z] |  |
| `turn` | Giro del hueco alrededor de Z. Ángulo | por defecto 0.0 |

Caras: `wall`, las caras del hueco.

```
assembly "Prueba" {
  piece pin "Pin" { c = add cylinder d 10 mm h 20 mm at [0, 0, 0] }
  piece base "Base" { b = add box [40, 40, 30] mm at [0, 0, 0]
    h = pocket pin clearance 1 mm }
  place pin at [0, 0, 0]
  place base at [0, 0, 0]
}
```

### `pattern`
Taladra en esta pieza el patrón de agujeros de un punto de montaje de otra pieza anterior, con el diámetro de paso que se dé.

| Campo | Qué es | |
|---|---|---|
| `of` | Pieza.punto, un punto de montaje de tipo pattern. Pieza.punto, un punto de montaje de otra pieza anterior | obligatorio; sin nombre |
| `d` | Diámetro de paso (M3 = de paso, o un diámetro). Rosca M2…M12 o diámetro | obligatorio |

Caras: `side`, la pared de cada agujero; `mouth`, las bocas.

```
assembly "Prueba" {
  piece servo "Servo" {
    c = add box [40, 20, 30] mm at [0, 0, 0]
    agujeros = cut cylinder d 3.2 mm h 40 mm at [[-10, -5, 0], [10, -5, 0], [-10, 5, 0], [10, 5, 0]] mm
    tornillos = mount pattern d 3.2 mm dir z
  }
  piece soporte "Soporte" {
    placa = add box [60, 40, 8] mm at [0, 0, -8 mm]
    taladros = pattern servo.tornillos d M3
  }
  place servo at [0, 0, 0]
  place soporte at [0, 0, 0]
}
```

## Formas

### `box`
Caja. El tercer valor es el alto.

| Campo | Qué es | |
|---|---|---|
| `size` | [x, y, alto]. [x, y, z] | obligatorio; sin nombre |
| `r` | Radio de las cuatro esquinas verticales. Longitud mayor que 0 |  |

Caras: `start`, la base, donde se apoya; `end`, la del otro extremo (en un corte, el fondo); `sides`, todas las de alrededor; `side[0]`, delante, derecha, detrás e izquierda, de 0 a 3; `corner[0]`, cada esquina redondeada.

```
pie = add box [40, 60, 5] mm at [0, 0, 0]
```

### `cylinder`
Cilindro.

| Campo | Qué es | |
|---|---|---|
| `d` | Diámetro. Longitud mayor que 0 | obligatorio; sin nombre |
| `h` | Alto, o hondura en un corte. Un corte sin h atraviesa todo. Longitud mayor que 0 |  |

Caras: `start`, la base, donde se apoya; `end`, la del otro extremo (en un corte, el fondo); `sides`, todas las de alrededor; `side`, la pared redonda.

```
eje = add cylinder d 8 mm h 30 mm at [0, 0, 0]
```

### `cone`
Cono, o tronco de cono con d2 > 0.

| Campo | Qué es | |
|---|---|---|
| `d` | Diámetro de la base. Longitud mayor que 0 | obligatorio |
| `d2` | Diámetro del otro extremo. Longitud | por defecto 0.0 |
| `h` | Alto, o hondura en un corte. Un corte sin h atraviesa todo. Longitud mayor que 0 |  |

Caras: `start`, la base, donde se apoya; `end`, la del otro extremo (en un corte, el fondo); `sides`, todas las de alrededor; `side`, la pared inclinada.

```
punta = add cone d 20 mm d2 8 mm h 15 mm at [0, 0, 0]
```

### `sphere`
Esfera, con el centro en su sitio.

| Campo | Qué es | |
|---|---|---|
| `d` | Diámetro. Longitud mayor que 0 | obligatorio; sin nombre |

Caras: `sides`, su superficie; `side`, lo mismo.

```
bola = add sphere 20 mm at [0, 0, 10] mm
```

### `prism`
Prisma regular.

| Campo | Qué es | |
|---|---|---|
| `sides` | Cuántos lados. Número entero | obligatorio |
| `across` | Medida entre caras opuestas. Longitud mayor que 0 | obligatorio |
| `h` | Alto, o hondura en un corte. Un corte sin h atraviesa todo. Longitud mayor que 0 |  |

Caras: `start`, la base, donde se apoya; `end`, la del otro extremo (en un corte, el fondo); `sides`, todas las de alrededor; `side[0]`, cada lado, contando desde 0; `corner[0]`, cada esquina redondeada.

```
tuerca = add prism sides 6 across 13 mm h 6 mm at [0, 0, 0]
```

### `slot`
Barra de puntas redondas; en un corte, una ranura.

| Campo | Qué es | |
|---|---|---|
| `length` | Largo total, con las puntas. Longitud mayor que 0 | obligatorio |
| `width` | Ancho. Longitud mayor que 0 | obligatorio |
| `h` | Alto, o hondura en un corte. Un corte sin h atraviesa todo. Longitud mayor que 0 |  |

Caras: `start`, la base, donde se apoya; `end`, la del otro extremo (en un corte, el fondo); `sides`, todas las de alrededor; `side[0]`, cada lado, contando desde 0; `corner[0]`, cada esquina redondeada.

```
bloque = add box [40, 20, 6] mm at [0, 0, 0]
ranura = cut slot length 20 mm width 5 mm on bloque.top
```

### `profile`
Contorno levantado. Un tercer valor redondea esa esquina.

| Campo | Qué es | |
|---|---|---|
| `points` | Los puntos, recorriendo el borde. Lista de [x, y] o [x, y, radio] | obligatorio; sin nombre |
| `h` | Alto, o hondura en un corte. Un corte sin h atraviesa todo. Longitud mayor que 0 |  |
| `smooth` | Pasa por los puntos con una sola curva suave cerrada. Palabra suelta, sin valor |  |

Caras: `start`, la base, donde se apoya; `end`, la del otro extremo (en un corte, el fondo); `sides`, todas las de alrededor; `side[0]`, el lado del punto 0 al 1, y así; `corner[0]`, cada esquina redondeada.

```
perfil = add profile [[0, 0], [30, 0], [30, 5], [5, 5, 3], [5, 30], [0, 30]] mm h 20 mm on xz
```

### `revolve`
Torneado: un contorno [radio, alto], o un dibujo plano, que gira sobre su eje.

| Campo | Qué es | |
|---|---|---|
| `points` | Los puntos [radio, alto], o un dibujo plano. Lista de [x, y] o un dibujo plano | obligatorio; sin nombre |
| `angle` | Cuánto gira. Ángulo | por defecto 360.0 |

Caras: `sides`, todas.

```
pomo = add revolve [[0, 0], [12, 0], [15, 10, 3], [0, 20]] mm at [0, 0, 0]
```

### `loft`
Transición de varios contornos, con guías.

| Campo | Qué es | |
|---|---|---|
| `points` | Contorno de la base. Uno o varios contornos [x, y], o dibujos planos | obligatorio |
| `to` | Contorno o contornos del otro extremo. Uno o varios contornos [x, y], o dibujos planos | obligatorio |
| `levels` | Altura de cada contorno de `to`; la última es h. Lista de alturas, de menor a mayor |  |
| `guides` | Caminos [x, y, z] de guía, de abajo arriba. Lista de caminos [x, y, z] de guía |  |
| `h` | Alto, o hondura en un corte. Un corte sin h atraviesa todo. Longitud mayor que 0 |  |

Caras: `start`, la base, donde se apoya; `end`, la del otro extremo (en un corte, el fondo); `sides`, todas las de alrededor.

```
tolva = add loft points [[-20, -20], [20, -20], [20, 20], [-20, 20]] mm to [[-8, -8], [8, -8], [8, 8], [-8, 8]] mm h 30 mm at [0, 0, 0]
```

### `ovals`
Piel lisa por óvalos a varias alturas: mango, botella.

| Campo | Qué es | |
|---|---|---|
| `of` | Cada óvalo: [altura, ancho x, ancho y], o con su centro, [altura, ancho x, ancho y, x, y]. Lista de óvalos [altura, ancho x, ancho y] | obligatorio; sin nombre |

Caras: `start`, la base, donde se apoya; `end`, la del otro extremo (en un corte, el fondo); `sides`, todas las de alrededor; `side`, la piel.

```
mango = add ovals [[0, 30, 24], [90, 32, 26]] mm at [0, 0, 0]
```

### `text`
Letras en relieve, o grabadas con cut.

| Campo | Qué es | |
|---|---|---|
| `say` | Lo que dice. Texto entre comillas | obligatorio; sin nombre |
| `size` | Alto de las mayúsculas. Longitud mayor que 0 | obligatorio |
| `font` | Tipo de letra. Texto entre comillas | por defecto Arial |
| `h` | Alto, o hondura en un corte. Un corte sin h atraviesa todo. Longitud mayor que 0 |  |

Caras: `sides`, los bordes de las letras; `end`, su cara de arriba.

```
placa = add box [50, 20, 3] mm at [0, 0, 0]
rotulo = add text "AGENT" size 6 mm h 1 mm on placa.top
```

### `screw`
Tornillo métrico comprado, rosca lisa. Su sitio es donde apoya la cabeza; la caña entra hacia abajo (flat y none: a ras).

| Campo | Qué es | |
|---|---|---|
| `size` | Rosca. Rosca M2…M12 | obligatorio; sin nombre |
| `length` | Largo bajo la cabeza; en flat y none, el total. Longitud mayor que 0 | obligatorio |
| `head` | Cabeza: Allen cilíndrica, abombada, avellanada, hexagonal o sin cabeza. `socket` o `button` o `flat` o `hex` o `none` | por defecto socket |
| `tapped` | Caña con el diámetro del agujero de roscar, para que quepa en un agujero roscado o piloto sin contar como choque. Palabra suelta, sin valor |  |

Caras: `seat`, donde apoya la cabeza; `top`, arriba de la cabeza; `head`, el contorno de la cabeza; `side`, la caña; `end`, la punta; `drive`, el fondo de la llave.

```
tornillo = add screw M4 length 12 mm at [0, 0, 0]
```

### `nut`
Tuerca hexagonal comprada, con el agujero liso al diámetro de la rosca.

| Campo | Qué es | |
|---|---|---|
| `size` | Rosca. Rosca M2…M12 | obligatorio; sin nombre |
| `lock` | Autoblocante, más alta. Palabra suelta, sin valor |  |

Caras: `start`, la base; `end`, la de arriba; `sides`, las de la llave; `bore`, el agujero.

```
tuerca = add nut M4 at [0, 0, 0]
```

### `insert`
Inserto metálico roscado para plástico, comprado; se mete en caliente en un `hole … insert`. Su sitio es la boca del agujero, a ras, y entra hacia abajo.

| Campo | Qué es | |
|---|---|---|
| `size` | Rosca. Rosca M2…M12 | obligatorio; sin nombre |

Caras: `start`, la cara plana, a ras; `end`, la de dentro; `sides`, el moleteado; `bore`, el agujero.

```
inserto = add insert M3 at [0, 0, 0]
```

### `washer`
Arandela plana comprada.

| Campo | Qué es | |
|---|---|---|
| `size` | Rosca. Rosca M2…M12 | obligatorio; sin nombre |

Caras: `start`, la base; `end`, la de arriba; `sides`, el canto; `bore`, el agujero.

```
arandela = add washer M4 at [0, 0, 0]
```

### `gear`
Engranaje de evolvente; diámetro de paso = `module` por `teeth`. `rack` cremallera, `internal` corona, `helix` helicoidal, `bevel` cónico; `shift` evita el socavado.

| Campo | Qué es | |
|---|---|---|
| `module` | Módulo: el diámetro de paso es el módulo por los dientes. Longitud mayor que 0 | obligatorio |
| `teeth` | Cuántos dientes. Número entero | obligatorio |
| `h` | Ancho: lo que mide de largo el diente. En un corte, sin h atraviesa todo. Longitud mayor que 0 |  |
| `pressure` | Ángulo de presión. Ángulo | por defecto 20.0 |
| `gap` | Holgura: lo que se estrecha cada diente en el círculo de paso, la mitad por cada flanco. Longitud | por defecto 0.0 |
| `shift` | Desplazamiento de perfil, en módulos: con pocos dientes evita el socavado. Número sin unidad | por defecto 0.0 |
| `bore` | Diámetro del agujero del eje. Sin él, maciza. Longitud mayor que 0 |  |
| `internal` | Corona interior: los dientes miran al centro y `outer` es su diámetro de fuera. Palabra suelta, sin valor |  |
| `outer` | Diámetro de fuera de una corona interior. Longitud mayor que 0 |  |
| `rack` | Cremallera: la línea de paso es el eje X y los dientes miran a +Y. Palabra suelta, sin valor |  |
| `back` | Cremallera o cónico: alto del cuerpo bajo el fondo de los dientes. Sin él, dos módulos. Longitud mayor que 0 |  |
| `helix` | Ángulo de la hélice; + a derechas, − a izquierdas. Dos ruedas exteriores llevan signos contrarios; corona y piñón, el mismo. Ángulo | por defecto 0.0 |
| `herringbone` | Con `helix`: en espiga, media altura a cada lado. No empuja a lo largo del eje. Palabra suelta, sin valor |  |
| `bevel` | Cónico: cuántos dientes tiene la otra rueda. `h` es el largo del diente y `module`, el de fuera. Número entero |  |
| `axes` | Cónico: ángulo entre los dos ejes. Ángulo | por defecto 90.0 |

Caras: `start`, la base, donde se apoya; `end`, la cara de arriba (en un corte, el fondo); `sides`, los flancos, las puntas y el fondo entre dientes; `bore`, la pared del agujero del eje; `outer`, la pared de fuera de una corona interior.

```
rueda = add gear module 2 mm teeth 20 h 8 mm bore 6 mm at [0, 0, 0]
```

### `tube`
Tubo o barra: sigue un recorrido, con las curvas redondeadas.

| Campo | Qué es | |
|---|---|---|
| `path` | Los puntos del recorrido. Lista de [x, y, z] | obligatorio; sin nombre |
| `d` | Diámetro exterior: uno, dos (del principio al final) o uno por punto. Una medida o una lista de medidas | obligatorio |
| `hole` | Diámetro del hueco, escrito como `d`. Sin él, macizo. Una medida o una lista de medidas |  |
| `bend` | Radio de las curvas del recorrido. Sin él, el diámetro del tubo. Longitud |  |

Caras: `start`, la boca por donde empieza el recorrido; `end`, la del otro extremo; `sides`, las de fuera; `side[0]`, la pared de cada tramo del recorrido, contando desde 0; `bore`, la pared de dentro del hueco.

```
asa = add tube [[0, 0, 0], [0, 0, 40], [40, 0, 40]] mm d 8 mm at [0, 0, 0]
```

### `sweep`
Barrido: un contorno, o un dibujo plano, que sigue un recorrido, como el de un tubo.

| Campo | Qué es | |
|---|---|---|
| `points` | El contorno, como en profile, o un dibujo plano. Lista de [x, y] o un dibujo plano | obligatorio; sin nombre |
| `path` | Los puntos del recorrido. Lista de [x, y, z] | obligatorio |
| `bend` | Radio de las curvas del recorrido. Sin él, el doble del punto más alejado del contorno. Longitud |  |

Caras: `start`, la boca por donde empieza el recorrido; `end`, la del otro extremo; `sides`, las de fuera; `side[0]`, la pared de cada tramo del recorrido, contando desde 0.

```
barra = add sweep [[-4, -2], [4, -2], [4, 2], [-4, 2]] mm path [[0, 0, 0], [0, 0, 30], [30, 0, 30]] mm bend 12 mm at [0, 0, 0]
```

### `coil`
Muelle: hélice de sección redonda.

| Campo | Qué es | |
|---|---|---|
| `d` | Diámetro exterior de la hélice. Longitud mayor que 0 | obligatorio; sin nombre |
| `pitch` | Paso, lo que sube cada vuelta. Longitud mayor que 0 | obligatorio |
| `turns` | Cuántas vueltas da. Número sin unidad | obligatorio |
| `wire` | Diámetro del hilo. Longitud mayor que 0 | obligatorio |

Caras: `start`, la boca por donde empieza el recorrido; `end`, la del otro extremo; `sides`, las de fuera; `side[0]`, la pared de cada tramo del recorrido, contando desde 0.

```
muelle = add coil 20 mm pitch 4 mm turns 6.5 wire 2 mm at [0, 0, 0]
```

### `strand`
Pieza alargada: un perfil que sigue un recorrido. Banda, hilo, cuerda, manguera, junta, asa, moldura. Forma fija: no se estira.

| Campo | Qué es | |
|---|---|---|
| `kind` | El perfil: round (d); tube (d, wall); flat (wide, thick); oval (wide, thick); square (wide); rect (wide, thick); hex (wide); dshape (wide, high); channel (wide, high, wall); angle (wide, high, wall); rope (d). `round` o `tube` o `flat` o `oval` o `square` o `rect` o `hex` o `dshape` o `channel` o `angle` o `rope` | sin nombre |
| `through` | Por dónde pasa, con una curva suave. En un conjunto, también caras y agujeros de otras piezas (pieza.paso.cara) y around(pieza.paso.cara) para rodear una polea. Lista de [x, y, z], caras (pieza.paso.cara), spot(…) y around(…) | obligatorio |
| `profile` | En vez de un perfil de la lista, un dibujo plano: su [0, 0] va por el recorrido, x a la derecha e y arriba. Un dibujo plano anterior |  |
| `d` | Diámetro. Como todas estas medidas: una, dos (principio y final) o una por punto. Una medida o una lista de medidas |  |
| `wide` | Ancho. Una medida o una lista de medidas |  |
| `thick` | Grosor. Una medida o una lista de medidas |  |
| `high` | Alto. Una medida o una lista de medidas |  |
| `wall` | Pared. Una medida o una lista de medidas |  |
| `r` | Radio de los cantos de flat, rect y square. Longitud |  |
| `strands` | Cabos de la cuerda. Sin él, 3. Número entero |  |
| `pitch` | Lo que avanza la cuerda en una vuelta. Longitud mayor que 0 |  |
| `closed` | Cierra el recorrido sobre su primer punto. Palabra suelta, sin valor |  |
| `bend` | Rectas con esquinas de este radio, en vez de una curva. Longitud |  |
| `up` | Hacia dónde mira el lado ancho (la y del perfil). Sin él, una cinta dobla por su lado fácil. X, y, z, -x… o [x, y, z] |  |
| `edge` | De canto: el perfil girado 90°. Palabra suelta, sin valor |  |
| `twist` | Torsión: el total, o una por punto. Un ángulo o una lista de ángulos |  |
| `length` | Largo que debe medir: la curva se adapta entre sus extremos. Longitud mayor que 0 |  |
| `head` | Cómo empieza: recto, redondeado o en punta. Cuenta en el largo. `flat` o `round` o `point` | por defecto flat |
| `tail` | Cómo acaba. `flat` o `round` o `point` | por defecto flat |
| `hang` | Cuelga entre dos extremos con ese `length`. Aproximado. Palabra suelta, sin valor |  |

Caras: `start`, la boca por donde empieza; `end`, la del otro extremo; `sides`, las de fuera; `bore`, la pared de dentro de tube; `over`, el lado ancho que mira a `up`; `under`, el contrario; `edge`, los cantos; `side[0]`, cada lado de un dibujo, un hex o una cuerda.

```
correa = add strand flat wide 20 mm thick 2 mm through [[0, 0, 0], [40, 0, 25], [80, 0, 0]] mm
```

## Dibujos

### `rect`
Rectángulo. Con `r` redondea sus esquinas.

| Campo | Qué es | |
|---|---|---|
| `size` | [ancho, alto]. [x, y] | obligatorio; sin nombre |
| `r` | Radio de las cuatro esquinas. Longitud mayor que 0 |  |
| `at` | Centro, en los ejes del dibujo; una lista lo repite. Por defecto [0, 0]. [x, y] o una lista de [x, y] |  |
| `turn` | Giro sobre su origen. Ángulo | por defecto 0.0 |

Tramos: `side[0]`, delante, derecha, detrás e izquierda, de 0 a 3; `corner[0]`, cada esquina redondeada con un arco.

```
base = rect [80, 50] mm r 4 mm at [0, 0]
```

### `circle`
Círculo.

| Campo | Qué es | |
|---|---|---|
| `d` | Diámetro. Longitud mayor que 0 | obligatorio; sin nombre |
| `at` | Centro, en los ejes del dibujo; una lista lo repite. Por defecto [0, 0]. [x, y] o una lista de [x, y] |  |
| `turn` | Giro sobre su origen. Ángulo | por defecto 0.0 |

Tramos: `side[0]`, su único tramo.

```
hueco = circle d 8 mm at [20, 0] mm
```

### `polygon`
Polígono regular, por su medida entre caras opuestas.

| Campo | Qué es | |
|---|---|---|
| `sides` | Cuántos lados. Número entero | obligatorio |
| `across` | Medida entre caras opuestas. Longitud mayor que 0 | obligatorio |
| `at` | Centro, en los ejes del dibujo; una lista lo repite. Por defecto [0, 0]. [x, y] o una lista de [x, y] |  |
| `turn` | Giro sobre su origen. Ángulo | por defecto 0.0 |

Tramos: `side[0]`, cada tramo del borde, contando desde 0; `corner[0]`, cada esquina redondeada con un arco.

```
tuerca = polygon sides 6 across 20 mm
```

### `capsule`
Ranura de puntas redondas.

| Campo | Qué es | |
|---|---|---|
| `length` | Largo total, con las puntas. Longitud mayor que 0 | obligatorio |
| `width` | Ancho. Longitud mayor que 0 | obligatorio |
| `at` | Centro, en los ejes del dibujo; una lista lo repite. Por defecto [0, 0]. [x, y] o una lista de [x, y] |  |
| `turn` | Giro sobre su origen. Ángulo | por defecto 0.0 |

Tramos: `side[0]`, delante, punta derecha, detrás y punta izquierda, de 0 a 3.

```
ranura = capsule length 30 mm width 8 mm at [10, 0] mm
```

### `trace`
Trazado de rectas y arcos: un tercer valor en un punto redondea su esquina.

| Campo | Qué es | |
|---|---|---|
| `points` | Los puntos [x, y], recorriendo el borde. Lista de [x, y] o [x, y, radio] | obligatorio; sin nombre |
| `at` | Centro, en los ejes del dibujo; una lista lo repite. Por defecto [0, 0]. [x, y] o una lista de [x, y] |  |
| `turn` | Giro sobre su origen. Ángulo | por defecto 0.0 |

Tramos: `side[0]`, cada tramo del borde, contando desde 0; `corner[0]`, cada esquina redondeada con un arco.

```
pieza = trace [[0, 0], [60, 0], [60, 20, 6], [20, 20], [20, 50], [0, 50]] mm
```

### `svg`
Contorno de un trazado SVG: el texto de su atributo `d`, o un SVG entero con sus figuras.

| Campo | Qué es | |
|---|---|---|
| `data` | El texto del trazado o del SVG. Una medida sin unidad es 1 mm; se ve como en pantalla, con su y hacia abajo. Texto largo entre comillas | obligatorio; sin nombre |
| `center` | Pone el centro del dibujo en `at`, en vez de su propio origen. Palabra suelta, sin valor |  |
| `at` | Centro, en los ejes del dibujo; una lista lo repite. Por defecto [0, 0]. [x, y] o una lista de [x, y] |  |
| `turn` | Giro sobre su origen. Ángulo | por defecto 0.0 |

Tramos: `side[0]`, cada tramo del borde, contando desde 0; `corner[0]`, cada esquina redondeada con un arco.

```
marca = svg "M 0 0 L 30 0 A 8 8 0 0 1 30 16 L 0 16 Z" at [0, 0]
```

### `dxf`
Contorno de un DXF de texto, dado por su contenido: LINE, ARC, CIRCLE, LWPOLYLINE, POLYLINE, ELLIPSE y SPLINE.

| Campo | Qué es | |
|---|---|---|
| `data` | El texto del archivo DXF. Texto largo entre comillas | obligatorio; sin nombre |
| `center` | Pone el centro del dibujo en `at`, en vez de su propio origen. Palabra suelta, sin valor |  |
| `at` | Centro, en los ejes del dibujo; una lista lo repite. Por defecto [0, 0]. [x, y] o una lista de [x, y] |  |
| `turn` | Giro sobre su origen. Ángulo | por defecto 0.0 |

Tramos: `side[0]`, cada tramo del borde, contando desde 0; `corner[0]`, cada esquina redondeada con un arco.

```
contorno = dxf contenido
```

### `join`
Une dos dibujos planos en uno.

| Campo | Qué es | |
|---|---|---|
| `first` | Un dibujo. Un dibujo plano anterior | obligatorio; sin nombre |
| `second` | El otro dibujo. Un dibujo plano anterior | obligatorio; sin nombre |
| `at` | Centro, en los ejes del dibujo; una lista lo repite. Por defecto [0, 0]. [x, y] o una lista de [x, y] |  |
| `turn` | Giro sobre su origen. Ángulo | por defecto 0.0 |

Tramos: `side[0]`, cada tramo del borde, contando desde 0; `corner[0]`, cada esquina redondeada con un arco.

```
cuerpo = rect [80, 50] mm
oreja = circle d 30 mm at [40, 0] mm
forma = join cuerpo oreja
```

### `minus`
Resta un dibujo plano a otro.

| Campo | Qué es | |
|---|---|---|
| `first` | Un dibujo. Un dibujo plano anterior | obligatorio; sin nombre |
| `second` | El otro dibujo. Un dibujo plano anterior | obligatorio; sin nombre |
| `at` | Centro, en los ejes del dibujo; una lista lo repite. Por defecto [0, 0]. [x, y] o una lista de [x, y] |  |
| `turn` | Giro sobre su origen. Ángulo | por defecto 0.0 |

Tramos: `side[0]`, cada tramo del borde, contando desde 0; `corner[0]`, cada esquina redondeada con un arco.

```
forma = rect [80, 50] mm
taladro = circle d 10 mm at [20, 0] mm
huecos = minus forma taladro
```

### `common`
Deja solo lo que dos dibujos planos tienen en común.

| Campo | Qué es | |
|---|---|---|
| `first` | Un dibujo. Un dibujo plano anterior | obligatorio; sin nombre |
| `second` | El otro dibujo. Un dibujo plano anterior | obligatorio; sin nombre |
| `at` | Centro, en los ejes del dibujo; una lista lo repite. Por defecto [0, 0]. [x, y] o una lista de [x, y] |  |
| `turn` | Giro sobre su origen. Ángulo | por defecto 0.0 |

Tramos: `side[0]`, cada tramo del borde, contando desde 0; `corner[0]`, cada esquina redondeada con un arco.

```
forma = rect [80, 50] mm
plantilla = circle d 40 mm
cruce = common forma plantilla
```

### `fillet`
Redondea las esquinas de un dibujo plano. Con `concave`, las de dentro.

| Campo | Qué es | |
|---|---|---|
| `of` | El dibujo plano. Un dibujo plano anterior | obligatorio; sin nombre |
| `size` | Radio de las esquinas. Longitud mayor que 0 | obligatorio; sin nombre |
| `concave` | Redondea los rincones de dentro en vez de los de fuera. Palabra suelta, sin valor |  |
| `at` | Centro, en los ejes del dibujo; una lista lo repite. Por defecto [0, 0]. [x, y] o una lista de [x, y] |  |
| `turn` | Giro sobre su origen. Ángulo | por defecto 0.0 |

Tramos: `side[0]`, cada tramo del borde, contando desde 0; `corner[0]`, cada arco nuevo.

```
cuerpo = rect [80, 50] mm
suave = fillet cuerpo 4 mm
```

### `offset`
Aparta el borde de un dibujo plano: + hacia fuera, − hacia dentro. Las esquinas de fuera toman arcos del radio.

| Campo | Qué es | |
|---|---|---|
| `of` | El dibujo plano. Un dibujo plano anterior | obligatorio; sin nombre |
| `by` | Cuánto se aparta el borde: + hacia fuera, − hacia dentro. Longitud | obligatorio; sin nombre |
| `at` | Centro, en los ejes del dibujo; una lista lo repite. Por defecto [0, 0]. [x, y] o una lista de [x, y] |  |
| `turn` | Giro sobre su origen. Ángulo | por defecto 0.0 |

Tramos: `side[0]`, cada tramo del borde, contando desde 0; `corner[0]`, cada esquina redondeada con un arco.

```
cuerpo = rect [80, 50] mm
mayor = offset cuerpo by 2 mm
```

### `constrain`
Fija relaciones entre los tramos y puntos de un dibujo plano y da la solución más cercana al dibujo escrito.

| Campo | Qué es | |
|---|---|---|
| `of` | El dibujo plano. Un dibujo plano anterior | obligatorio; sin nombre |
| `relations` | Lista de relaciones: horizontal, vertical, parallel, perpendicular, tangent, equal, coincident, distance, angle, radius y symmetry. Lista de relaciones entre tramos y puntos: [horizontal(side[0]), distance(side[0], 40 mm)] | obligatorio; sin nombre |
| `at` | Centro, en los ejes del dibujo; una lista lo repite. Por defecto [0, 0]. [x, y] o una lista de [x, y] |  |
| `turn` | Giro sobre su origen. Ángulo | por defecto 0.0 |

Tramos: `side[0]`, cada tramo del borde, contando desde 0; `corner[0]`, cada esquina redondeada con un arco.

```
raw  = trace [[0, 0], [51, 2], [49, 31], [-2, 28]] mm
base = constrain raw [horizontal(side[0]), vertical(side[1]), horizontal(side[2]), vertical(side[3]), coincident(side[0].start, origin), distance(side[0], 50 mm), distance(side[1], 30 mm)]
```

## Superficies

### `skin`
Superficie abierta que une varios contornos, con guías opcionales.

| Campo | Qué es | |
|---|---|---|
| `contours` | Los contornos, el primero abajo: puntos [x, y] o dibujos planos. Uno o varios contornos [x, y], o dibujos planos | obligatorio; sin nombre |
| `h` | Alto total. Longitud mayor que 0 | obligatorio |
| `levels` | Altura de cada contorno después del primero; la última es h. Lista de alturas, de menor a mayor |  |
| `guides` | Caminos [x, y, z] de guía, de abajo arriba. Lista de caminos [x, y, z] de guía |  |

```
base = rect [40, 30] mm r 4 mm
boca = circle d 20 mm
piel = skin [base, boca] h 20 mm
plato = add thicken piel by 2 mm at [0, 0, 0]
```

### `heightmap`
Sólido que pasa por una rejilla de alturas, con base plana en z=0.

| Campo | Qué es | |
|---|---|---|
| `heights` | Alturas por filas (y) y columnas (x). Rejilla de alturas: una lista de filas | obligatorio; sin nombre |
| `size` | [ancho, fondo] en planta. [x, y] | obligatorio |

Caras: `surface`, la cara de arriba; `bottom`, la base plana; `sides`, las cuatro paredes; `side[0]`, delante, derecha, detrás e izquierda, de 0 a 3.

```
colina = add heightmap [[1, 2, 1], [2, 3, 2], [1, 2, 1]] mm size [40, 30] mm at [0, 0, 0]
```

### `thicken`
Da grosor a una superficie y la cierra en un sólido.

| Campo | Qué es | |
|---|---|---|
| `surface` | La superficie a engrosar. Una superficie anterior, por su nombre | obligatorio; sin nombre |
| `by` | Grosor; positivo hacia su normal, negativo al otro lado. Longitud | obligatorio |

Caras: `skin`, la superficie original; `offset`, la desplazada; `rim`, los cantos que cierran el grosor.

```
base = rect [40, 30] mm r 4 mm
boca = circle d 20 mm
piel = skin [base, boca] h 20 mm
placa = add thicken piel by 2 mm at [0, 0, 0]
```

## Esculpir

### `blob`
Funde una masa: una bola, un elipsoide, un recorrido o cualquier forma de `add`.

| Campo | Qué es | |
|---|---|---|
| `on` | Cara plana o plano donde se apoya. add sale de la cara; cut y hole entran. Una cara plana, xy, xz o yz |  |
| `at` | Centro de la base. Con `on`, [x, y] desde el centro de esa cara; sin él, [x, y, z] del diseño, o [x, y] con z = 0. Una lista de puntos la repite. [x, y], [x, y, z] o una lista de puntos |  |
| `dir` | Hacia dónde crece, si no hay `on`. Por defecto z. X, y, z, -x… o [x, y, z] |  |
| `turn` | Giro sobre su base. Ángulo | por defecto 0.0 |
| `lift` | Separa la base de su sitio, hacia donde crece; negativo la hunde. Longitud | por defecto 0.0 |
| `side` | En vez de `at`: desde qué lado se mira la pieza. El punto cae sobre la piel y la sigue si cambia de medidas. X, y, z, -x… o [x, y, z] |  |
| `along` | Con `side`: a qué parte del largo, de 0 a 1, o varias. Sin él, 0.5. De 0 a 1, o una lista: 0.7 o [0.2, 0.5, 0.8] |  |
| `axis` | Con `side`: hacia dónde se mide el largo. Sin él, z. `x` o `y` o `z` |  |
| `shift` | Con `side`: cuánto se aparta del centro, a la derecha de quien mira. Longitud | por defecto 0.0 |
| `soft` | Radio del empalme con lo que ya hay. 0 deja la arista viva. Longitud | por defecto 0.0 |
| `mirror` | Repite también al otro lado del plano x = 0, y = 0 o z = 0. `x` o `y` o `z` |  |
| `detail` | Lado de la celda de la malla, en mm. Solo en el primer `blob`; sin él sale del tamaño. Longitud mayor que 0 |  |

```
cuerpo = blob sphere 40 mm at [0, 0, 20] mm
cabeza = blob sphere 24 mm at [0, -8, 44] mm soft 6 mm
```

### `carve`
Quita una masa, con el borde redondeado si lleva `soft`.

| Campo | Qué es | |
|---|---|---|
| `on` | Cara plana o plano donde se apoya. add sale de la cara; cut y hole entran. Una cara plana, xy, xz o yz |  |
| `at` | Centro de la base. Con `on`, [x, y] desde el centro de esa cara; sin él, [x, y, z] del diseño, o [x, y] con z = 0. Una lista de puntos la repite. [x, y], [x, y, z] o una lista de puntos |  |
| `dir` | Hacia dónde crece, si no hay `on`. Por defecto z. X, y, z, -x… o [x, y, z] |  |
| `turn` | Giro sobre su base. Ángulo | por defecto 0.0 |
| `lift` | Separa la base de su sitio, hacia donde crece; negativo la hunde. Longitud | por defecto 0.0 |
| `side` | En vez de `at`: desde qué lado se mira la pieza. El punto cae sobre la piel y la sigue si cambia de medidas. X, y, z, -x… o [x, y, z] |  |
| `along` | Con `side`: a qué parte del largo, de 0 a 1, o varias. Sin él, 0.5. De 0 a 1, o una lista: 0.7 o [0.2, 0.5, 0.8] |  |
| `axis` | Con `side`: hacia dónde se mide el largo. Sin él, z. `x` o `y` o `z` |  |
| `shift` | Con `side`: cuánto se aparta del centro, a la derecha de quien mira. Longitud | por defecto 0.0 |
| `soft` | Radio del empalme con lo que ya hay. 0 deja la arista viva. Longitud | por defecto 0.0 |
| `mirror` | Repite también al otro lado del plano x = 0, y = 0 o z = 0. `x` o `y` o `z` |  |
| `detail` | Lado de la celda de la malla, en mm. Solo en el primer `blob`; sin él sale del tamaño. Longitud mayor que 0 |  |

```
cuerpo = blob sphere 40 mm at [0, 0, 20] mm
cuenca = carve sphere 14 mm at [0, -20, 26] mm soft 3 mm
```

### `swell`
Infla: saca la superficie a lo largo de su normal, con caída suave.

| Campo | Qué es | |
|---|---|---|
| `at` | Punto [x, y, z] donde actúa, o varios: uno por copia. [x, y], [x, y, z] o una lista de puntos |  |
| `path` | Recorrido [x, y, z] a lo largo del que actúa. Lista de [x, y, z] |  |
| `r` | Radio de la zona. Longitud mayor que 0 | obligatorio |
| `side` | En vez de `at`: desde qué lado se mira la pieza. El punto cae sobre la piel y la sigue si cambia de medidas. X, y, z, -x… o [x, y, z] |  |
| `along` | Con `side`: a qué parte del largo, de 0 a 1, o varias. Sin él, 0.5. De 0 a 1, o una lista: 0.7 o [0.2, 0.5, 0.8] |  |
| `axis` | Con `side`: hacia dónde se mide el largo. Sin él, z. `x` o `y` o `z` |  |
| `shift` | Con `side`: cuánto se aparta del centro, a la derecha de quien mira. Longitud | por defecto 0.0 |
| `mirror` | Repite también al otro lado del plano x = 0, y = 0 o z = 0. `x` o `y` o `z` |  |
| `by` | Cuánto sale en el centro. Longitud mayor que 0 | obligatorio |

```
cuerpo = blob sphere 40 mm at [0, 0, 20] mm
bulto = swell at [0, -20, 20] mm r 10 mm by 3 mm
```

### `dent`
Hunde: mete la superficie a lo largo de su normal. Un apoyo para un dedo.

| Campo | Qué es | |
|---|---|---|
| `at` | Punto [x, y, z] donde actúa, o varios: uno por copia. [x, y], [x, y, z] o una lista de puntos |  |
| `path` | Recorrido [x, y, z] a lo largo del que actúa. Lista de [x, y, z] |  |
| `r` | Radio de la zona. Longitud mayor que 0 | obligatorio |
| `side` | En vez de `at`: desde qué lado se mira la pieza. El punto cae sobre la piel y la sigue si cambia de medidas. X, y, z, -x… o [x, y, z] |  |
| `along` | Con `side`: a qué parte del largo, de 0 a 1, o varias. Sin él, 0.5. De 0 a 1, o una lista: 0.7 o [0.2, 0.5, 0.8] |  |
| `axis` | Con `side`: hacia dónde se mide el largo. Sin él, z. `x` o `y` o `z` |  |
| `shift` | Con `side`: cuánto se aparta del centro, a la derecha de quien mira. Longitud | por defecto 0.0 |
| `mirror` | Repite también al otro lado del plano x = 0, y = 0 o z = 0. `x` o `y` o `z` |  |
| `depth` | Hondura en el centro. Longitud mayor que 0 | obligatorio |

```
cuerpo = blob sphere 40 mm at [0, 0, 20] mm
apoyo = dent at [0, -20, 20] mm r 10 mm depth 2 mm
```

### `pull`
Saca la superficie arrastrándola en una dirección: una punta, un pico, una oreja.

| Campo | Qué es | |
|---|---|---|
| `at` | Punto [x, y, z] donde actúa, o varios: uno por copia. [x, y], [x, y, z] o una lista de puntos |  |
| `path` | Recorrido [x, y, z] a lo largo del que actúa. Lista de [x, y, z] |  |
| `r` | Radio de la zona. Longitud mayor que 0 | obligatorio |
| `side` | En vez de `at`: desde qué lado se mira la pieza. El punto cae sobre la piel y la sigue si cambia de medidas. X, y, z, -x… o [x, y, z] |  |
| `along` | Con `side`: a qué parte del largo, de 0 a 1, o varias. Sin él, 0.5. De 0 a 1, o una lista: 0.7 o [0.2, 0.5, 0.8] |  |
| `axis` | Con `side`: hacia dónde se mide el largo. Sin él, z. `x` o `y` o `z` |  |
| `shift` | Con `side`: cuánto se aparta del centro, a la derecha de quien mira. Longitud | por defecto 0.0 |
| `mirror` | Repite también al otro lado del plano x = 0, y = 0 o z = 0. `x` o `y` o `z` |  |
| `by` | Hacia dónde y cuánto, [x, y, z]. [x, y, z] con longitud | obligatorio |

```
cuerpo = blob sphere 40 mm at [0, 0, 20] mm
punta = pull at [0, 0, 40] mm r 12 mm by [0, -3, 5] mm
```

### `pinch`
Pellizca: levanta un filo suave o una costura a lo largo de un punto o un recorrido.

| Campo | Qué es | |
|---|---|---|
| `at` | Punto [x, y, z] donde actúa, o varios: uno por copia. [x, y], [x, y, z] o una lista de puntos |  |
| `path` | Recorrido [x, y, z] a lo largo del que actúa. Lista de [x, y, z] |  |
| `r` | Radio de la zona. Longitud mayor que 0 | obligatorio |
| `side` | En vez de `at`: desde qué lado se mira la pieza. El punto cae sobre la piel y la sigue si cambia de medidas. X, y, z, -x… o [x, y, z] |  |
| `along` | Con `side`: a qué parte del largo, de 0 a 1, o varias. Sin él, 0.5. De 0 a 1, o una lista: 0.7 o [0.2, 0.5, 0.8] |  |
| `axis` | Con `side`: hacia dónde se mide el largo. Sin él, z. `x` o `y` o `z` |  |
| `shift` | Con `side`: cuánto se aparta del centro, a la derecha de quien mira. Longitud | por defecto 0.0 |
| `mirror` | Repite también al otro lado del plano x = 0, y = 0 o z = 0. `x` o `y` o `z` |  |
| `by` | Altura del filo. Longitud mayor que 0 | obligatorio |

```
cuerpo = blob sphere 40 mm at [0, 0, 20] mm
filo = pinch path [[0, -18, 30], [0, -12, 36], [0, 0, 40]] mm r 10 mm by 2 mm
```

### `smooth`
Redondea una zona o toda la pieza: quita aristas vivas, rincones y costuras sin ondas en el borde.

| Campo | Qué es | |
|---|---|---|
| `at` | Punto [x, y, z] donde actúa, o varios: uno por copia. [x, y], [x, y, z] o una lista de puntos |  |
| `path` | Recorrido [x, y, z] a lo largo del que actúa. Lista de [x, y, z] |  |
| `r` | Radio de la zona. Sin `all` es obligatorio. Longitud mayor que 0 |  |
| `mirror` | Repite también al otro lado del plano x = 0, y = 0 o z = 0. `x` o `y` o `z` |  |
| `by` | Radio del redondeo. Sin él, r/3; con `all`, 1 mm o 1,5 celdas. Longitud mayor que 0 |  |
| `all` | Alisa toda la pieza, sin zona: no lleva `at`, `path`, `r` ni `mirror`. Palabra suelta, sin valor |  |
| `side` | En vez de `at`: desde qué lado se mira la pieza. El punto cae sobre la piel y la sigue si cambia de medidas. X, y, z, -x… o [x, y, z] |  |
| `along` | Con `side`: a qué parte del largo, de 0 a 1, o varias. Sin él, 0.5. De 0 a 1, o una lista: 0.7 o [0.2, 0.5, 0.8] |  |
| `axis` | Con `side`: hacia dónde se mide el largo. Sin él, z. `x` o `y` o `z` |  |
| `shift` | Con `side`: cuánto se aparta del centro, a la derecha de quien mira. Longitud | por defecto 0.0 |

```
cuerpo = blob sphere 40 mm at [0, 0, 20] mm
cabeza = blob sphere 24 mm at [0, -8, 44] mm
liso = smooth at [0, -14, 34] mm r 8 mm by 3 mm
```

### `flatten`
Aplana la zona en un plano que pasa por el punto: rebaja lo que sobresale y rellena los huecos.

| Campo | Qué es | |
|---|---|---|
| `at` | Punto [x, y, z] donde actúa, o varios: uno por copia. [x, y], [x, y, z] o una lista de puntos |  |
| `path` | Recorrido [x, y, z] a lo largo del que actúa. Lista de [x, y, z] |  |
| `r` | Radio de la zona. Longitud mayor que 0 | obligatorio |
| `side` | En vez de `at`: desde qué lado se mira la pieza. El punto cae sobre la piel y la sigue si cambia de medidas. X, y, z, -x… o [x, y, z] |  |
| `along` | Con `side`: a qué parte del largo, de 0 a 1, o varias. Sin él, 0.5. De 0 a 1, o una lista: 0.7 o [0.2, 0.5, 0.8] |  |
| `axis` | Con `side`: hacia dónde se mide el largo. Sin él, z. `x` o `y` o `z` |  |
| `shift` | Con `side`: cuánto se aparta del centro, a la derecha de quien mira. Longitud | por defecto 0.0 |
| `mirror` | Repite también al otro lado del plano x = 0, y = 0 o z = 0. `x` o `y` o `z` |  |
| `dir` | Hacia dónde mira el plano. Sin él, como la superficie ahí. X, y, z, -x… o [x, y, z] |  |

```
cuerpo = blob sphere 40 mm at [0, 0, 20] mm
llano = flatten at [0, -18, 20] mm r 12 mm
```

### `ribs`
Anillos hundidos, uno cada `pitch` a lo largo de `dir`, dentro de la zona.

| Campo | Qué es | |
|---|---|---|
| `at` | Punto [x, y, z] donde actúa, o varios: uno por copia. [x, y], [x, y, z] o una lista de puntos |  |
| `path` | Recorrido [x, y, z] a lo largo del que actúa. Lista de [x, y, z] |  |
| `r` | Radio de la zona. Longitud mayor que 0 | obligatorio |
| `side` | En vez de `at`: desde qué lado se mira la pieza. El punto cae sobre la piel y la sigue si cambia de medidas. X, y, z, -x… o [x, y, z] |  |
| `along` | Con `side`: a qué parte del largo, de 0 a 1, o varias. Sin él, 0.5. De 0 a 1, o una lista: 0.7 o [0.2, 0.5, 0.8] |  |
| `axis` | Con `side`: hacia dónde se mide el largo. Sin él, z. `x` o `y` o `z` |  |
| `shift` | Con `side`: cuánto se aparta del centro, a la derecha de quien mira. Longitud | por defecto 0.0 |
| `mirror` | Repite también al otro lado del plano x = 0, y = 0 o z = 0. `x` o `y` o `z` |  |
| `pitch` | De una estría a la siguiente. Longitud mayor que 0 | obligatorio |
| `depth` | Hondura. Longitud mayor que 0 | obligatorio |
| `dir` | Eje de la textura. Por defecto z. X, y, z, -x… o [x, y, z] |  |

```
cuerpo = blob sphere 40 mm at [0, 0, 20] mm
agarre = ribs at [0, 0, 20] mm r 30 mm pitch 4 mm depth 0.8 mm dir z
```

### `flutes`
Canales a lo largo de un eje, repartidos alrededor. El eje pasa por el primer punto de la zona.

| Campo | Qué es | |
|---|---|---|
| `at` | Punto [x, y, z] donde actúa, o varios: uno por copia. [x, y], [x, y, z] o una lista de puntos |  |
| `path` | Recorrido [x, y, z] a lo largo del que actúa. Lista de [x, y, z] |  |
| `r` | Radio de la zona. Longitud mayor que 0 | obligatorio |
| `side` | En vez de `at`: desde qué lado se mira la pieza. El punto cae sobre la piel y la sigue si cambia de medidas. X, y, z, -x… o [x, y, z] |  |
| `along` | Con `side`: a qué parte del largo, de 0 a 1, o varias. Sin él, 0.5. De 0 a 1, o una lista: 0.7 o [0.2, 0.5, 0.8] |  |
| `axis` | Con `side`: hacia dónde se mide el largo. Sin él, z. `x` o `y` o `z` |  |
| `shift` | Con `side`: cuánto se aparta del centro, a la derecha de quien mira. Longitud | por defecto 0.0 |
| `mirror` | Repite también al otro lado del plano x = 0, y = 0 o z = 0. `x` o `y` o `z` |  |
| `count` | Cuántos canales. Número entero | obligatorio |
| `depth` | Hondura. Longitud mayor que 0 | obligatorio |
| `dir` | Eje de la textura. Por defecto z. X, y, z, -x… o [x, y, z] |  |

```
cuerpo = blob sphere 40 mm at [0, 0, 20] mm
canales = flutes path [[0, 0, 5], [0, 0, 35]] mm r 30 mm count 18 depth 0.8 mm
```

### `grain`
Rugosidad de agarre: hoyos redondos repartidos sin orden, siempre los mismos.

| Campo | Qué es | |
|---|---|---|
| `at` | Punto [x, y, z] donde actúa, o varios: uno por copia. [x, y], [x, y, z] o una lista de puntos |  |
| `path` | Recorrido [x, y, z] a lo largo del que actúa. Lista de [x, y, z] |  |
| `r` | Radio de la zona. Longitud mayor que 0 | obligatorio |
| `side` | En vez de `at`: desde qué lado se mira la pieza. El punto cae sobre la piel y la sigue si cambia de medidas. X, y, z, -x… o [x, y, z] |  |
| `along` | Con `side`: a qué parte del largo, de 0 a 1, o varias. Sin él, 0.5. De 0 a 1, o una lista: 0.7 o [0.2, 0.5, 0.8] |  |
| `axis` | Con `side`: hacia dónde se mide el largo. Sin él, z. `x` o `y` o `z` |  |
| `shift` | Con `side`: cuánto se aparta del centro, a la derecha de quien mira. Longitud | por defecto 0.0 |
| `mirror` | Repite también al otro lado del plano x = 0, y = 0 o z = 0. `x` o `y` o `z` |  |
| `pitch` | Separación media entre hoyos. Longitud mayor que 0 | obligatorio |
| `depth` | Hondura. Longitud mayor que 0 | obligatorio |

```
cuerpo = blob sphere 40 mm at [0, 0, 20] mm
aspero = grain at [0, -20, 20] mm r 14 mm pitch 3 mm depth 0.6 mm
```

## Masas propias de blob y carve

### `ellipsoid`
Elipsoide, con el centro en su sitio.

| Campo | Qué es | |
|---|---|---|
| `size` | Sus tres diámetros [x, y, z]. [x, y, z] | obligatorio; sin nombre |

```
cuerpo = blob ellipsoid [30, 40, 50] mm at [0, 0, 25] mm
```

### `cushion`
Caja con todas las aristas redondeadas, con el centro en su sitio.

| Campo | Qué es | |
|---|---|---|
| `size` | [x, y, z]. [x, y, z] | obligatorio; sin nombre |
| `r` | Radio de las aristas. Sin él, un cuarto del lado menor. Longitud mayor que 0 |  |

```
cuerpo = blob cushion [40, 24, 14] mm r 6 mm at [0, 0, 7] mm
```

### `limb`
Recorrido de grosor variable (una cápsula, con dos puntos): cuello, cola, pata, mango.

| Campo | Qué es | |
|---|---|---|
| `points` | Por dónde pasa [x, y, z], contados desde `at`. Lista de [x, y, z] | obligatorio; sin nombre |
| `d` | Diámetro: uno, dos (del principio al final) o uno por punto. Una medida o una lista de medidas | obligatorio |
| `straight` | Tramos rectos en vez de curva suave. Palabra suelta, sin valor |  |

```
cuello = blob limb [[0, 0, 0], [0, -4, 20], [0, -10, 34]] mm d [18, 12] mm
```

## Funciones

### `sin`
sin de un ángulo.

```
sin(30 deg)
```

### `cos`
cos de un ángulo.

```
cos(30 deg)
```

### `tan`
tan de un ángulo.

```
tan(30 deg)
```

### `asin`
Ángulo cuyo sin es ese número.

```
asin(0.5)
```

### `acos`
Ángulo cuyo cos es ese número.

```
acos(0.5)
```

### `atan`
Ángulo cuyo tan es ese número.

```
atan(0.5)
```

### `floor`
Redondea hacia abajo a un múltiplo del segundo valor (por defecto 1).

```
floor(largo / paso)
```

### `ceil`
Redondea hacia arriba a un múltiplo del segundo valor (por defecto 1).

```
ceil(largo / paso)
```

### `round_to`
Redondea al más cercano a un múltiplo del segundo valor (por defecto 1).

```
round_to(largo, 5 mm)
```

### `atan2`
Ángulo de la recta que sube `y` por cada `x`.

```
atan2(alto, fondo)
```

### `sqrt`
Raíz cuadrada.

```
sqrt(ancho*ancho + fondo*fondo)
```

### `abs`
Valor sin signo.

```
abs(a - b)
```

### `min`
El menor de varios valores.

```
min(ancho / 4, 8 mm)
```

### `max`
El mayor de varios valores.

```
max(ancho / 4, 8 mm)
```

### `pick`
Un valor u otro según una condición.

```
pick(alto > 50 mm, 6 mm, 4 mm)
```

### `len`
Cuántos valores tiene una lista.

```
len(puntos)
```

### `row`
Puntos en línea, con los dos extremos.

```
row([-20 mm, 0], [20 mm, 0], 3)
```

### `grid`
Puntos en filas y columnas, centrados: cuántos y qué separación.

```
grid([3, 2], [20 mm, 15 mm])
```

### `ring`
Puntos en un círculo centrado: RADIO, cuántos y ángulo del primero.

```
ring(d/2 - 8 mm, 6, 30 deg)
```

### `every`
Reparte a lo largo de una pieza larga (strand), con `on` en una de sus caras: cada cuánto, o cuántos.

```
every(5 mm)
```

### `ring_pinion`
Con cuántos dientes como mínimo gira un piñón sin desplazamiento dentro de una corona interior.

```
ring_pinion(60)
```

### `axis_distance`
Distancia entre los ejes de dos ruedas exteriores que engranan, con sus desplazamientos de perfil si los llevan.

```
axis_distance(2 mm, 20, 40)
```
