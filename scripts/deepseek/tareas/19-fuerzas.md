# Del movimiento a la resistencia

Hoy están separados. `motion.simulate` sabe qué fuerza recibe cada junta, y `fea` calcula una pieza con cargas y sujeciones puestas a mano. Queremos que la IA pida: «mueve el brazo con 500 g y dime qué pieza se rompe». Vale para cualquier mecanismo: un brazo, una prensa, una bisagra, una rueda.

**El comando:** `fea.from_motion` (trabajo largo, cancelable). Recibe una simulación guardada (`run`), las piezas (por defecto, las que cargan), cuántos instantes por pieza y la calidad. Devuelve las piezas ordenadas de peor a mejor: factor de seguridad, tensión máxima y dónde, cuánto se dobla, en qué instante y qué fuerza manda ahí. Cada resultado queda guardado y se enseña con `fea.show`, como los demás.

**La física, y es lo que no se puede hacer mal:**
- Una pieza en movimiento está en equilibrio con todo lo que recibe: fuerza y momento **vectoriales** en cada junta, contactos con su punto, peso y su propia inercia (la aceleración cambia de un punto a otro de la pieza). Todo en el mismo instante y en los ejes de la pieza.
- Como esas cargas ya se equilibran, la pieza se calcula **sin inventar una sujeción**: se fijan solo los seis grados de libertad que sobran, en puntos donde la reacción sale casi nula. Comprueba que lo es y da el desequilibrio en el resultado; si pasa de un 2 %, no des un factor como bueno: dilo.
- Hoy `simulate.py` guarda solo el módulo de fuerza y par. Hay que guardar los vectores y lo que haga falta de los contactos, sin romper las simulaciones ya guardadas ni disparar su tamaño: un archivo viejo se niega explicando que hay que repetir la simulación.
- Un grupo de piezas unidas por juntas fijas es un solo cuerpo en la física. Las fuerzas entre ellas se sacan pieza a pieza con el equilibrio de cada una. Si hay varios caminos y no se puede saber cómo se reparten, dilo.
- Cada junta actúa sobre caras de verdad: su agujero, su eje o su asiento. Elige las de la pieza que casan con esa junta y di cuáles; si no encuentras ninguna, dilo y no la pongas en cualquier sitio. Un eje empuja solo sobre media pared del agujero: repartir por toda la cara es aceptable si se dice.
- Los picos de un choque de un solo paso no son fiables: distingue lo que dura de lo que es un pico, y di cuál usas.
- Qué instantes: los peores de cada pieza por lo que de verdad la carga, no solo el de mayor fuerza en una junta. No calcules cientos.

**Compruébalo contra cuentas a mano**, ejecutando Gmsh y CalculiX:
- barra horizontal sujeta por una junta en un extremo con 500 g en la punta: momento en la raíz `(m·L + M·L/2)·g` y tensión de viga lejos de la sujeción, con menos de un 10 %;
- barra que gira a velocidad constante sin gravedad: tracción en la raíz `M·ω²·L/2`;
- una pieza en caída libre: tensión casi cero;
- dos piezas unidas por una junta fija: la fuerza entre ellas;
- la misma prueba con todo el conjunto girado: el mismo resultado;
- un mecanismo de tres piezas donde se sabe cuál es la débil: sale la primera;
- piezas repetidas, pieza de malla (borrador) y pieza sin material: un aviso, no un invento.

El resultado es una estimación de cuerpos rígidos llevada a una pieza elástica: se marca como tal y no certifica nada. Escribe el uso en la guía de resistencia, con un ejemplo corto. Un brazo de seis piezas en calidad borrador, en menos de un minuto.
