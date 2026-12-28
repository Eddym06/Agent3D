# Carrito robot: guía de construcción

Edición 707A20. 98 piezas de 36 tipos, 48 pasos, 0,819 kg.

## Antes de empezar
Carrito robot que anda solo y esquiva. Todo lo calculado es un borrador: no certifica el carrito real.

Antes de imprimir: mide tus motores, tu servo y tus portapilas. Las marcas cambian un poco y los agujeros salen de medidas de tienda.
Impresión calculada para una Bambu Lab P1S con boquilla de 0,4 y cama PEI texturizada. Con otra impresora hay que laminar de nuevo. Imprime primero la placa de piezas pequeñas y prueba en ella tornillos y tuercas.
La carcasa lleva soportes solo por dentro; las demás piezas no llevan.

Herramientas: llaves Allen de 0,9, 1,5, 2 y 2,5 mm, llave fija de 5,5 mm y soldador para los cables de los motores.

Conexiones, siempre sin pilas:
4 AA rojo a 2 AA negro. 2 AA rojo a L298N 12V y a Mega VIN. 4 AA negro a L298N GND, Mega GND y servo marrón.
L298N 5V solo al rojo del servo. No lo unas a los 5V del Mega.
Quita los puentes ENA y ENB del L298N. Mega D8 a ENA, D4 a IN1, D5 a IN2, D9 a ENB, D6 a IN3, D7 a IN4.
Motor izquierdo en OUT1 y OUT2; el derecho en OUT3 y OUT4, cruzado. Si una rueda gira al revés, cambia sus dos cables.
Mega D10 a la señal del servo.
Sensores: VCC a Mega 5V y GND a Mega GND. TRIG y ECHO: delante D30 y D31, izquierda D32 y D33, derecha D34 y D35.

Primera prueba: con las ruedas en el aire. El carrito no tiene interruptor: anda en cuanto pones las pilas. No conectes el USB y las pilas a la vez la primera vez.

## Qué comprar
- [ ] 20 × Tuerca M3 (Acero S235; 5,5 × 6,3 × 2,4 mm; 7,2 g; paso 3, 8, 11, 17, 37, 40, 41, 43, 46)
  Tuerca M3
- [ ] 4 × Tornillo M3x8 avellanado del soporte (Acero S235; 5,5 × 5,5 × 8 mm; 2,3 g; paso 4)
  Tornillo M3x8 avellanado del soporte (Allen, cabeza cónica)
- [ ] 2 × Tornillo M3x12 avellanado de la torre (Acero S235; 5,5 × 5,5 × 12 mm; 1,2 g; paso 6)
  Tornillo M3x12 avellanado de la torre (Allen, cabeza cónica)
- [ ] 1 × Portapilas de 4 AA (pilas4) (ABS; 58,5 × 63 × 15 mm; 110 g; paso 7)
  Portapilas de 4 pilas AA en serie con cables, base de unos 58 x 63 mm, y 4 pilas AA
- [ ] 4 × Tornillo M3x6 avellanado de portapilas (Acero S235; 5,5 × 5,5 × 6 mm; 1,8 g; paso 9, 12)
  Tornillo M3x6 avellanado de portapilas (Allen, cabeza cónica)
- [ ] 1 × Portapilas de 2 AA (pilas2) (ABS; 58,5 × 32 × 15 mm; 57 g; paso 10)
  Portapilas de 2 pilas AA con cables, base de unos 58 x 32 mm, y 2 pilas AA
- [ ] 1 × Arduino Mega 2560 R3 (mega) (ABS; 107,6 × 53,3 × 12,5 mm; 37 g; paso 13)
  Arduino Mega 2560 R3, con cable USB tipo B
- [ ] 4 × Tuerca M2,5 del Mega (Acero S235; 5 × 5,8 × 2 mm; 1,1 g; paso 14)
  Tuerca M2,5 del Mega
- [ ] 4 × Tornillo M2,5x10 del Mega (Acero S235; 4,5 × 4,5 × 12,5 mm; 2,7 g; paso 15)
  Tornillo M2,5x10 del Mega (Allen de cabeza cilíndrica o de botón)
- [ ] 1 × Controlador L298N (puente) (Aluminio 6061-T6; 43,5 × 43,2 × 27 mm; 26 g; paso 16)
  Módulo L298N con regulador de 5 V
- [ ] 2 × Tuerca M2 del puente (Acero S235; 4 × 4,6 × 1,6 mm; 0,3 g; paso 17)
  Tuerca M2 del puente
- [ ] 2 × Tornillo M3x10 de placa (Acero S235; 5,5 × 5,5 × 13 mm; 2,1 g; paso 18)
  Tornillo M3x10 de placa (Allen de cabeza cilíndrica o de botón)
- [ ] 2 × Tornillo M2x10 del puente (Acero S235; 3,8 × 3,8 × 12 mm; 0,8 g; paso 19)
  Tornillo M2x10 del puente (Allen de cabeza cilíndrica o de botón)
- [ ] 1 × Servo SG90 (servo) (ABS; 32,5 × 12,2 × 26,5 mm; 8,2 g; paso 20)
  Servo SG90 con sus brazos
- [ ] 2 × Tornillo M2x8 del servo (Acero S235; 3,8 × 3,8 × 10 mm; 0,6 g; paso 21)
  Tornillo M2x8 del servo (Allen de cabeza cilíndrica o de botón)
- [ ] 1 × Brazo del servo (servo) (Nailon PA12; 22,5 × 7 × 4 mm; 0,8 g; paso 22)
  Viene con el servo
- [ ] 3 × HC-SR04 (ABS; 45 × 20 × 13,6 mm; 27 g; paso 23, 25, 30)
  Sensor ultrasónico HC-SR04 de 4 patas
- [ ] 12 × Tornillo M2x4 de sensor (Acero S235; 3,8 × 3,8 × 6 mm; 2,7 g; paso 24, 26, 31)
  Tornillo M2x4 de sensor (Allen de cabeza cilíndrica o de botón)
- [ ] 2 × Prisionero M2 del brazo (Acero S235; 1,6 × 1,6 × 2,5 mm; 0,1 g; paso 28, 29)
  Prisionero M2x2,5 sin cabeza, Allen de 0,9 mm
- [ ] 1 × Bola de apoyo de acero 20 mm (Acero S235; 20 × 20 × 20 mm; 32,9 g; paso 32)
  Bola de acero de 20 mm
- [ ] 2 × Tornillo M3x8 avellanado (Acero S235; 5,5 × 5,5 × 8 mm; 0,9 g; paso 34)
  Tornillo M3x8 avellanado (Allen, cabeza cónica)
- [ ] 2 × Eje del motor (ABS; 5,4 × 5,4 × 36,6 mm; 3,2 g; paso 35, 38)
  Viene con el motor TT
- [ ] 2 × Motor (ABS; 70 × 22,4 × 22,4 mm; 58 g; paso 35, 38)
  Motor TT 1:48 de 3-6 V con el eje a los dos lados (cabo de 5,4 mm con dos planos). Mide el tuyo antes de imprimir: agujeros a 17,6 mm entre sí
- [ ] 4 × Tornillo M3x25 del motor (Acero S235; 5,5 × 5,5 × 28 mm; 7,6 g; paso 36, 39)
  Tornillo M3x25 del motor (Allen de cabeza cilíndrica o de botón)
- [ ] 2 × Prisionero M3x8 de rueda (Acero S235; 5,5 × 5,5 × 11 mm; 1,9 g; paso 42, 44)
  Tornillo M3x8 Allen de cabeza cilíndrica
- [ ] 4 × Tornillo M3x8 de la carcasa (Acero S235; 5,7 × 5,7 × 9,7 mm; 2,7 g; paso 47)
  Tornillo M3x8 de la carcasa (Allen de cabeza cilíndrica o de botón)

## Qué imprimir
- [ ] 1 × Chasis de la base (PLA; 240 × 110 × 25 mm; 138,8 g; paso 1)
- [ ] 1 × Soporte del motor derecho (PLA; 37 × 16,9 × 25 mm; 5,1 g; paso 2)
- [ ] 1 × Soporte del motor izquierdo (PLA; 37 × 16,9 × 25 mm; 5,1 g; paso 2)
- [ ] 1 × Torre de la bola (PLA; 37 × 37 × 38,5 mm; 44,9 g; paso 5)
- [ ] 1 × Soporte del sensor de delante (PLA; 15 × 45 × 26 mm; 4,4 g; paso 27)
- [ ] 1 × Aro que retiene la bola (PLA; 37 × 37 × 2,5 mm; 2,4 g; paso 33)
- [ ] 2 × Neumático (TPU 95A; 64,9 × 65 × 20 mm; 53,6 g; paso 41, 43)
- [ ] 2 × Rueda (PETG; 55 × 55 × 28 mm; 55,6 g; paso 41, 43)
- [ ] 1 × Carcasa (PLA; 192 × 120 × 46 mm; 105,5 g; paso 45)
- [ ] 1 × Franja del techo (PLA; 128 × 24 × 4 mm; 7,5 g; paso 48)

## Herramientas
- Llave Allen de 2 mm (paso 4, 6, 9, 12, 15, 34, 47)
- Llave Allen de 2,5 mm (paso 18, 36, 39, 42, 44)
- Llave Allen de 1,5 mm (paso 19, 21, 24, 26, 31)
- Llave Allen de 0,9 mm (paso 28, 29)
- Llave fija de 5,5 mm (paso 37, 40)

## Armado

### [ ] 1. Coloca el chasis
Repasa los agujeros y comprueba que las tuercas entran en sus huecos de abajo.
Piezas: 1 × Chasis de la base

### [ ] 2. Pon los soportes de los motores
Por debajo. La pared queda hacia fuera y el nervio hacia dentro.
Piezas: 1 × Soporte del motor derecho; 1 × Soporte del motor izquierdo

### [ ] 3. Mete las tuercas de los soportes
Por debajo, en sus huecos.
Piezas: 4 × Tuerca M3 del soporte

### [ ] 4. Atornilla los soportes
Cuatro M3x8 avellanados. Las cabezas tienen que quedar a ras: encima va el portapilas.
Piezas: 4 × Tornillo M3x8 avellanado del soporte
Herramienta: Llave Allen de 2 mm

### [ ] 5. Pon la torre de la bola
Por debajo, con el hueco de la bola hacia abajo.
Piezas: 1 × Torre de la bola

### [ ] 6. Atornilla la torre
Dos M3x12 avellanados. Rosca en el plástico.
Piezas: 2 × Tornillo M3x12 avellanado de la torre
Herramienta: Llave Allen de 2 mm

### [ ] 7. Coloca el portapilas de 4
Sin pilas. Los cables salen hacia atrás.
Piezas: 1 × Portapilas de 4 AA (pilas4)

### [ ] 8. Mete las tuercas del portapilas de 4
Por debajo, en sus huecos.
Piezas: 2 × Tuerca M3 de portapilas

### [ ] 9. Atornilla el portapilas de 4
Tornillos avellanados, desde dentro.
Piezas: 2 × Tornillo M3x6 avellanado de portapilas
Herramienta: Llave Allen de 2 mm

### [ ] 10. Coloca el portapilas de 2
Sin pilas.
Piezas: 1 × Portapilas de 2 AA (pilas2)

### [ ] 11. Mete las tuercas del portapilas de 2
Por debajo.
Piezas: 2 × Tuerca M3 de portapilas

### [ ] 12. Atornilla el portapilas de 2
Tornillos avellanados, desde dentro.
Piezas: 2 × Tornillo M3x6 avellanado de portapilas
Herramienta: Llave Allen de 2 mm

### [ ] 13. Coloca el Arduino Mega
Sobre los separadores, con el USB hacia delante. Carga antes el programa.
Piezas: 1 × Arduino Mega 2560 R3 (mega)

### [ ] 14. Mete las tuercas del Mega
Son M2,5, por debajo.
Piezas: 4 × Tuerca M2,5 del Mega

### [ ] 15. Atornilla el Mega
Cuatro M2,5x10. Sin apretar de más: la placa no debe doblarse.
Piezas: 4 × Tornillo M2,5x10 del Mega
Herramienta: Llave Allen de 2 mm

### [ ] 16. Coloca el controlador L298N
Piezas: 1 × Controlador L298N (puente)

### [ ] 17. Mete las tuercas del L298N
Dos M3 por el lado de fuera y dos M2 por el de dentro.
Piezas: 2 × Tuerca M2 del puente; 2 × Tuerca M3 de placa

### [ ] 18. Atornilla el L298N con los M3
Piezas: 2 × Tornillo M3x10 de placa
Herramienta: Llave Allen de 2,5 mm

### [ ] 19. Atornilla el L298N con los M2
Piezas: 2 × Tornillo M2x10 del puente
Herramienta: Llave Allen de 1,5 mm

### [ ] 20. Coloca el servo
El eje queda hacia delante.
Piezas: 1 × Servo SG90 (servo)

### [ ] 21. Atornilla el servo
Rosca en el plástico: despacio y sin pasarse.
Piezas: 2 × Tornillo M2x8 del servo
Herramienta: Llave Allen de 1,5 mm

### [ ] 22. Pon el brazo del servo
Antes, enciende el servo y mándalo a 90 grados: así el sensor mirará al frente.
Piezas: 1 × Brazo del servo (servo)

### [ ] 23. Coloca el sensor izquierdo
Con las patas hacia dentro.
Piezas: 1 × HC-SR04 (ojo_i)

### [ ] 24. Atornilla el sensor izquierdo
Rosca en el plástico.
Piezas: 4 × Tornillo M2x4 de sensor
Herramienta: Llave Allen de 1,5 mm

### [ ] 25. Coloca el sensor derecho
Con las patas hacia dentro.
Piezas: 1 × HC-SR04 (ojo_r)

### [ ] 26. Atornilla el sensor derecho
Rosca en el plástico.
Piezas: 4 × Tornillo M2x4 de sensor
Herramienta: Llave Allen de 1,5 mm

### [ ] 27. Coloca el soporte en el brazo del servo
El brazo queda entre los dos faldones.
Piezas: 1 × Soporte del sensor de delante

### [ ] 28. Aprieta los prisioneros del brazo, a la izquierda
Solo hasta que toque el brazo.
Piezas: 1 × Prisionero M2 del brazo (tapr_i)
Herramienta: Llave Allen de 0,9 mm

### [ ] 29. Aprieta los prisioneros del brazo, a la derecha
Solo hasta que toque el brazo.
Piezas: 1 × Prisionero M2 del brazo (tapr_d)
Herramienta: Llave Allen de 0,9 mm

### [ ] 30. Coloca el sensor de delante
Piezas: 1 × HC-SR04 (ojo_d)

### [ ] 31. Atornilla el sensor de delante
Rosca en el plástico.
Piezas: 4 × Tornillo M2x4 de sensor
Herramienta: Llave Allen de 1,5 mm

### [ ] 32. Mete la bola de apoyo
Dale la vuelta al carrito para este paso y los tres siguientes. La bola tiene que girar suelta.
Piezas: 1 × Bola de apoyo de acero 20 mm

### [ ] 33. Tapa la bola con el aro
El lado avellanado hacia fuera.
Piezas: 1 × Aro que retiene la bola

### [ ] 34. Atornilla el aro
Rosca en el plástico.
Piezas: 2 × Tornillo M3x8 avellanado
Herramienta: Llave Allen de 2 mm

### [ ] 35. Coloca el motor izquierdo
El tope redondo entra en su agujero de la pared. Suelda antes los cables.
Piezas: 1 × Eje del motor TT (mi); 1 × Motor TT (mi)

### [ ] 36. Atornilla el motor izquierdo
Dos M3x25, de fuera a dentro.
Piezas: 2 × Tornillo M3x25 del motor
Herramienta: Llave Allen de 2,5 mm

### [ ] 37. Pon las tuercas del motor izquierdo
Aprieta sin aplastar la caja.
Piezas: 2 × Tuerca M3 del motor
Herramienta: Llave fija de 5,5 mm

### [ ] 38. Coloca el motor derecho
Igual que el otro. Este va cableado al revés.
Piezas: 1 × Eje del motor TT (md); 1 × Motor TT (md)

### [ ] 39. Atornilla el motor derecho
Piezas: 2 × Tornillo M3x25 del motor
Herramienta: Llave Allen de 2,5 mm

### [ ] 40. Pon las tuercas del motor derecho
Piezas: 2 × Tuerca M3 del motor
Herramienta: Llave fija de 5,5 mm

### [ ] 41. Mete la rueda izquierda
Antes, estira el neumático sobre la llanta y mete la tuerca en la ranura del buje.
Piezas: 1 × Neumático (ri); 1 × Rueda (ri); 1 × Tuerca M3 de rueda (up_i)

### [ ] 42. Aprieta el prisionero de la rueda izquierda
Tiene que apoyar en el plano del eje.
Piezas: 1 × Prisionero M3x8 de rueda (tp_i)
Herramienta: Llave Allen de 2,5 mm

### [ ] 43. Mete la rueda derecha
Igual que la otra.
Piezas: 1 × Neumático (rd); 1 × Rueda (rd); 1 × Tuerca M3 de rueda (up_d)

### [ ] 44. Aprieta el prisionero de la rueda derecha
Tiene que apoyar en el plano del eje.
Piezas: 1 × Prisionero M3x8 de rueda (tp_d)
Herramienta: Llave Allen de 2,5 mm

### [ ] 45. Coloca la carcasa
Antes, haz las conexiones, pon las pilas y prueba el carrito sin tapa. No pilles ningún cable.
Piezas: 1 × Carcasa

### [ ] 46. Mete las tuercas de la carcasa
Por debajo.
Piezas: 4 × Tuerca M3 de la carcasa

### [ ] 47. Atornilla la carcasa
Por los cuatro pozos, con una llave larga.
Piezas: 4 × Tornillo M3x8 de la carcasa
Herramienta: Llave Allen de 2 mm

### [ ] 48. Encaja la franja del techo
Entra a presión en sus dos agujeros.
Piezas: 1 × Franja del techo
