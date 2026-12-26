# Notas: mg996r

`etiqueta.rgba` no se guarda: antes de `modelo.mjs` hay que ejecutar `textura.py` (Python con Pillow).

## Verificación
- `ver-componente.mjs`: CUMPLE (10 126 triángulos, 19 mallas, 488 kB sin comprimir; 255 kB en la aplicación).
- `scripts/componente.py servo_mg996r`: CUMPLE.
- `prueba-brazo-2/servo-mg996r.forge`: sin interferencias y volumen común 0 de -60° a 60°.
- No se ha visto dentro de la aplicación en el navegador ni movido con un programa de Arduino.

## De dónde salen las medidas
- Del dibujo acotado de la hoja (Cornell): 40,3 × 20, 53,6 entre orejas, 36,6 de carcasa, 26,6 hasta las orejas. El cuerpo va a 40,7 × 19,7 (ficha del fabricante).
- Medido a ojo sobre ese dibujo: eje a 10,2 mm de un extremo, juntas, rampa de la tapa, salida del cable.
- Supuesto: diámetro del estriado (5,9), torreta, altura del disco (cara a 9,1), rótulo, recorrido del cable.

## Qué quedó flojo
- El cable es un latiguillo de 11 mm, no los 30 cm de verdad: los pines tienen que quedar a menos de 5 mm de la pieza de `forma.forge`.
- El disco tapa en perspectiva parte del rótulo y casi todo el piñón de latón (se ve de lado).
- La torreta se ve como un aro brillante, más de goma que de plástico moldeado.
- `forma.forge` es una caja recta: no lleva la rampa de la tapa ni el pedestal.
