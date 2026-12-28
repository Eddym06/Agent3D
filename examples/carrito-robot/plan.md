# Plan: carrito robot que esquiva

Borrador de la directora. Nadie construye hasta que la persona lo diga.

## Qué tiene que hacer
Andar solo con pilas, mirar a los lados con un sensor que gira y no chocar: si ve algo cerca, frena, busca el lado más libre y sigue.

## Cómo sabremos que funciona
| Función | Prueba, sin anclar nada | Tiene que dar | Dio |
|---|---|---|---|
| Avanza solo | Encendido, con 2 s de camino libre | Más de 500 mm, desvío menor de 30 mm | 995 mm en 2,8 s, desvío 6 mm |
| Frena | Pared delante | Para a más de 60 mm sin tocarla | Sin tocarla; a 244 mm con el motor de antes |
| Mira | El servo barre | Al menos de 45 a 135 grados, sin atascarse | Barre y no choca en todo su recorrido, de -90 a 90 en la junta |
| Esquiva | Pared delante y un lado libre | Gira hacia el lado libre y vuelve a avanzar | Vio 415 mm a la izquierda y 800 a la derecha: giró a la derecha y siguió más de 3 m |
| No vuelca | Arrancar y frenar | Las dos ruedas y el apoyo siguen en el suelo | Las dos ruedas y la bola tocan el suelo al acabar cada prueba |
| Se monta | Choques en reposo y al mover, y orden de montaje | Ninguno inesperado | 0 solapes, recorrido limpio y 62 de 62 pasos bien, incluidos los 14 de cablear |
| Se cablea | Los 30 cables tendidos de verdad | Ninguno atraviesa una pieza ni otro cable, ni va por fuera | 30 de 30, unos 3,6 m en total. 16 avisos de curva cerrada, casi todos junto a un pin |
| Se abre | Quitar la carcasa | Cuatro tornillos, y se llega a pilas y USB | Cuatro tornillos y sale recta hacia arriba |

## Decidido y supuesto
- Dicho por la persona: ruedas, motores, pilas, puente H, servo, Arduino Mega y sensores ultrasónicos. Una IA hace la base con la electrónica y otra la carcasa.
- Supuesto, se puede cambiar: dos ruedas motrices atrás y una bola delante (gira frenando un lado); el servo mueve el sensor de delante y no la dirección; tres sensores (delante y uno a cada lado); impreso en PLA en una cama de 256 mm; pilas AA.

## Piezas compradas
| Pieza | En la biblioteca | Cuántas | Dónde va |
|---|---|---|---|
| Arduino Mega | `arduino_mega` | 1 | Encima, lado derecho, con el USB hacia delante |
| Puente H L298N | `driver_l298n` | 1 | Encima, lado izquierdo |
| Motor TT 1:48 | `motor_tt` | 2 | Debajo, atrás. Agujeros en x = -65,15 y z = 23,7 y 41,3; la pared lleva un paso para su tope redondo |
| Portapilas de 4 y de 2 AA | `battery_aa_4`, `battery_aa_2` | 1 y 1 | Encima: el de 4 atrás, el de 2 a la izquierda |
| Servo SG90 | `servo_sg90` | 1 | Delante, eje hacia arriba |
| Ultrasónico HC-SR04 | `hc_sr04` | 3 | Uno sobre el servo; uno a cada lado, delante |
| Tornillos y tuercas M3, y M2 del servo | `screw`, `nut` | Los que salgan | |

## Cómo funciona
- **Fuerza:** pilas → L298N → motor TT → eje con plano → prisionero → rueda → suelo.
- **Cuentas:** unos 0,7 kg supuestos. En una cuesta de 10 grados hacen falta unos 22 mN·m por rueda y el motor frenado da 78 a 6 V: sobra más de 3 veces.
- **Energía:** 6 AA en serie, 9 V. Van al 12V del L298N y al VIN del Mega. El L298N se queda unos 2 V: PWM de 190 como mucho para no pasar de 6 V en el motor. El servo se alimenta de la salida de 5 V del L298N, que **no** se une a la de 5 V del Mega.
- **Equilibrio:** el peso cae por delante del eje de las ruedas y por detrás de la bola. Se comprueba con las masas de verdad.
- Probado antes con un conjunto feo: 871 mm en línea casi recta, 3 mm de desvío, y se paró a 93 mm de la pared.

## Qué sujeta cada pieza
| Pieza | Qué la retiene | Cómo se quita |
|---|---|---|
| Rueda | Plano del eje y prisionero M3 con su tuerca | Aflojando el prisionero |
| Motor | Dos M3 pasantes a su soporte, que va atornillado a la placa con dos M3 | Dos tornillos |
| Mega, L298N | M3 sobre separadores de 5 mm | Desde arriba |
| Portapilas | Dos M3 cada uno | Las pilas salen hacia arriba |
| Servo | Dos M2 por sus orejas | Desde arriba |
| Sensor de delante | Soporte atornillado al brazo del servo | Dos tornillos |
| Sensores de lado | Soporte de la base con sus agujeros | Tornillos |
| Bola | Torre atornillada a la placa con dos M3, y un aro con otros dos | Quitando el aro |
| Carcasa | Cuatro M3 en los puntos comunes | Cuatro tornillos |

## Medidas comunes, en mm
Origen en el suelo, bajo el centro de la placa base. Delante +X, izquierda +Y, arriba +Z.

| Qué | Medida |
|---|---|
| Placa base | x de -120 a 120, y de -55 a 55, z de 44 a 48 |
| Eje de las ruedas motrices | x = -85, z = 32,5; ruedas de 65 × 20 |
| Cara del motor | y = ±55. Origen de la rueda en y = ±83,5, con el buje hacia el motor |
| Bola de apoyo | x = 90, y = 0, toca z = 0 |
| Tornillos de la carcasa, M3 | (-112, ±46) y (62, ±46) |
| Eje del servo | x = 90, y = 0 |
| Centros propuestos | 4 AA (-88, 0) · 2 AA (-22, 36) · Mega (0, -27) · L298N (32, 30) |
| Techo de la electrónica | z = 88, sin nada de la base más alto detrás de x = 70 |

## Conexiones
| De | A |
|---|---|
| 4 AA POS | 2 AA NEG |
| 2 AA POS | L298N 12V y Mega VIN |
| 4 AA NEG | L298N GND, Mega GND y servo GND |
| L298N 5V | Servo VCC |
| Mega 5V y GND | VCC y GND de los tres sensores |
| Mega D8, D4, D5 | ENA, IN1, IN2 (motor izquierdo: OUT1 a M1, OUT2 a M2) |
| Mega D9, D6, D7 | ENB, IN3, IN4 (motor derecho **cruzado**: OUT3 a M2, OUT4 a M1) |
| Mega D10 | Servo SIG |
| Mega D30 y D31, D32 y D33, D34 y D35 | TRIG y ECHO de delante, izquierda y derecha |

En la prueba, IN1 e IN3 en alto movían el carro hacia +X. `drives` de cada motor va a su junta `giro`, con `scale` 1.

## Por dónde van los cables
| Cables | Paso |
|---|---|
| Motores | Un agujero de 10 mm para cada uno, junto al portapilas de 2, en (-10, 11) y (-26, 11) |
| Sensores de los lados | Dos agujeros de 14 mm bajo el morro, en (62, ±24) |
| Servo | Túnel en el pie de atrás del servo |
| Pilas | Las salidas de los dos portapilas quedan enfrentadas; por eso el de 4 va girado 180 grados |

Donde varios cables comparten sitio (5V, GND, pilas) hace falta una regleta o conectores de palanca. No están dibujados.

## Reparto
| Módulo | Quién | Entrega | No puede invadir |
|---|---|---|---|
| Base | `base` | Placa, soportes, ruedas, bola, electrónica montada y cableada, y programa. Anda sola antes de entregar | Nada por encima de z = 88 detrás de x = 70 |
| Carcasa | `carcasa` | Tapa hueca de 2 mm de pared, bonita, con sus cuatro apoyos y huecos para USB, sensores y aire del L298N | Por dentro de la base. Cabe en x de -124 a 72, y de -60 a 60, z de 48 a 100; deja libre el giro del sensor de delante y 3 mm a las ruedas |

La carcasa puede empezar con estas medidas, y se entrega cuando la base esté aceptada.

## Orden
1. Base: comprado colocado, placa y soportes. Prueba: choques.
2. Base: ruedas y bola, cables y programa. Prueba: avanza y frena.
3. Carcasa por fuera. Prueba: choques en reposo y al girar el servo.
4. Directora: todo junto, la lista de arriba entera, y orden de montaje.

## Resultado
Cumple la lista, en simulación: es un borrador y no certifica el carrito real. El motor no pasó de 5 V.

La placa se imprime plana: los soportes de los motores y la torre de la bola son piezas sueltas. Antes, de una pieza, pedía 9 h 14 min y casi la mitad era soporte; ahora la placa tarda 1 h 52 min.

| Placa de impresión (Bambu Lab P1S, 0,4, capa de 0,2) | Tiempo | Material |
|---|---|---|
| Piezas pequeñas, PLA | 1 h 8 min | 42 g |
| Chasis, PLA | 1 h 52 min | 83 g |
| Carcasa, PLA, con soportes | 2 h 44 min | 105 g |
| Ruedas, PETG | 1 h 27 min | 45 g |
| Neumáticos, TPU 95A | 2 h 13 min | 31 g |

La impresora simulada sigue los cinco archivos sin avisos (el del chasis, en su versión anterior a los agujeros de los cables). El soporte del motor aguanta unas 9 veces una carga supuesta de 10 N y 0,5 N·m, calculado macizo.

Sin probar: la impresión real, un cable USB de verdad en su boca, cómo agarran los tornillos en el plástico, la resistencia de las demás piezas, el rozamiento real de la bola y la distancia de frenado con el motor nuevo. No lleva interruptor.

Las medidas del motor son las del plano de una tienda; otras marcas cambian un poco: mide el tuyo antes de imprimir.

Supuesto al construirlo: bola de acero de 20 mm, el Mega con M2,5 y los portapilas con M3x6 avellanados desde dentro.
