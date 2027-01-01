# Estado

Actualizado el 31-12-2026. Lo que falta, por orden, está en [pendiente.md](pendiente.md); el porqué de cada cosa, en [decisions.md](decisions.md). La historia de cómo se hizo está en git.

Todo lo de abajo está en `main` y se ha probado en un Windows 11 con Intel Arc. **Nada se ha impreso, cortado ni montado todavía:** las cifras vienen de cuentas exactas, de otros programas o de medidas publicadas por otros.

## Qué hace hoy

### Diseñar y armar
- **ForgeDown**, el lenguaje de diseño propio: piezas y conjuntos en texto, con caras con nombre, engranajes, chapa, esculpido, tornillería y reglas que se comprueban solas ([forgedown](forgedown/README.md)).
- **Materiales y acabados:** la ayuda que la IA lee en cada diseño enseña todos los materiales agrupados por su uso, sacados del catálogo. Hay silicona, vidrio, acrílico, cuero, cinta de nailon y lona de algodón, cada dato con su fuente; lo que no la tiene está vacío, y los cálculos lo dicen (las telas y el cuero no se calculan como un sólido). Cada pieza puede llevar un acabado (`finish`: mate, satinado, brillante, espejo, goma o translúcido) que solo cambia cómo se ve, también en las capturas y en el modelo para el celular. La luz y los reflejos siguen a la superficie exacta: los cantos redondeados ya no salen dentados. Si un conjunto de cuatro piezas o más es todo de un material y el diseño no explica por qué, avisa.
- **Acabado de espejo:** en el visor, una pieza en espejo refleja una sala cercana inventada (ventanas, horizonte y suelo), así una cara plana ya no sale de un solo color. No refleja las piezas de al lado, y en el ambiente nocturno queda casi negra. El celular, el retoque y las imágenes de la guía siguen con el reflejo de antes. Ejemplo: `examples/lentes/goggles.a3d`.
- **Un fallo no tumba el conjunto:** si alguna pieza de un `assembly` falla, se crean las demás y todos los errores vuelven juntos, con lo que solo esperaba a otra aparte. Al editar, la pieza que falla conserva su última forma buena. Mientras falte algo, el conjunto está incompleto: se ve sobre la escena y exportar, imprimir o simular lo avisa ([lenguaje](forgedown/lenguaje.md)).
- **Pieza en espejo** (`piece derecha "Derecha" mirror izquierda across yz`): sale siempre de la original y cambia con ella, también si está esculpida o lleva engranajes ([lenguaje](forgedown/lenguaje.md)).
- **Fotos de referencia** (`photos`): la foto de un objeto real y el modelo, juntos o uno encima del otro, desde la misma cámara, que se guarda con el proyecto. Escala aproximada con dos puntos y su distancia. Al entrar pierden el lugar, la fecha y todo lo que no sea imagen, y ninguna IA las ve hasta que la persona lo permite. Antes de terminar, la IA escribe qué coincide, qué se parece y qué no. Falta la pantalla, y con ella el botón del permiso: hasta entonces la IA no puede mirar ninguna foto.
- **Esculpido:** los retoques se pueden poner sobre la piel («delante, al 70 % del largo») y siguen a la forma si cambia; las piezas esculpidas se vacían con la pared pedida, y las aristas vivas y los cantos salen limpios. Ejemplo: `examples/forgedown/empunadura.forge`.
- **Piezas largas** (`strand`): bandas, hilos, cuerdas, mangueras, juntas y asas con un perfil, un recorrido y sus medidas. Admiten extremos redondos o en punta, agujeros y dientes repartidos a lo largo, y franjas de otro color. Van de una pieza a otra, cruzan agujeros, rodean poleas y se rehacen si se mueve una pieza. Dan su largo y su radio más pequeño. El largo de un arco y de una correa entre poleas coincide con la fórmula, y el volumen con sección × largo. Son formas fijas, no goma ni cuerda que se mueva ([lenguaje](forgedown/lenguaje.md)). En el visor, la persona arrastra sus puntos, añade o quita, engancha un extremo a la cara de otra pieza y cambia perfil y medidas; se guarda con `forge.edit`, así que se deshace y la IA lo ve en el texto.
- **Engranajes** rectos, helicoidales, en espiga, cónicos, coronas y cremalleras. Colocados con `mesh`, se comprobó que giran un diente entero sin cortarse y que a 0,4 mm menos sí se cortan.
- **Tolerancias de todo el mecanismo** (`fits.stack`): cuántos conjuntos de cada cien montarían con los errores de fabricación, qué ajuste es el justo y qué medida manda. Solo ejes en agujeros, y con errores de partida que hay que cambiar por los de cada máquina.
- **Reparar solo lo que falla** (`forge.fix`): Agent3D busca en una copia el cambio más pequeño de las medidas con margen, lo confirma con el cálculo completo y lo aplica en un paso. No inventa formas nuevas.
- **Aligerar** (`forge.lighten`): Agent3D calcula la resistencia, quita material de las paredes donde casi no trabaja y adelgaza los grosores con margen, hasta donde lo permiten los requisitos. Los huecos son curvas suaves que dejan brazos por donde pasa la fuerza, con su nervio mínimo; si una cara lleva carga o ha de quedar cerrada, son ciegos. Comprueba también que no se doble de lado. Una placa de PETG de 120 × 60 × 8 mm bajó un 38 % en 19 intentos y 93 s, con factor 2,58 frente a 2,5 pedido; en un pilar fino mandó el pandeo (2,15) y no la resistencia (10,4). Es una versión más ligera, no la óptima.
- **Rapidez:** qué se ha acelerado y cuánto, en [rendimiento](rendimiento.md).
- **Errores del diseño, todos de una vez**, cada uno con su arreglo cuando se sabe.
- **Memoria:** los cálculos de resistencia grandes miran antes si cabe lo que van a pedir; si no, esperan su turno o se niegan sin empezar.
- **Entrada:** STEP con su JSON, STL, 3MF, URDF, SolidWorks (`cad.convert`) y placas de KiCad. **Salida:** STEP, STL, 3MF, DXF y SVG ([exportar.md](exportar.md)).
- **Retoques y recetas** sobre un STEP: agujeros, redondeos, mover caras, partir con pasadores, roscas, texto. Si llega otra versión del STEP se conservan o se repiten.
- **Prueba final** (`checks.final`, y «Prueba final» en Revisar): junta choques y paredes, movimiento, resistencia y pandeo, requisitos, montaje e impresión, y contesta una sola cosa: sí, no o no se pudo mirar. Lo que nadie miró no cuenta como bueno ([informe](reports/prueba-final-2027-01-01.md)). En requisitos entran también las reglas escritas en el propio diseño (`must`, `clear`, `reach`) y que el conjunto esté entero.
- Juntas, medidas, notas con dibujo, versiones, cables que no atraviesan piezas, choques y recorridos.
- **Armar:** pasos sin manos, con llaves, destornilladores e insertos; lista de materiales y guía para imprimir.

### Simular
- **Movimiento** con física en vivo: se agarra una pieza y se tira de ella; la IA puede tirar a la vez.
- **Resistencia:** estática, con contacto entre 2 y 5 piezas, muelles y clips, vibraciones, pandeo, calor, fatiga (orden de magnitud) y cargas sacadas de un movimiento.
- **Deformación al imprimir**, con más de veinte plásticos: calcula, compensa la pieza y la cuenta en los ajustes ([deformacion-impresion.md](deformacion-impresion.md)).
- **Electrónica:** Arduino Uno, Mega y Leonardo, ESP32 (con S3, C3 y P4), STM32 (Blue Pill y Black Pill) y el chip de la Raspberry Pi Pico emulados con su programa real en C++, unidos al circuito, a los motores y a la física. Placas de KiCad encendidas en tiempo real, con cámara térmica ([simulacion-pcb.md](simulacion-pcb.md), [esp32.md](esp32.md), [stm32.md](stm32.md), [pico.md](pico.md)).
- **Demo** en cinco lugares: taller, jardín, escritorio, cocina y sala ([entornos.md](entornos.md)).

### Producir
- **Impresora:** busca la mejor impresión laminando de verdad con OrcaSlicer, y una máquina sigue el archivo y avisa de choques y voladizos.
- **Fresadora y láser:** siguen el archivo real, y Agent3D también hace programas sencillos (`cnc.mill_program`, `cnc.laser_program`, `cnc.engrave`). No envía nada a ninguna máquina.
- **Fabricación:** cómo se hace cada pieza, animado, y al final se ensamblan.

### Usarlo
- **Entrada con el logo:** si hay una IA y el proyecto está vacío, una espera animada con lo que ella dice que prepara, y paso al plano con su primer cambio. Probado con órdenes simuladas, no con una IA conectada.
- **Demo:** Reproducir y Pausar hacen que el diseño repita su movimiento. La física en vivo solo calcula lo que se mueve y lo que tiene cerca.
- Vista sencilla y avanzada, en español e inglés, en claro y oscuro. Los avisos del servidor también se ven en inglés.
- **Celular** (`phone.open`): código QR, el modelo sobre una mesa con la cámara y la Demo. **Realidad virtual** en el navegador.
- **Varias IA** a la vez, tres como máximo y con papeles ([varias-ia.md](varias-ia.md)).
- **Trabajo sin guardar:** copia aparte a los pocos segundos de cada cambio, que se ofrece al volver.
- **Instalador de Windows** en un solo archivo, sin firmar.
- **Licencia** AGPL-3.0, con créditos en el botón pequeño de arriba a la derecha ([NOTICE.md](../NOTICE.md)).
- **Corte:** los componentes se ven rellenos y rayados, sin interior ([caps.ts](../frontend/src/plugins/viewer/caps.ts)). Una prueba recorre toda la biblioteca, también lo que se añada.

## Comprobado con cifras

| Qué | Contra qué | Diferencia |
|---|---|---|
| Física: caída, deslizamiento, par, viga, péndulo | Solución exacta | 0,1 % como mucho |
| Resistencia: viga, placa con agujero, tubo, torsión, peso, plástico, goma | Solución exacta | 0,8 % como mucho |
| Vibraciones | Vigas y un disco, a mano | 0,1 a 2,8 % |
| Pandeo | Vigas, columna, tubo y puntal, a mano | 0,2 a 3 %; placa empotrada, 5 % en borrador |
| Calor | Barra, pared, tubo y aleta, a mano | Menos de 0,1 %; tensión en tubo grueso, 0,7 % |
| Muelles y clips | Fórmulas de manual | 2 a 10 % |
| Raíz de un diente | Fórmula de Lewis | 11,3 MPa frente a 9,7 |
| Deformación al imprimir | 33 tamaños de ABS medidos por otros | 10,5 % de media; 8 a 21 % en tamaños no usados para ajustar |
| Tiempo de impresión | 12 laminados de OrcaSlicer | 1 % o menos |
| Fresadora | G-code de FreeCAD en tres formatos | 38 828 mm³ quitados frente a 38 838 |
| Programa de láser propio | Tres formas | Menos de 0,045 mm |
| Conversión de SolidWorks | Su ejemplo `weldingrobot` | 14 de 14 piezas en su sitio y la misma masa |
| Circuitos de placas | ngspice | En [simulacion-pcb.md](simulacion-pcb.md) |

- **Velocidad:** 165 fps con 200 piezas y 1,1 millones de triángulos. Crear un conjunto de 80 piezas con `clear` tarda unos 25 s. Primera física de la dirección Ackermann: de 75 a 8 s.
- **IA sin contexto:** con solo la skill y las herramientas completó 13 encargos, y en otra ronda 10 de 12; lo que falló se corrigió. Un pedal de SolidWorks de 29 piezas lo revisó y documentó DeepSeek por 0,11 $.
- **Pantalla frente a datos:** los textos de los bancos se compararon con lo que da cada comando y coinciden ([auditoría](reports/auditoria-2026-12.md)).
- Instalación desde cero siguiendo el README, en Linux.
- **Instalador en un Windows limpio** (contenedor de Windows Server 2022, sin Python, Node ni bibliotecas de Microsoft): instalar, usar, actualizar y desinstalar. Se repite en GitHub cuando cambia (`scripts/instalador/probar.ps1`); el 31-12-2026 volvió a pasar con lo que había en `main` ese día.
- **Todas las pruebas, por grupos, el 31-12-2026, antes de la petición 32:** en Windows (GitHub) pasan las cuatro tandas del servidor y la interfaz. En Linux también, salvo dos que solo valen en Windows (`test_installer`, por `SystemRoot`, y la que mide la memoria de un programa y sus hijos). Allí no estaban Gmsh, CalculiX ni los emuladores, y sus pruebas se saltan.

## Sin comprobar
- **Con cosas reales:** imprimir, cortar, montar, una placa con sus motores, unas barras de deformación, un celular con «Ver en mi mesa» y unas gafas.
- **Instalador:** el aviso de Windows por no ir firmado, sus ventanas a mano y Windows 10; la prueba automática instala en silencio.
- **Varias IA reales** trabajando juntas; solo se probó con IA simuladas.
- **Gestos** con una cámara de verdad.
- **Otros programas:** Bambu Studio, PrusaSlicer, Cura, un CAM que no sea FreeCAD, juntas desde un Fusion real.
- Pantalla táctil, lector de pantalla, teclado completo y navegadores que no sean Chrome.
- Publicar componentes en GitHub con `scripts/sincronizar.py --publicar`; solo se ensayó en local.
- Pasar todas las pruebas del servidor de una vez en el PC del dueño: el proceso se cerró a medias, quizá por falta de memoria. Por grupos y en GitHub pasan. En Linux, una tanda de `tests/forge` llegó a pedir 8,6 GB.

## Límites conocidos
- **Avisos en inglés:** se traducen los textos del servidor. Los nombres de materiales y las fichas de componentes siguen en español, y un aviso nuevo sale en español hasta añadirlo con `scripts/avisos.py`.
- Entre piezas unidas por una junta no se calcula el choque: si se atraviesan, sale un aviso y la simulación sigue.
- La física en vivo supone los rozamientos y piezas rígidas. Un motor en modo posición cede si la carga es grande.
- La primera simulación de un conjunto calcula las formas de choque y las guarda: 8 s en uno de 65 piezas. Son aproximadas: salen por capas, con hasta un 16 % de volumen de más o de menos por pieza.
- Pandeo lineal: una pieza real pandea antes. Calor solo en su estado final, sin radiación y con el aire como dato.
- La fatiga es un orden de magnitud con curvas de otros. El ventilador no entra en la deformación: no hay medidas.
- La cama de impresión se supone la que suele traer cada impresora. En Creality K1, Ender-3 V3 y Prusa MK4S hay medidas estimadas.
- La revisión de riesgos usa los límites de las juntas y no ve si otra pieza frena antes. Lo avisa.
- Al revisar un STEP las piezas se emparejan por nombre: si el CAD los cambia, salen como nuevas y como ausentes.
- En la Demo, un objeto llevado con la mano puede hundirse en otro.
- De los procesadores sueltos en una placa de KiCad solo se simulan el ATmega328P y el ATmega2560.
- **Brazo de metal** (`examples/brazo-metal`): la caja no la coge bien y fuera de su rutina hay posturas que chocan. **Prensa:** la palanca toca la mesa hacia los 46°. Son defectos de los ejemplos.
- El servidor recién abierto aparta 0,5 GB de memoria; con 600 piezas simuladas, unos 0,8.
