# Dibujo plano

Contornos que se dibujan, se combinan en 2D y luego se levantan o se revolucionan. Propón la sintaxis más corta que encaje con `nombre = operación términos`; si puedes evitar tocar la gramática, hazlo.

- Formas planas: rectángulo, círculo, polígono, ranura y trazado con rectas y arcos.
- Combinarlas: unir, restar, dejar lo común, redondear esquinas y desplazar el borde.
- Usarlas en `add`, `cut`, `keep`, revolución y, si existe, en los barridos.
- Texto SVG y DXF como contorno. El lenguaje no lee archivos: el contenido llega dentro del diseño o por un dato que le pase quien llama. Si hace falta un comando nuevo, descríbelo en el informe.

Cada tramo del borde da una cara con nombre estable. Se niega: contorno abierto, que se cruza, o vacío tras restar.

Hecho cuando una placa de silueta libre con dos huecos se escribe sin calcular puntos a mano, y su volumen cuadra con área × grosor.
