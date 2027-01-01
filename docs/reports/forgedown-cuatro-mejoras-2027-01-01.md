# ForgeDown: paredes finas, caras de dentro, muelles y un error más claro (1-1-2027)

## Hecho
- **Paredes finas.** `forge.create` y `forge.edit` avisan solos si una pieza que se imprime tiene una pared de menos de dos líneas de tu boquilla (0,8 mm con una de 0,4), y dicen dónde. `must wall >= 1.2 mm` lo pone como regla, y entonces manda la regla. Se mide la forma, no el texto: vale también para paredes curvas, que se afinan con la forma exacta. Es una medida por muestras: una zona de menos de 15 mm² no cuenta (`verify.run` sí la busca). En los ejemplos del repositorio no sale ningún aviso falso; antes de pedir ese mínimo de área salían por picos de letras.
- **Caras de dentro.** Tras `hueco = hollow 2 mm open c.top`, `hueco.bottom` es el fondo, `hueco.left` la pared izquierda por dentro… Si dos pasos dan el mismo nombre, se dice de cuál: `hueco.c.bottom`. `hueco.new` sigue siendo todas. En piezas esculpidas sigue habiendo solo `new`.
- **Muelles en las juntas.** `spring 0.5 N/mm rest -8 mm` o `spring 0.01 Nm/deg rest -20 deg` en el texto; `spring` en `joints.create` y `joints.update`; y sus campos en el panel de la junta. Cuentan en la simulación, en vivo y en `joints.hold`.
- **Una medida llamada `d`.** `hole d on c.top` explica que `d` es el nombre de un campo y cómo escribirlo.

## Comprobado
- Muelle frente a la cuenta a mano: periodo de 50 N/m con 0,1 kg (menos de un 0,5 % de diferencia), peso colgado, brazo que cae hasta el equilibrio y precarga de 4 N, que aguanta 3 N y cede con 6 N.
- Dos fallos que salieron al probarlo y tienen prueba: un muelle muy duro en una pieza de medio gramo hacía saltar la simulación, y la precarga metía una pieza de 2 g 0,6 mm dentro de su tope.
- En el navegador, claro y oscuro: el panel de la junta y el interruptor del muelle, sin errores en la consola.

## Límites
- El muelle es lineal, sin masa ni forma. Si es muy duro para lo que mueve, se amortigua y se avisa: vale dónde acaba, no cómo rebota.
- Un muelle o un motor borrado del texto se quita de la junta; el puesto a mano se queda. En proyectos hechos antes de este cambio no se sabe cuál venía del texto hasta que el diseño se vuelve a editar, así que la primera vez se conserva.
- Medir paredes suma unas décimas de segundo por forma distinta, con un tope de 4 s por llamada; lo que no se mide se dice.
