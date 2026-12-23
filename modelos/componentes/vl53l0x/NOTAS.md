# VL53L0X: notas del modelo

`node ver-componente.mjs componentes/vl53l0x/modelo.glb` → **CUMPLE**: 10 870 triángulos, 11 mallas, 565 kB. Cuatro vueltas mirando las imágenes.

**Medidas con fuente.** Sensor de 4,40 × 2,40 × 1,00 mm (hoja de datos de ST). Placa de 25 × 10,7 mm y unos 3,2 mm de alto total (ficha de venta del módulo). Agujeros de 3 mm (AZ-Delivery). Paso de 2,54 mm.

**Estimado.** Sitio de los agujeros y del sensor, ventanas del sensor (0,68 y 1,0 mm de diámetro), grosor de la placa, reparto de las piezas pequeñas, color y pistas. La tira de pines va acodada, con el plástico fuera de la placa; el módulo se vende con ella suelta.

**Serigrafía.** VIN, GND, SCL, SDA, GPIO1 y XSHUT en las dos caras, y el marco del sensor. Sin marcas.

**Corregido por el camino.** El codo de la tira acodada del kit iba al revés; en el HC-SR04 no se nota porque queda dentro del plástico. Ahora es una sección cuadrada continua. El kit gana `addSOT`.

**Flojo.** No tengo el módulo en la mano ni un plano acotado: hay variantes con otro orden de pines (por ejemplo la de 13 × 18 mm).
