# Encargo: que 13 componentes se parezcan a la pieza real

Lee antes la skill `modelos/.agents/skills/componentes-electronicos`. Comparados con fotos y planos, estos 13 no colocan bien sus piezas. Los otros 15 están bien: no los toques.

**Reglas**
- No cambies tamaño de la placa, origen, ejes, nombres ni sitio de los pines. Trabaja solo en `modelos/componentes/ID/`.
- Si mueves o añades un agujero de montaje, ponlo en `marcas` de su `ficha.json` y apúntalo en el informe: yo ajusto `forma.forge`.
- Busca tú varias fotos de la pieza exacta y compara tu `vistas.jpg` con ellas en cada vuelta, tres vueltas como mínimo. Si una foto contradice este encargo, manda la foto; dilo en el informe.
- Sin marcas ni logotipos. Nada descargado dentro del repositorio. Sin rutas de este equipo en ningún archivo.
- Hasta 80 000 triángulos, y 900 kB ya empaquetado con `modelos/empaquetar.mjs`.
- No hagas commit. No toques nada fuera de `modelos/componentes/`.

Medidas en mm sobre foto, aproximadas. En las Arduino, `x` desde el borde del USB e `y` desde el borde de los pines analógicos, con el USB a la izquierda.

1. **arduino-leonardo**: chip cuadrado **recto**, no girado, en x 47, y 17. Un solo condensador redondo, x 24, y 9. Sin cristal metálico grande: uno pequeño en x 48, y 28. Regulador x 16, y 17. Chip pequeño x 21, y 34. Cuatro LED en columna, x 9, y de 17 a 29. Micro-USB y 38. ICSP 2×3 vertical x 65, y 28.
2. **arduino-uno-r4-wifi**: módulo de radio abajo a la izquierda, junto al jack, con la antena negra hacia el borde izquierdo (x 0 a 20, y 13 a 29). Chip grande recto arriba a la derecha, x 54, y 36. Matriz de 12 × 8 LED inclinados debajo, centro x 47, y 19, unos 28 × 18. Bobina gris x 29, y 17. Conector blanco x 66, y 14. ICSP derecho x 65, y 28. Otra tira 2×3 tumbada x 18, y 41. USB-C y 38. Tira de 3 pines x 19, y 3. Botón blanco x 6, y 50.
3. **arduino-nano**: los cuatro LED van en columna **entre el botón y el ICSP**. El chip, girado 45°, más cerca del USB.
4. **arduino-mega**: faltan los dos agujeros interiores (compruébalos en el plano; suelen darse en x 66, y 7,6 y 35,6) y el escalón del borde derecho.
5. **esp32-c3-supermini**: chip girado 45°, a 16 del borde del USB. Botones BOOT y RST a 9 del USB, uno a cada lado. Cristal dorado junto al chip, por el lado del pin 21. Antena roja centrada en el extremo. Medias lunas doradas en el canto.
6. **esp32-cam**: el módulo del dorso va al extremo contrario de la tarjeta SD, y la antena dorada es suya, en ese borde del dorso. Quita la antena de la cara delantera. El LED blanco, en una esquina.
7. **esp32-devkit-v1**: faltan los cuatro agujeros de las esquinas. La antena del módulo es oscura y en zigzag, no un trazo dorado.
8. **esp32-s3-devkitc**: la antena, igual: oscura y en zigzag.
9. **ir-obstacle-fc51**, 10. **line-tcrt5000**, 11. **light-ldr**: el agujero va junto a los pines, a unos 7 del borde. Después, a unos 16, el potenciómetro y el LM393 **uno al lado del otro**, cada uno en una mitad del ancho. Un LED a cada lado del agujero.
12. **l298n**: dos condensadores grandes, de 8 a 10 de diámetro, entre el chip y las bornas, y cuatro diodos a cada lado del chip. Mira varias fotos del módulo rojo.
13. **mg90s**: carcasa negra translúcida, no azul (el azul es el SG90).

Si te sobra tiempo: **pir-hc-sr501** lleva cuatro condensadores en las esquinas del dorso.

**Entrega**: cada ID con `modelo.mjs`, `ficha.json`, `NOTAS.md`, `modelo.glb` y `vistas.jpg` al día y `CUMPLE`. Escribe `modelos/componentes/INFORME-parecido.md`: por cada ID, qué cambiaste, con qué página comparaste (dirección), agujeros movidos y qué sigue flojo.
