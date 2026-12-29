# Simular una placa en tiempo real

Plan del 26-12-2026. La idea del dueño: KiCad diseña y Agent3D ejecuta. Aquí está cómo, qué se midió y en qué orden. Cómo se reparten los datos KiCad y Agent3D está en `docs/kicad.md`.

## Cómo está hoy
**Funciona.** Se importa la placa, se le pone una fuente (`supply`) o una placa Arduino y se enciende con `electronics.start`: el circuito, el programa emulado, los motores y la física van con el mismo reloj. Los botones y potenciómetros se mueven en marcha.

Medido el 26-12-2026 en el equipo del dueño, con otros programas abiertos. «Cálculo» es lo que tarda el motor en hacer un segundo de placa; el error es contra ngspice con las mismas piezas:

| Placa | Piezas simuladas | Cálculo por segundo | Error contra ngspice |
|---|---|---|---|
| Luna, un corazón de LED (sencilla) | 33 de 35 | 5 ms | 0,010 V como mucho (0,17 %) |
| Puente H con motor (control de motores) | 26 de 28 | 2 a 4 ms | 0,003 V como mucho donde pasa corriente |
| Jetson AGX Thor, ejemplo de KiCad (1125 piezas) | unas 790; 113 no se montan (DNP), el resto son conectores y chips sin modelo | 0,13 a 0,16 s, midiendo el calor (antes 84 ms) | 173 de 182 nudos a menos de 0,010 V |
| La misma, encendida con una sola fuente de 20 V y sus 8 reguladores conmutados | igual | 0,19 a 0,21 s ya encendida; el primer medio segundo, casi 3 s | sin comparar |
| La misma, con un Arduino Uno moviendo 12 MOSFET por PWM | igual | 0,43 a 0,47 s con el emulador y los mensajes, midiendo el calor de cada pieza | sin comparar con el PWM en marcha |
| Kamocat, puente H de internet (github.com/kamocat/hbridge) con Uno, fuente y motor | 30 piezas: 4 MOSFET, bipolares, 74HC00 y regulador de 5 V | 0,53 a 0,65 s con el emulador y los mensajes, con PWM de 490 Hz | salida 0,05 V de media con 1 A; calor de un MOSFET, 3 % |

En el navegador, la Jetson sin Arduino va a 1,01 veces el tiempo real y 44 imágenes por segundo. Tarda unos 13 s en importarse y 2,7 s en encender.

**Qué hay que saber de esas cifras:**
- En la Jetson, las filas primera y tercera ponen diez fuentes en las salidas de los reguladores. Su procesador, el USB y los demás chips grandes no se simulan: no consumen nada, y los reguladores van casi en vacío.
- El primer tramo de 5 ms cuesta más (unos 110 ms): se preparan las combinaciones. Se nota como un tirón al encender.
- De los nueve nudos con más error, cinco quedan entre un LED y un transistor apagados: no pasa corriente y su tensión no dice nada. Llegan a 1,1 V de diferencia.
- En la Luna, ocho resistencias y el fusible no traen valor en KiCad: se suponen 1 kΩ y 1 A, y se dice. En el puente H, el tiristor se cambió por un diodo en los dos lados para poder comparar.
- El arranque de un motor con MOSFET tiene 1,2 % de error medio; en los flancos, un instante puede separarse mucho más.

Circuitos sueltos, en `tests/electronics/test_fast.py`: RC 0,014 %, RLC 0,07 %, puente de diodos 0,012 %, zener 0,07 %, amplificador 0,09 %, inversor 0,008 %, regulador lineal 0,012 %. El 555 se separa 8 mV de media, y el triac se compara con su recta (codo y resistencia), porque ngspice no trae uno.

### Cómo se ve
La placa importada se dibuja con **los modelos 3D del KiCad instalado**: `electronics/looks.py` se lo pide a `kicad-cli` sobre una copia temporal y guarda el resultado en `exportes/placas-3d` de este equipo. Los LED se encienden en esos modelos según su corriente. Luna y el puente H tardan unos 2 s la primera vez.
- Sin KiCad, sin el archivo original o si ya cambió, cada pieza es una caja del tamaño de sus pads. También las que no traen modelo: la Jetson los guarda en una carpeta de su autor que no viene con el ejemplo.
- Con más de 1500 tramos de pista no se dibujan las pistas: en la Jetson pesaban 134 MB y tardaban un minuto.
- Si se mueve una pieza en Agent3D, el dibujo no la sigue: manda el sitio que tiene en KiCad.

### Cámara térmica
El termómetro del panel Montaje, o `electronics.thermal`, pinta cada pieza por sus grados, con leyenda y las cinco más calientes. La placa también se pinta. Lo que no tiene datos de calor (chips, conectores, Arduino y motor) sale gris.
- El motor suma los vatios de cada pieza en cada salto, no en un instante: con PWM es lo que cuenta. Un MOSFET suma los de su diodo interno.
- Los grados salen de esos vatios y de cifras típicas de su encapsulado (`PACKAGES` en `warmth.py`) o de la `rth_ja` de su hoja. Sin disipador y con el aire a 25 °C.
- El calor pasa por la placa de una pieza a otra: una rejilla de unas 1600 celdas con el cobre de cada sitio (`electronics/warmth.py`). Menos del 5 % de error frente a la solución exacta de un punto caliente en una lámina; 0,16 ms por paso con 800 piezas.
- **El calor cambia cómo conduce cada pieza** (diodos, transistores, MOSFET, LED y reguladores), con las leyes de SPICE: un MOSFET caliente resiste más y se calienta más. Uniones a menos de 3 mV de ngspice a 25 y 100 °C.
- El calor tarda minutos. `electronics.thermal` con `speed` (hasta 100) acelera solo el calor, y `settled` dice a cuántos grados acabará cada pieza.
- Visto en Chrome con Kamocat y el motor frenado a 1,2 A: `Q8` disipa 0,33 W y sube a 41 °C en 90 s; el regulador, a 32 °C. 10 s simulados tardan 9,8 s de reloj con la página abierta. Frente a ngspice solo se han comparado los vatios; los grados, con nada real.

### Reguladores conmutados
`electronics/switching.py` pone la media de cada regulador, sin sus pulsos: tensión de salida según su divisor, corriente de entrada según su rendimiento, límite de corriente, tensión mínima, pata de encendido, arranque suave y calor. Reconoce 179 de los 350 reguladores conmutados de KiCad con bobina fuera o dentro.
- Medido: 5,03 V con 1 A, corta a 3 A en corto, no arranca con 4 V. Un regulador suelto se calcula a más de 200 veces el tiempo real. En la Jetson, seis de ocho dan su tensión; `U65` se queda en 19,6 V porque pide 20,4 con 20 V de entrada, y `U11` y `U75` siguen apagados porque los manda un chip que no se simula o su divisor de encendido no llega al umbral.
- Límites: solo reductores y elevadores. El rizado sale de una fórmula. La respuesta a un golpe de carga no se ha comparado. Las cifras de la tabla son de catálogo y no se han leído en su hoja, salvo la referencia del SiC431.
- La pata de encendido que solo va a chips sin simular se da por encendida.

### Procesadores
Un ATmega328P, un ATmega2560, un ATmega32U4 o un RP2040 suelto en una placa de KiCad ejecuta su programa con el mismo emulador que el Uno, el Mega, la Leonardo y la Pico (`electronics/processors.py`). Vive de su pata VCC: a 3,3 V sus pines dan 3,3 V, y sin tensión no hace nada. Se le pone el programa con `electronics.apply`, como a un Arduino, y los pines llevan el nombre de Arduino.
- Probado con una placa de internet que lleva un ATmega328P-A: se importa, se reconoce solo, y con 5 V en su red de alimentación el programa mueve sus pines.
- El RP2040 se alimenta a 3,3 V (de 2,7 a 3,6) y se compila como una Raspberry Pi Pico. Probado con cables y piezas sueltas, no con una placa de KiCad real.
- Límites: los ATmega, siempre a 16 MHz aunque lleven otro cristal, y consumo supuesto de 12 mA a 5 V (25 mA el RP2040). Los STM32F103, F401 y F411 sueltos también ejecutan (`docs/stm32.md`). Los demás (ESP32, otras STM32, el módulo Jetson) no ejecutan nada ni consumen; un ESP32 en su placa DevKit sí ejecuta (`docs/esp32.md`).

### Señales rápidas
`electronics.board_check` con `rise_ns` (lo que tarda el flanco) mira las pistas como líneas (`electronics/signals.py`): impedancia, retardo, pérdida, rebote al final, y en los pares su impedancia y su desajuste. Avisa de lo que rebota, de los pares descuadrados y de las pistas sin plano debajo.
- La sección de cada pista se resuelve como campo eléctrico, con las capas y aislantes del archivo de KiCad. Frente a las soluciones conocidas: menos de 1,5 % sobre un plano y menos de 3,5 % entre dos. El rebote, a menos del 1 % de ngspice.
- En la Jetson encuentra 107 pares, de 79 a 105 Ω; lo normal en pares de ese tipo es de 85 a 100. Toda la placa, 9 s.
- Límites: es un cálculo aparte, no entra en la simulación en vivo. Sin vías, sin interferencia entre señales y sin lo que hay dentro de los chips. Una red con ramas se calcula como una línea seguida.

### Cómo está hecho
- `firmware/host/solver.mjs`: el motor. `rig.mjs`: el proceso que lleva el circuito y todas las placas emuladas. `electronics/fast.py`: de las piezas al motor, y de las piezas a ngspice para comprobar. `electronics/rig.py`: lo une al montaje en vivo.
- Sin piezas sueltas en el montaje se sigue usando el cálculo sencillo de antes.
- `electronics/recognize.py` decide qué pieza es cada huella de KiCad. Un transistor solo se reconoce si KiCad dice qué es cada pata.

### Límites
- Los puentes H con bipolares y PWM son lo que más cuesta: 30 piezas gastan más que las 1125 de la Jetson. Con dos o tres así en una placa, no llegará a tiempo real.
- En Kamocat, si el condensador de arranque (`C13`) está vacío, `Q17` queda a medio abrir. Ahí los vatios se separan mucho de los de ngspice; el programa de prueba lo carga antes.
- Transistores sin efecto Early ni capacidad puerta-drenador; las uniones no guardan carga.
- Los sensores hablan con el programa, pero no mueven el circuito analógico.
- La corriente de un pin es la media del tramo de 5 ms. Con varias placas, una puede ir unos microsegundos por delante.
- Los grados son una estimación: aire quieto, sin disipador y con cifras típicas si no hay hoja. KiCad no da ningún dato de calor. No se ha comparado con ninguna placa real.
- La bobina de los motores es supuesta. Se avisa de una pieza forzada, pero sigue funcionando: solo el fusible se funde.

## La idea
1. **KiCad no simula nada para nosotros.** Leemos su archivo: piezas, conexiones y pistas. No se espera a ngspice ni se exporta un modelo reducido desde KiCad.
2. **Al abrir la placa se prepara el cálculo una vez.** Las conexiones no cambian mientras funciona, así que el orden de las cuentas se decide una sola vez y se genera código a la medida de esa placa.
3. **La placa se parte en trozos** que solo se hablan por sus uniones. Cada uno va a su ritmo, y el que no cambia no se calcula.
4. **ngspice es el juez, no el motor.** Sirve para comprobar nuestras piezas y para un análisis fino de un trozo, sin prisa.

## Qué método para cada parte
| Parte de la placa | Cómo se calcula |
|---|---|
| Arduino, puertas, registros | Por sucesos: solo cuando cambia una entrada. Cada chip es su comportamiento, no sus transistores |
| MOSFET, diodos y transistores que conmutan | Por tramos rectos: encendido o apagado, con su resistencia. Las matrices de cada combinación se guardan ya preparadas |
| Amplificadores, sensores, señales suaves | Curvas completas con Newton, solo en su trozo |
| Reguladores conmutados (cientos de kHz) | Promediados: se calcula la salida, no cada pulso. Si se pide, se mira cada pulso más despacio que el tiempo real |
| Pistas | Una resistencia. Sus bobinas y condensadores solo importan con flancos muy rápidos |
| Calor | Aparte, unas pocas veces por segundo |
| Motores, servos, sensores | La física que ya existe, unida cada milisegundo |

## Qué se midió
Código generado para una red fija, ejecutado con Node, que ya usamos para emular el Arduino. Matriz simétrica con unas 1,5 ramas por nudo. Un solo núcleo, equipo con otros trabajos en marcha. Se repite con `node scripts/medidas/circuito.mjs`.

| Nudos | Preparar | Rehacer la matriz | Resolver | Velocidad, con pasos de 10 µs y dos vueltas de Newton |
|---|---|---|---|---|
| 40 | 1 ms | 0,18 µs | 0,18 µs | 14 veces el tiempo real |
| 200 | 4 ms | 0,78 µs | 0,69 µs | 3,4 veces |
| 1000 | 28 ms | 6,6 µs | 5,2 µs | 0,43: **no llega** |
| 2000 | 60 ms | 12,4 µs | 11,3 µs | 0,21: **no llega** |

En Python, resolver 40 nudos con `numpy.linalg.solve` cuesta 11 µs, y 200 nudos, 291 µs. Con scipy, 200 nudos son 175 µs de rehacer y 12 de resolver.

**Qué dice y qué no.** Por la fuerza, hasta unos 200 nudos cabe todo a la vez. Para más hay que cambiar de método, como en el apartado siguiente. La medida no incluye calcular la corriente de cada diodo o transistor, ni una placa real: la cifra final será peor. La red es simétrica; con transistores no lo es y cuesta cerca del doble.

### Lo que de verdad acelera: reducir y saltar
Tres ideas juntas, medidas con `node scripts/medidas/circuito-sucesos.mjs`:
1. **Reducir sin perder nada.** Las cuentas solo necesitan los nudos con condensador, diodo, transistor o fuente. Los demás se eliminan de forma exacta: comparado con la red entera, 10⁻¹⁵ V de diferencia. Si alguien mira uno, se recupera.
2. **Diodos y transistores por tramos:** umbral y resistencia en vez de la curva entera.
3. **Saltar hasta el siguiente suceso.** Entre dos cambios (un flanco del PWM, un diodo que se abre) la solución es una fórmula exacta: se avanza de golpe hasta 1 ms en vez de cien pasos de 10 µs. Cada combinación de encendidos se prepara una vez y se guarda.

Red inventada, PWM de 490 Hz, 20 ms de placa. El error se mide contra la red entera con diodos exponenciales y pasos de 1 µs:

| Nudos | Condensadores y diodos | Entera, 10 µs | Reducir y saltar | Error medio y máximo |
|---|---|---|---|---|
| 200 | 20 y 10 | 1,6 veces el tiempo real | 74 | 0,07 % y 0,67 % |
| 1000 | 40 y 20 | 0,43 | 54 | 0,03 % y 0,59 % |
| 2000 | 60 y 30 | 0,16 | 7 | 0,02 % y 0,23 % |

**Cuidado con estas cifras:** es una red inventada que solo pasó por una o dos combinaciones de diodos, sin transistores, bobinas ni Arduino. Crece deprisa con el número de condensadores, por eso se sigue partiendo la placa. Con conmutación de cientos de kHz hay muchos más sucesos por segundo: ahí se promedia. Falta medirlo con una placa real.

**ngspice prepara, una sola vez.** De cada pieza saca su umbral, su resistencia y sus tablas, que se guardan. Así la precisión viene de SPICE y la velocidad, de nuestro motor. KiCad no puede dar ese archivo; lo hacemos nosotros con el ngspice que trae.

## Si aun así no llega
En este orden, y siempre a la vista:
1. Agrandar el paso en los trozos tranquilos.
2. Promediar las conmutaciones rápidas.
3. Dejar los trozos que nadie mira en su modelo sencillo.
4. Bajar la velocidad y decirlo: «va a 0,6 del tiempo real». Nunca se finge el reloj.

La tarjeta gráfica no ayuda en una sola placa: mandar y recoger el trabajo cuesta más que hacerlo. Sirve para miles de variantes a la vez (tolerancias) y para mapas de calor.

## Orden
| Paso | Estado |
|---|---|
| 1. Puente con ngspice | Hecho |
| 2. Fórmulas de cada pieza, comparadas con ngspice | Hecho; `transient` queda de referencia lenta |
| 3. Unirlas al montaje en vivo | Hecho con el motor rápido |
| 4. Leer la placa de KiCad | Hecho |
| 5. Pistas: caída de voltaje y calor | Hecho (`electronics.board_check`) |
| 6. **Motor rápido** | Hecho |
| 7. Reguladores conmutados promediados | Hecho: reductores y elevadores |
| 7b. Procesadores | ATmega328P y ATmega2560 |
| 7c. Señales rápidas | Primera versión, en la comprobación de la placa |
| 8. Osciloscopio y avisos en la placa 3D | Por aprobar |

El 6 va en el proceso del emulador por dos razones: cada cambio de un pin entra en el circuito en su instante exacto, sin mandar mensajes entre programas, y Node ya convierte ese código en código máquina, así que no hace falta añadir un compilador.

## De dónde salen las cifras
KiCad casi nunca trae cifras eléctricas ni térmicas. Cada cifra de una pieza importada tiene uno de estos orígenes, y la placa lo recuerda (`board.components.*.origins` en `electronics.get`):

| Origen | Qué es |
|---|---|
| hoja de datos | Leída en la hoja del fabricante, con dirección y página. 25 partes comunes vienen en `plugins/electronics/figures.json`; las demás las trae la IA |
| catálogo | La tabla corta por número de parte de `recognize.py`, redondeada |
| descripción de KiCad | El valor de la pieza o lo que dice su descripción |
| supuesta | La de la ficha genérica o una suposición |
| puesta a mano | La cambió alguien con `electronics.apply`. Se conserva al reimportar; las demás se calculan de nuevo |

El número de parte se toma del campo del fabricante (`MPN`) y, si no lo hay, del valor. Ha de ser el mismo: un 2N7002K no es un 2N7002, ni un BC547 un BC547B.

`electronics.figures` sin parámetros lista las piezas con cifras supuestas y la hoja que traiga KiCad. Con `part`, `figures`, `url` y `page` guarda lo que la IA leyó: se aplica a las piezas iguales (se deshace) y queda en `cifras_piezas.json`, en la carpeta de datos del usuario, para otras placas. Deshacer no borra esa memoria; se corrige guardando otra vez. El programa no descarga hojas.

Cuando la hoja solo garantiza un máximo o un mínimo se usa ese y va anotado en `figures.json` (`notes`).

La `rth_ja` de la hoja cambia los grados en vivo, repartida entre el aire y la placa. Nunca cuenta menos de la mitad de la típica: algunas hojas miden sobre una placa llena de cobre.

## Límites que no se van a quitar
Es una estimación: no certifica una placa. No se simulan antenas ni interferencias; las señales rápidas se calculan aparte y son un borrador. Un chip sin modelo se ve, está conectado y sale marcado «sin simular».
