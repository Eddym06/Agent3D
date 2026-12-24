# Repetir piezas y subconjuntos

Hoy cada `piece` se coloca una vez y todo va en un solo nivel. Un robot repite patas, ruedas y soportes, y se piensa por módulos.

- **Repetir:** una pieza declarada una vez y colocada varias, cada copia con su nombre, su sitio y sus uniones. También en fila o en círculo. La geometría se calcula una sola vez.
- **Subconjuntos:** un `assembly` con medidas de entrada, declarado fuera, que se usa dentro de otro como un bloque: se coloca entero, conserva sus uniones y sus caras se nombran `pinza.dedo.cuerpo.top`. Hasta tres niveles.
- Una copia puede tener otras medidas si el subconjunto las admite. Las que no se dan toman su valor por defecto.

`make_assembly` sigue devolviendo piezas, uniones y encajes simples, ya aplanados, con nombres únicos y estables: añadir una copia al final no cambia el nombre de las demás. Di además qué piezas comparten forma. Llevarlo al proyecto (`assemblies.py`) es de otra persona: cuenta en el informe qué cambia para ella.

Se niega: subconjuntos que se contienen a sí mismos, dos copias con el mismo nombre, copias que se cortan.

Hecho cuando un soporte con seis patas iguales y un brazo con dos pinzas del mismo diseño se rehacen al cambiar una medida, sin cortarse, y repetir veinte veces una pieza cuesta menos del doble que hacerla una.
