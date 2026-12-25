# Entornos para la Demo

Notas para recrear en Agent3D los entornos de 3D Builds (24-12-2026). Cómo se hace uno, con qué calidad y cómo se entrega está en la skill [`entornos`](../.agents/skills/entornos/SKILL.md).

Los nombres salen del apartado de entornos de su ayuda. **Aquí ya están hechos la base (biblioteca, hojas de lugar y montador) y cinco lugares, el taller, el jardín, el escritorio, la cocina y la sala, hechos solo con datos** (25-12-2026; `docs/reports/entornos/base.md` `escritorio.md`, `cocina.md` y `sala.md`).

## Entornos ya amueblados (38)

- **Sobre mesa o encimera (8):** escritorio, cocina, comedor, banco de trabajo, mesilla de noche, tocador de baño, laboratorio, mesa de terraza.
- **En el suelo, bajo techo (10):** sala, cuarto de juegos, dormitorio, pasillo, piso de cocina, baño, bañera, garaje, fábrica, almacén.
- **Exteriores (20):** jardín, patio, parque, acera, calle, granja, pradera, bosque, campamento, playa, nieve, desierto, obra, patio industrial, pista de aterrizaje, Marte, Luna, estanque, lago, mar.

## Capas de un entorno

Se describe con datos, sin dibujar.

| Capa | Qué se elige |
|---|---|
| Cielo (da luz y reflejos) | Fuera: montaña, despejado, campo, desierto, anochecer, sol con nubes, atardecer dorado, colinas, Marte, mañana con bruma, noche, nublado, arboleda, ciudad, espacio, tormenta, puesta de sol, bajo el agua, invierno. Dentro: sala oscura, luz de ventana, lámparas cálidas, luces de taller, estudio, sol por la ventana |
| Suelo y paredes | Medidas y material: maderas, baldosas, ladrillo, hormigón, metales, telas, piedras, césped, arena, nieve |
| Terreno (fuera) | Relieves (cráteres, dunas, colinas, mesetas, montículos, montañas, picos nevados) y marcas en el suelo (orugas, bordes, líneas de calle, rodadas) |
| Muebles y objetos | Modelo con nombre, posición, tamaño, color y material. Los sueltos tienen peso y se pueden agarrar |
| Repartir | Muchas copias, en fila o al azar: árboles, vallas, flores |
| Luces | Lámparas con intensidad y temperatura de color que se encienden con un control |

Categorías de modelos: baño, cercas, edificios, escritorio, granja, muebles, jardín, industria, niños, cocina, laboratorio, naturaleza, mascotas, plantas, habitación, deporte, calle, juguetes, vehículos, agua, taller y objetos sueltos.

Se puede partir de un entorno hecho y quitarle objetos, o pedir uno «como» otro y mover su pared o el borde de la mesa.

## Composición

- El diseño, grande y delante; pocas cosas al lado y algo detrás para reconocer el lugar.
- Cámara baja, entre 5° y 12° sobre la horizontal, con unos 60° de campo. Más alta, casi solo se ve suelo.
- Ni pared desnuda ni horizonte vacío.

## Para recrearlos

- **Texturas y cielos:** su aviso de licencias cita [Poly Haven](https://polyhaven.com) y [ambientCG](https://ambientcg.com), con licencia CC0.
- **Personas:** parten de Microsoft Rocketbox, con licencia MIT.
- **Muebles, objetos y código:** propios, como las máquinas de `modelos/`. No copiar los suyos.
- **Peso:** los originales no entran al repositorio. Sí entran sus versiones reducidas, como las del taller, con un tope de 6 MB por entorno. Tras los tres primeros se decide si los demás se descargan la primera vez, como CalculiX. Anotar cada fuente en `docs/LICENSES.md`.
- **Orden:** primero el jardín, para juzgar la calidad. Los siguientes, cuando esté aprobado: escritorio, cocina, sala, parque y calle. El banco de taller ya existe.

## Jardín, el primero

Lo hace Codex en la rama `entorno/jardin`.

- **Lugar:** jardín de una casa a media mañana. Césped con briznas cerca, un trozo de terraza de piedra, valla de madera con enredadera, arriates con flores, un árbol que da sombra moteada y, detrás, setos y el cielo. En tema oscuro, atardecer con luces cálidas encendidas.
- **Dónde va el diseño:** si es pequeño, sobre una mesa de madera de exterior; si es grande, sobre la terraza.
- **Objetos que se cogen:** maceta de barro, regadera, pala de jardín, pelota y guantes.
- **Personajes:** un gato y un perro, y después una persona. Cada uno, bien hecho antes de empezar el siguiente.
- **Añadir:** el catálogo empieza con esos personajes, los objetos de arriba, dos plantas, una silla y un banco.

## Cómo lo hace 3D Builds por dentro

Leído el 24-12-2026 en la ayuda de su programa (temas `try`, `try-2`, `place` y `skeletons`), en una copia de unas versiones atrás. Se toman las ideas, no sus textos, modelos ni formato.

- **Su ventaja es la biblioteca, no cada escena.** Un lugar es un nombre: la IA elige uno de los 38 y se coloca solo detrás del diseño, con el borde de la mesa o la pared donde haga falta.
- **Un lugar propio parte de otro** («como el escritorio, sin la lámpara») o se compone con las capas de arriba y más de 200 modelos.
- **Cada modelo ya trae** medidas reales, material, peso, altura a la que se apoyan cosas y por dónde se agarra. Si pesa, está suelto. Un modelo cuesta una línea.
- **Personajes (20):** once personas de distinta edad y complexión, y nueve animales: gato, gatito, tres perros, conejo, gallina, gorrión y caballo.
- **Se dirigen con órdenes, no con animaciones:** ve a este punto, siéntate, saluda, mira aquello, coge esto con la mano derecha. El programa calcula pasos, giros y alcance. Su peso carga sobre lo que pisan.
- **Otros animales** se describen con un esqueleto de bolas unidas y salen con aspecto de juguete.
- **Su límite:** las personas son figuras pálidas, sin cara, y su ropa y su color no se cambian. Ahí se le puede superar.

### Lo que decidimos

Primero la biblioteca y después los lugares: objetos y personajes reutilizables, y cada entorno una composición de datos. Lo que se haga para el jardín (gato, perro, jardinera, macetas) sale de su carpeta y sirve en cualquier sitio.

1. Ficha común de cada modelo: nombre, medidas en mm, material, peso, apoyo, agarre y licencia.
2. Órdenes comunes para personajes: ir, sentarse, mirar, saludar, dormir, coger. Las mismas para todos los que puedan hacerlas.
3. Un lugar nuevo es un archivo de datos. Si hace falta código, falta una pieza en la biblioteca.
4. Partir de otro lugar y quitar o cambiar objetos.

Hecho el 25-12-2026: los puntos 1, 3 y 4. Falta el 2, las órdenes comunes para personajes.

## Personajes

3D Builds tiene personajes y deja añadir cosas al entorno; aquí también se quiere. Se empieza por gato y perro. Después: persona adulta, pájaro, conejo, gallina, pato y caballo, según el lugar.
