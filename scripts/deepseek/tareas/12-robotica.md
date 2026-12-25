# Biblioteca de robótica

Subconjuntos y componentes listos, escritos en ForgeDown y no en Python: así cualquier IA los lee, los copia y los cambia. Van en `backend/agent3d/plugins/forge/biblioteca/`, con una orden del lenguaje para usarlos por su nombre y una ayuda que los enumera.

1. Soporte de servo, en L y en U, con la pieza comprada de entrada.
2. Articulación de giro con dos rodamientos y tope mecánico.
3. Asiento de rodamiento con retención.
4. Reductora recta de una y dos etapas, y planetaria.
5. Pinza paralela de piñón y cremallera.
6. Eslabón hueco con paso de cables.
7. Rueda con buje.
8. Base giratoria con brida.
9. Bisagra y cierre a presión.
10. Caja con tapa y separadores para una placa.

Cada uno lleva medidas con margen, reglas `must`, uniones, encajes con holgura de impresión y sus caras de montaje documentadas. Las medidas de cosas comerciales (rodamientos, tornillos, servos) son entradas; no escribas de memoria las de un producto concreto.

Hecho cuando los diez se rehacen en los extremos de sus márgenes sin cortarse ni chocar al moverse, y dos de ellos se combinan en otro diseño sin tocar su texto.

Lo que ya existe y tienes que usar: `subassembly` con `use`, `gear`, `mesh`, `joint` con `limits` y `motor`, `couple`, `clear`, `reach`, `fit` y las piezas compradas. Empieza por la ayuda de esos temas y por `reductora.forge`, `pinza_cremalleras.forge`, `planetario.forge` y `brazo_pinzas.forge`. No los repitas con otro nombre.

Cuidado con esto, que ya falló en tareas anteriores:
- Las reglas `clear` y `reach` van en el conjunto principal, no dentro de un subconjunto. Comprueba cada componente en una prueba que lo use desde un conjunto principal con `clear`, en el valor normal y en los extremos de cada medida.
- Que `clear` salga bien no basta: confirma además que las piezas unidas se tocan o encajan donde deben. Dos piezas separadas en el aire tampoco chocan.
- Un tope mecánico tiene que tocar en el límite de la unión, no antes ni después. Un engranaje tiene que engranar a la distancia correcta en todo el margen del módulo.
- Las paredes, a 1,2 mm o más; di con qué orientación se imprime cada pieza y qué tornillos lleva.
- Una medida imposible se niega con un `must` y su explicación; no sale una pieza rota.
- El nombre de un componente no puede tapar uno del diseño de la persona, y el error de una línea de la biblioteca tiene que decir de qué componente viene.
- No añadas archivos que salten pruebas ni cambies las que hay. Pon las nuevas en `tests/forge/test_library.py`; que sean rápidas: los casos de extremos, los justos.

Si no llegas a los diez, deja bien hechos los que puedas en el orden 1, 2, 5, 6, 3, 4, 8, 7, 10, 9 y di cuáles faltan.
