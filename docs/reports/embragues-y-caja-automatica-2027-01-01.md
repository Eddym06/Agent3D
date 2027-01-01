# Embragues, frenos y cambio automático: comprobación del tren Simpson (1-1-2027)

Paso previo a diseñar una caja automática de 3 marchas: ver si el simulador la soporta. Aquí no hay carcasa ni discos.

## Ya lo hacía
- Corona, sol y satélites con dientes, acoplados, sobre un portasatélites que también gira.
- El segundo tren, con dos grados de libertad, se escribe con acoples `ratio` vistos desde la salida: `portasatélites = sol · S/(R+S)`.

## Añadido
- **`joints.clutch`**: embrague o freno entre dos piezas del mismo eje que no comparten junta. Aguanta su par, y si le piden más resbala dando justo ese par. También sirve para un freno, un limitador de par o un embrague de coche.
- **`motion.simulate`**: `clutches` aprieta y suelta en el tiempo; `shift` es un cambio automático por velocidad, con subida, bajada y el tiempo de apretar y soltar. Devuelve la relación medida de cada marcha, el par, lo que resbala y la energía que pierde cada embrague, y avisa si la caja sube y baja sin parar.
- **Motores con embrague:** el regulador se ajustaba a su propio eje y se pasaba de vueltas al arrastrar mucho más (563 de 360 °/s en la prueba; ahora 433 y se asienta). Con una carga miles de veces mayor que su eje, tarda segundos en llegar.

## Medido
Corona 72, sol 30, satélite 21, tres satélites. 72 = 30 + 2·21; (72+30)/3 = 34; los ejes de dos satélites vecinos quedan a 44,2 módulos y cada uno mide 23, así que no se tocan.

| Marcha | Aprieta | Cuenta | Discos lisos, con 0,3 N·m de carga | Con dientes de verdad |
|---|---|---|---|---|
| 1.ª | avance + bajo | 2,41667 | 2,41669 | 2,41647 |
| 2.ª | avance + intermedio | 1,41667 | 1,41666 | 1,41655 |
| 3.ª | avance + directo | 1 | 0,99987 | 0,99992 |
| Atrás | directo + bajo | −2,4 | −2,40014 | −2,39981 |
| Punto muerto | ninguno | sin relación | la salida no se mueve | no probado |

- Con los dientes de verdad: ninguna pieza se solapa al montar y ninguna se atraviesa al girar.
- Cambia sola N→1→2→3 acelerando y 3→2→1 frenando, con carga. Cada cambio agarra en 0,15 s. En 1.ª el freno bajo aguanta 1,41 veces el par de entrada; la cuenta da 1,417.
- Embrague entre dos volantes: par, tiempo, velocidad final y energía coinciden con la cuenta a mano con menos de un 5 %.

## Aproximado
- El par del embrague es un dato y el mismo parado que resbalando. No salen de ningún sitio la presión, el aceite ni el calor de los discos.
- Agarrado, repta unas centésimas de grado por segundo.
- Los dientes no se empujan por contacto: los liga el acople. No hay ruido ni desgaste. Entre la corona y los satélites traseros, unidos por `ratio`, tampoco sale su esfuerzo en `teeth`.

## No se puede
- Rueda libre (gira en un sentido y agarra en el otro), que llevan muchas cajas reales.
- Convertidor de par, aceite y válvulas.
- En vivo, apretar o soltar: se queda como esté en `on`. Al mover juntas a mano, los embragues no cuentan.
