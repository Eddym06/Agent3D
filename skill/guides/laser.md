# Cortar con láser

**Cuándo:** una pieza de plancha que se va a cortar con láser, o un archivo G-code de láser (GRBL, LightBurn) que se quiere comprobar. Agent3D **no manda nada a la máquina**. Para el contorno en DXF o SVG, `export(do="outline")`.

## Pasos
1. Pide a la persona tres datos de una prueba en su máquina, con ese material y grosor: ancho de corte (`kerf`), potencia y velocidad con las que lo atraviesa. **No los inventes ni los copies de una tabla.** Si no los tiene: que corte un cuadrado de 20 mm y lo mida; `kerf` = 20 menos lo que mide.
2. `cnc(do="laser_program")` hace el archivo: huecos primero, contorno al final, entradas por el lado que se tira y ancho de corte descontado. Si ya trae el suyo, sáltate este paso.
3. `cnc(do="laser")` sigue el archivo, con los mismos datos. Hazlo siempre antes de entregarlo.
4. Lee `assumed`. Sin `cut_power` y `cut_speed` se supone que atraviesan los trazos más fuertes: en un archivo con grabado puede fallar.
5. Lee `released`: piezas que se sueltan y lo que se apartan (`smaller_max_mm` les falta, `bigger_max_mm` les sobra).
6. `cnc(do="machine")` con `line` o `at_s` se lo enseña a la persona en Producir.

| `code` | Qué significa |
|---|---|
| `loose_cut` | Corta dentro de una pieza ya suelta: contorno antes que los huecos |
| `not_released` | El contorno no cierra o no llega a atravesar |
| `no_kerf` | No se descontó el ancho de corte |
| `off_size`, `wrong_shape` | No sale a su medida; no es esa pieza, o está en pulgadas |
| `small_hole`, `thin_wall` | Más estrecho que el grosor: se quema o sale cónico |
| `left_on` | Termina con el haz encendido |
| `over_power`, `travel`, `off_sheet` | S mayor que `$30`; no cabe en la máquina; fuera de la plancha |
| `fumes` | Humo tóxico o fuego con ese plástico |

## Grabar un nombre
`cnc(do="engrave")` con `part`, `text`, `height` y `side` marca letras en una cara plana y escribe su G-code. La marca se ve en la pieza y se guarda con el proyecto; no cambia su forma. `at` la mueve desde el centro de la cara y `cnc(do="engrave_remove")` la quita. Metal: pide láser de fibra; potencia y velocidad son un punto de partida, prueba en un recorte.

## Errores comunes
- **Decir que el láser puede con el material.** No lo sabe: solo la prueba de corte lo dice.
- **Olvidar el modo láser.** Supone `$32=1`. Sin él, algunas máquinas queman también en los desplazamientos.
- **PVC:** suelta cloro. No se corta nunca, aunque no salga aviso.
- **Una chapa doblada** se corta desplegada, y su desplegado es un borrador.

## Comprobar
Ningún `high`, una pieza en `released` por cada una pedida y los datos de la prueba confirmados. Recuerda gafas, extracción de humos y no dejarlo solo.
