# Rendimiento

Medidas antes y después de cada mejora, con el mismo diseño, en el mismo equipo y comprobando que el resultado es el mismo. Equipo: un portátil con
Windows 11 y 16 núcleos, con otros programas abiertos y unos 6 GB de memoria libres: dos pasadas pueden variar un 20 %.

## Diseñar piezas

| Qué | Antes | Ahora | Cómo |
|---|---|---|---|
| Rosca tallada M8 × 20 | 1,5 s | 0,3 s | La hélice se arma directa, sin booleanas |
| Planetaria completa | 5,0 s | 1,4 a 2,1 s | Dientes armados cara a cara y piezas repartidas en procesos |
| Engranaje en espiga | 5,7 s | 0,48 s | Igual |
| Corona interior recta · helicoidal · en espiga | 2,1 · 2,3 · 12,7 s | 0,25 · 0,70 · 0,89 s | Igual |
| Engranaje cónico | 2,3 s | 0,82 s | Igual |
| Engranaje recto de 120 dientes | 1,1 s | 0,59 s | Igual |
| Esculpidos: mango · gato · pinza orgánica · bandeja | 12,3 · 10,0 · 2,5 · 3,4 s | 7,3 · 6,5 · 2,0 · 2,6 s | El campo se reparte entre núcleos y lo ya medido no se repite |

Los volúmenes, las caras y sus nombres salen iguales a los de antes, salvo donde antes estaban mal (véase «Exactitud»).

## Conjuntos grandes

| Qué | 200 piezas, antes | Ahora | 600 piezas, ahora |
|---|---|---|---|
| Crear, todas distintas | 9,3 s | 4,9 a 5,3 s | 8 a 15 s |
| Crear, todas iguales con otro nombre | 13,5 s | 0,2 s | |
| Cambiar una medida | 1,1 s | 0,2 a 0,4 s | 0,5 a 0,6 s |
| Abrir | 4,3 s | 0,25 s | 0,4 a 0,75 s |
| Primer cambio tras abrir | 6,5 s | 1,0 s | 1,9 s |
| Guardar | 1,1 s | 1,1 s | 3,4 a 3,8 s |
| Revisar para imprimir (`print.check`) | 8 a 10 s | 3,5 s | |
| Repetir esa revisión sin cambios | 8 a 10 s | 0,02 s | |

Las piezas repartidas en varios procesos, lo ya hecho guardado en disco y las respuestas que solo cuentan lo que cambia son lo que más ayuda. Antes, 600 piezas
no cabían en un diseño (60 000 letras; hoy 400 000).

## Física

Un segundo simulado, con las mismas posiciones finales que antes: en las piezas unidas, la diferencia es menor de 0,00000001 mm.

| Qué | Antes | Ahora |
|---|---|---|
| 600 piezas unidas | 11 s | 2,2 a 2,4 s |
| 600 piezas distintas, todas con agujero, unidas en 120 columnas con 60 bisagras, la primera vez | 41 s | 11 s |
| 200 piezas sueltas apiladas, con taladros | se negaba | 2,7 a 3,0 s |
| 600 piezas sueltas apiladas | se negaba | 7,3 s |
| Encender la física en vivo con 600 unidas | 3,2 s | 0,8 s |
| Ritmo en vivo con 600 unidas | 1,15 veces el tiempo real | 2,4 veces |
| Preparar los choques de 200 piezas todas distintas | 37 s | 9,4 s, y se hace mientras se diseña |

Entre piezas sueltas con taladros, el hueco de un taladro se trata como tapado para lo que no cabe por él: así una pila de placas no tiene decenas de miles de
parejas. Si aun así no caben, el cálculo se pasa solo a un borrador y lo dice.

## Memoria

| Qué | Antes | Ahora |
|---|---|---|
| Lo que aparta el servidor recién abierto | 1,7 GB | 0,5 GB |
| Con 600 piezas, tras guardar y simular | | 0,76 GB |

Agent3D apunta cuánta memoria pidió de verdad cada trabajo grande y con eso calcula el siguiente. Si no cabe, suelta lo que puede volver a calcular, espera a
que otro acabe o lo dice antes de empezar.

## Otros trabajos

| Qué | Antes | Ahora | Cómo |
|---|---|---|---|
| `forge.fix`, segunda vez en un rato | 5,5 s | 0,6 s | La copia de pruebas espera 90 s abierta, si sobra memoria |
| 60 piezas iguales con otro nombre y 36 taladros cada una | 43 s | 0,25 s | Las copias que no se tocan se juntan sin booleanas y lo igual se hace una vez |
| Placa con una rejilla de 36 taladros | 0,6 s | 0,1 s | Igual |
| Grosor de pared de un engranaje de 9200 triángulos | 1,8 s | 0,34 s | Todo en productos de matrices |

## Exactitud

- El volumen de una pieza con paredes extruidas de una curva (engranajes, contornos suaves, SVG) lo calculaba mal el núcleo: hasta un 1,6 % en un contorno
  suave y 0,02 % en un engranaje. Ahora sale de una vuelta al borde de cada cara y coincide con la integral hecha aparte en nueve cifras.
- Los bordes de lo esculpido salían en dientes de sierra en toda la pieza si la malla se cruzaba en un solo punto. Un cilindro con una ranura oblicua pasó de
  1019 tramos de arista viva a 285, y una pared de celda y media, de 1940 a 359.

## Lo que no mejoró

- **Guardar:** casi todo es escribir el STEP, que hace OpenCascade en un solo hilo.
- **Arrancar el servidor:** de 3,7 a 4 s, repartidos entre muchas importaciones pequeñas.
- **`fits.stack`** (3 s con 30 ejes): repartir sus sorteos en hilos iba el doble de rápido, pero el resolvedor no aguanta varios a la vez y se quedaba dando
  vueltas. Deshecho.
- **`empunadura.forge` y la reductora:** igual que antes; su tiempo está en redondeos y booleanas que no se pueden partir.
