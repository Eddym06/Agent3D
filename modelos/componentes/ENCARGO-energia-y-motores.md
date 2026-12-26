# Encargo: siete componentes para mover cosas

En este orden: **mg90s**, **pila-aa**, **portapilas-1**, **portapilas-2**, **portapilas-4**, **motor-130** y **l298n**. Lee antes `.agents/skills/componentes-electronicos/SKILL.md` y sus `references/`: ahí están el contrato, el kit y el método. Se ven a un palmo, junto a una placa Arduino. Quien los tenga en la mano debe reconocerlos al instante.

**De 3 a 8 minutos por componente y 3 vueltas.** Termina uno antes de empezar el siguiente.

## Dónde
Solo dentro de `modelos/componentes/{mg90s,pila-aa,portapilas-1,portapilas-2,portapilas-4,motor-130,l298n}/`. Lo compartido por los tres portapilas va en `portapilas-1/comun.mjs`. No cambies `ficha.json` ni otras carpetas o programas. No instales ni descargues nada. No hagas commit. No uses subagentes. Cierra solo lo que abras.

## Cada componente
Las medidas, el origen, los pines, las marcas y los nodos mandan: están en cada `ficha.json`. **En los agujeros de montaje entran tornillos de verdad: tienen que ser huecos y estar en su sitio exacto.** Las marcas `tornillo_N` caen en el centro de cada agujero, en la cara donde apoya la cabeza.
- **mg90s:** cuerpo de plástico azul oscuro translúcido en tres tramos con sus juntas, cuatro tornillos largos por debajo, orejas con su ranura, torreta doble (la del eje y la del engranaje de al lado), latón visible en el eje estriado. `eje` lleva el estriado; `brazo`, el brazo blanco de un lado con sus agujeritos y su tornillo. Los dos giran juntos. El cable no se modela: solo su salida de goma y tres muñones de cable (marrón, rojo y naranja) que acaban en metal en cada pin.
- **pila-aa:** funda metálica con dos zonas de color sobrias, `+`, `-`, `AA` y `1.5V` bien legibles, botón, anillo aislante y base. Sin marca. Que no parezca un cilindro liso: labio de la funda, brillo de envoltorio.
- **portapilas-N:** plástico negro abierto por arriba, cunas curvas, pestañas que sujetan la pila, `+` y `-` en relieve, dos agujeros avellanados en la base. Los contactos van en nodos aparte, uno por variante (`contactos_serie`, `contactos_paralelo`, `contactos_mixto`, `contactos_unica`): muelle cónico en el lado negativo de cada celda, chapa con resalte en el positivo, y las **chapas que unen unas con otras** según la variante. `variantes` dice hacia dónde mira el positivo de cada celda. Uniones:
  - serie: el positivo de cada celda con el negativo de la siguiente; NEG sale de la celda 1 y POS de la última.
  - paralelo: todos los positivos juntos y todos los negativos juntos.
  - mixto (4): celdas 1 y 2 en paralelo, 3 y 4 en paralelo, y los dos grupos en serie; NEG sale de 1 y 2, POS de 3 y 4.
  La app enseña una sola variante, así que ocupan el mismo sitio en el archivo final. Para verlas, haz que `modelo.mjs` acepte `--solo serie` y **revisa las imágenes de cada variante por separado**; la última ejecución, sin opción, deja el archivo completo. Los muñones de cable rojo y negro salen por -X hasta sus pines. No modeles las pilas, pero comprueba que caben: 14,2 mm de diámetro y 50,5 de largo.
- **motor-130:** carcasa de acero estampado con dos lados planos, dos ventanas, resalte del cojinete, tapa trasera de plástico blanco con sus dos lengüetas de cobre con agujero. `eje`: el eje entero.
- **l298n:** placa roja, integrado vertical de 15 patas atornillado a un disipador negro de aletas, bornas azules de tornillo (dos de 2 y una de 3) con el tornillo y la boca huecos, dos condensadores electrolíticos, regulador, ocho diodos, LED (`led_encendido`), tira de pines de control y los tres puentes en su nodo. Serigrafía legible junto a cada pin y borna: `12V GND 5V ENA IN1 IN2 IN3 IN4 ENB OUT1 OUT2 OUT3 OUT4`.

**Sin marcas, logotipos ni nombres comerciales.** `L298N` en el integrado sí va.

## Errores que no se aceptan
Partes que flotan o se atraviesan, caras invertidas, superficies en el mismo plano que parpadean, agujeros pintados, letras borrosas o al revés, y aspecto de plástico liso sin variación.

## Entrega de cada uno
1. Desde `modelos/`: `node componentes/ID/modelo.mjs` y `node ver-componente.mjs componentes/ID/modelo.glb`. Debe decir **CUMPLE**. Si la ficha tiene algo imposible, no lo cambies: dilo en las notas.
2. **Abre y mira** `vistas.jpg` y `detalle.jpg`, anota los tres peores defectos y corrígelos. Repite.
3. `NOTAS.md`, media página: medidas, estimado, y qué quedó flojo.

Al acabar, di en una línea por componente cuánto tardaste, el peso en kB y lo peor que le queda.
