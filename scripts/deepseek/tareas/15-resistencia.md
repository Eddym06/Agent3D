# Resistencia de piezas de malla

Hoy `fea` se niega con una pieza de malla (`study.py`, `geo.source == "mesh"`): las esculpidas con ForgeDown y las importadas en STL o 3MF. Queremos calcularlas **sin pasar por STEP**: Gmsh rellena de tetraedros una superficie cerrada de triángulos y CalculiX calcula como siempre.

Medido ya con una figura de 64.000 triángulos: `Merge "x.stl"; Surface Loop(1)={1}; Volume(1)={1};` rellena en 11 s, y en 0,7 s si antes se simplifica a 12.500 con `Manifold.simplify`. Salieron unos pocos tetraedros deformes.

- **Dónde se apoya y dónde se empuja:** las piezas de malla tienen zonas con id estable (`mesh.faces`, `Geometry.faces`). Apoyos y cargas se dan sobre esas zonas, con los mismos parámetros de hoy. Hay que llevar cada zona a los nudos o caras del borde de los tetraedros sin perder ninguna y sin que se cuele la vecina.
- **Calidad:** cuenta los tetraedros malos. Si alguno tiene jacobiano negativo o la malla sale inservible, reintenta más fino o con otro algoritmo; si no, niégate con una salida clara. Nunca des un número de una malla rota.
- **Se niega, explicando qué hacer:** malla abierta, que se cruza consigo misma o de paredes más finas que el elemento.
- **Honradez:** el resultado va marcado como borrador y dice por qué (forma aproximada, tensiones altas en cantos de la malla). No presentes una simulación como certificación.
- Lo que hoy funciona con piezas exactas no cambia.

Gmsh y CalculiX se ejecutan, nunca se importan. La guardia de este entorno no te deja lanzar programas: escribe la parte que prepara los archivos y lee los resultados de forma que se pruebe sola, deja las pruebas que lanzan los programas marcadas igual que las que ya hay en `tests/fea` y di claramente cuáles no pudiste ejecutar. Las ejecutará quien revise.

Hecho cuando hay pruebas de: el archivo que recibe Gmsh; el reparto de zonas en una caja de malla (seis caras, área de cada una con menos de un 1 % de error); los rechazos; y, listas para quien revise, una viga en voladizo de malla de 100 × 10 × 10 mm cuya flecha se aparta menos de un 5 % de `F·L³/(3·E·I)` y de la misma viga exacta.
