# Caja automática de 3 marchas (1-1-2027)

Ejemplo `examples/caja-automatica`: 103 piezas, tren Simpson con dientes reales, dos embragues, dos frenos y 36 pasos de montaje. Las cuentas, los resultados y lo que no lleva están en su README.

## Lo que hubo que arreglar en Agent3D
- **Simular, piezas coaxiales.** Un disco dentro de un tambor chocaba con su forma simplificada aunque pasase a 3 mm, y atascaba la 3.ª y la marcha atrás. Solo se miraban las piezas con junta directa entre sí. Ahora se descartan también las que giran sobre la misma línea a través de otras, si los perfiles de su malla real no se cruzan. Cada simulación baja de unos 190 s a unos 45.
- **`steps.verify`, anillos elásticos.** Un aro abierto de acero no entra rígido. Con la acción `snap` se prueba cerrado o abierto lo que admiten su corte y su límite elástico, y `elastic_rings` dice cuánto y con qué tensión. Otros clips se siguen mirando rígidos.
- **Holguras, tambores anidados.** La cara de fuera de un tambor se tomaba por un eje metido a presión en la ranura del que lleva dentro: salían 0 mm donde había 1,5.

## Lo que se corrigió en el diseño al comprobarlo
- La corona trasera y los casquillos no pasaban por los escalones del eje de salida.
- Los ejes no tenían tope axial y los bulones podían salirse.
- El portasatélites trasero había salido macizo.
- Pesaba 40 g de más: se aligeró el volante, sin tocar el requisito.
- Por la ventana solo se veía un tambor liso. Ahora los tambores llevan ventanas; el del sol aguanta con factor 5,8.

## Aspecto
Los bordes redondos se ven a tramos de cerca por la malla de pantalla. La forma guardada es exacta (cilindros), y de ella salen el STEP y las medidas.
