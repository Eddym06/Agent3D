# Barridos: tubos, asas y muelles

Añade formas que siguen un recorrido:
1. `tube`: diámetro exterior, hueco opcional y recorrido por puntos con radio de doblado.
2. `sweep`: un contorno (los puntos que admite `profile`) a lo largo de un recorrido.
3. `coil`: hélice de sección redonda con diámetro, paso, vueltas e hilo.

Deben valer con `add`, `cut` y `keep`, colocarse con `at`/`on` y nombrar sus caras: `start`, `end` y las de alrededor. El hueco tiene nombre propio.

Se niega con un mensaje útil: radio de doblado que no cabe en un tramo, recorrido que se cruza consigo mismo, y espiras que se tocan.

Hecho cuando hay tres muestras: un asa, un codo de tubo hueco y un muelle. El volumen de un tubo recto y el de uno doblado coinciden con sección × longitud del eje al 0,1 %.
