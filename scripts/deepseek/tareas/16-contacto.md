# Contacto por la forma real en la física

Hoy cada pieza entra en la física partida en trozos convexos aproximados (CoACD, `motion/shapes.py`, `motion/mjc.py`). Con formas de dientes no vale: la reductora de `examples/forgedown/reductora.forge` sin sus `couple` se vuelve inestable y sale despedida (`live_broken`). Acoplada va bien: entrada 60°, intermedia −30°, salida 15°.

Haz que dos piezas cualesquiera se empujen por su forma: dientes, cremalleras, levas, trinquetes, cruces de Malta, ganchos. Es general: nada de reconocer «esto es un engranaje».

Lo que ya se probó y falló, no lo repitas: `mjGEOM_SDF` de MuJoCo 4.2 con mallas (`needsdf`, profundidad 6 a 8, pasos de 0,2 a 1 ms, rigideces de blandas a duras) se rompe en menos de medio segundo con esos engranajes.

Camino recomendado: una partición convexa exacta cuando se pueda. Muchas piezas mecánicas son una sección plana extruida, o varias apiladas: detecta los tramos prismáticos, parte la sección en polígonos convexos con un error máximo dicho en mm (por debajo del juego entre piezas), y extrúyelos. Un diente de evolvente es casi convexo, así que salen pocos trozos. Lo que no sea prismático sigue con CoACD, con más finura solo donde dos piezas se acercan. Si encuentras algo mejor y lo demuestras, úsalo.

Cuidado con:
- `mjc.py` anula los contactos entre piezas del mismo mecanismo que empiezan a menos de `TOUCH`/`NEAR`: es lo correcto para un eje en su agujero, y es lo que hoy impide que dos dientes se empujen. Distínguelos por geometría (un eje rodeado frente a dos piezas que se tocan de lado).
- Dos ruedas ya acopladas siguen como hoy: guiadas por el acople, sin contacto doble.
- Número de parejas (`MAX_PAIRS`) y tiempo: preparar la reductora entera en menos de 15 s y simular en vivo a no menos de la mitad del tiempo real. Descarta por cajas.
- Guarda la partición en la misma caché que la de ahora.

Hecho cuando, en pruebas:
1. La reductora sin `couple` transmite: al accionar la entrada 60° la intermedia y la salida giran con error menor que el juego de los dientes (calcúlalo a mano y ponlo), en los dos sentidos y al invertir.
2. Piñón y cremallera sin acoplar avanzan `m·z/2·θ` con el mismo criterio.
3. Una leva excéntrica empuja un seguidor deslizante con la carrera calculada a mano, y el seguidor vuelve por gravedad o muelle.
4. Un trinquete deja girar en un sentido y bloquea en el otro.
5. Ninguna escena de hoy cambia: pasa entero `tests/motion`.
6. Lo que no puede calcularse bien se avisa en el resultado; nunca salen piezas despedidas en silencio.
