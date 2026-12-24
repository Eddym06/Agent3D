# Piezas compradas dentro de un conjunto

Un robot se diseña alrededor de lo que se compra: servos, rodamientos, motores, tornillos. Vienen en STEP y no se cambian.

- Dentro de un `assembly`, una pieza que usa la forma de otra ya importada en el proyecto. El texto la nombra con un identificador; quien ejecuta el diseño entrega la forma mediante una función que recibe `make_assembly`. El lenguaje no abre archivos ni conoce rutas.
- Es intocable: ninguna operación cambia su forma. Lleva `supply buy` por defecto.
- **Puntos de montaje con nombre**, declarados en el texto sobre sus caras: el eje de salida, el patrón de tornillos, la cara de apoyo. El resto del conjunto se coloca, se une y se taladra respecto a ellos.
- Llevar un patrón de tornillos de una pieza a otra: los agujeros del soporte salen de los del servo, con el diámetro de paso que toque.
- Un hueco para alojarla con holgura declarada.

Las caras de un STEP se buscan por lo que son (tipo, radio, posición relativa, normal), no por su orden. Si al cambiar el archivo una deja de encontrarse o hay dos candidatas, se niega y lo explica.

Para las pruebas genera con build123d un servo y un rodamiento inventados, con medidas propias, y guárdalos en memoria. No copies modelos ni marcas de nadie.

Hecho cuando un soporte de servo sale con su hueco y sus agujeros a partir de la pieza comprada, y al cambiarla por otra más grande se rehace solo o explica qué punto falta. Cuenta en el informe qué función debe pasar quien integre y con qué.
