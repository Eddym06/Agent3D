# Simular una placa en tiempo real

Plan del 26-12-2026. La idea del dueño: KiCad diseña y Agent3D ejecuta. Aquí está cómo, qué se midió y en qué orden. Cómo se reparten los datos KiCad y Agent3D está en `docs/kicad.md`.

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

**Qué dice y qué no.** Hasta unos 200 nudos cabe todo a la vez. A partir de ahí hace falta partir la placa. La medida no incluye calcular la corriente de cada diodo o transistor, ni una placa real: la cifra final será peor. La red es simétrica; con transistores no lo es y cuesta cerca del doble.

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
| 1. Puente con ngspice | Hecho por DeepSeek en `pcb-viva`; probado, falta unirlo |
| 2. Fórmulas de cada pieza, comparadas con ngspice | En marcha, DeepSeek |
| 3. Unirlas al montaje en vivo, por trozos | En cola, DeepSeek |
| 4. Leer la placa de KiCad | En marcha, DeepSeek, en `pcb-placa` |
| 5. Pistas: caída de voltaje y calor | En cola, DeepSeek |
| 6. **Motor rápido:** el código generado, en el mismo proceso que emula el Arduino | Por aprobar. Los pasos 2 y 3 quedan como referencia para comprobarlo |
| 7. Reguladores promediados y combinaciones preparadas | Por aprobar, después del 6 |
| 8. Osciloscopio y avisos en la placa 3D | Por aprobar |

El 6 va en el proceso del emulador por dos razones: cada cambio de un pin entra en el circuito en su instante exacto, sin mandar mensajes entre programas, y Node ya convierte ese código en código máquina, así que no hace falta añadir un compilador.

## Límites que no se van a quitar
Es una estimación: no certifica una placa. No se simulan antenas, interferencias, impedancia ni señales de alta velocidad. Un chip sin modelo se ve, está conectado y sale marcado «sin simular».
