# Entornos para la Demo

Notas para recrear en Agent3D los entornos de 3D Builds (24-12-2026). Los nombres salen del apartado de entornos de su ayuda; todavía no hay nada de esto hecho aquí. Hoy la Demo tiene un solo taller.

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
- **Peso:** las texturas no entran al repositorio; se descargan la primera vez, como CalculiX. Anotar cada fuente en `docs/LICENSES.md`.
- **Orden propuesto:** banco de taller, escritorio, cocina y jardín.
