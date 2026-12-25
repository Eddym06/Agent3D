# Romper ForgeDown y arreglarlo

Escribe `tests/forge/fuzz.py`, un generador repetible (con semilla) de diseños válidos y variados: formas, cortes, agujeros, redondeos, patrones, dibujos, barridos, chapa, conjuntos con uniones, y esculpido pequeño. Mide cada resultado por un camino independiente y busca:
- volumen o tamaño que no cuadra con otra cuenta (integrar secciones, Montecarlo sobre la malla, suma y resta);
- sólidos que se atraviesan o no cierran; caras sin nombre o con el nombre equivocado;
- distinto resultado con el mismo texto; una pieza y su girada con distinto volumen;
- errores sin explicación (cualquier excepción que no sea un fallo con mensaje y salida); más de 20 s.

Reduce cada fallo al diseño más corto que lo reproduce. Arregla los que estén en ForgeDown, cada uno con su prueba; de los que sean del núcleo geométrico, haz que se nieguen con un mensaje. Empieza por 200 diseños y llega a 1000 si da tiempo. En las pruebas normales deja solo los casos encontrados y una pasada corta de menos de 20 s.

Di cuántos diseños pasaste, cuántos fallos distintos salieron, cuáles arreglaste y cuáles no.
