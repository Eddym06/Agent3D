# MOSFET canal N TO-220AB (IRLZ44N)

- **Resultado de verificación**: `CUMPLE`
- **Presupuesto**: `708` triángulos (tope 4 000), `3` mallas (tope 6), `47 kB` (tope 80 kB).
- **Caja**: `[-5,20, -2,32, -6,00]` a `[5,20, 2,25, 15,00]` mm.

## Orden de patas comprobado (IRLZ44N)
Según la hoja de datos de **Infineon (International Rectifier) IRLZ44N** (TO-220AB), mirando el frente marcado (`-Y`) con la lengüeta metálica arriba (`+Z`) y las patas hacia abajo (`-Z`), de izquierda (`-X`) a derecha (`+X`):
- **Pin 1 (`-2,54, 0, -6,00`)**: `G` (Gate)
- **Pin 2 (`0, 0, -6,00`)**: `D` (Drain, unido internamente a la lengüeta metálica)
- **Pin 3 (`+2,54, 0, -6,00`)**: `S` (Source)

## Medidas oficiales vs. estimadas
- **Con fuente** (Infineon IRLZ44N TO-220AB): ancho `10,29–10,54 mm` (modelado `10,40 mm`), espesor del cuerpo `4,20–4,69 mm` (modelado `4,50 mm`), altura total cuerpo+lengüeta `14,84–15,24 mm` (modelado `15,00 mm`), lengüeta metálica `1,14–1,40 mm` (modelada `1,30 mm`), taladro `Ø3,54–3,78 mm` (modelado `Ø3,65 mm`), paso `2,54 mm`.
- **Estimado**: altura exacta del bloque epoxi (`9,0 mm`), geometría de las muescas laterales, posición vertical del taladro (`z = 12,2 mm`), longitud recortada de patas (`6,0 mm`) y tamaño del rótulo `IRLZ44N`.

## Evolución en 3 vueltas
1. **Vuelta 1**: cuerpo epoxi con muescas laterales, lengüeta trasera con taladro Ø3,65 mm, patas escalonadas y rótulo `IRLZ44N / G D S` (`504` tris, `33 kB`). En la vista superior se vio un ligero escalón del bloque `backStep` y los rótulos `G D S` no estaban alineados sobre cada pata.
2. **Vuelta 2**: se eliminó `backStep` para una unión limpia cuerpo-lengüeta y se dibujaron `G`, `D` y `S` centrados exactamente en `x = -2,54, 0, +2,54 mm` (`492` tris, `33 kB`).
3. **Vuelta 3**: se restó el bisel al ancho del cuerpo y de la lengüeta para dejar la silueta exacta en `±5,20 mm`, y se añadió bisel de `0,06 mm` a la lengüeta metálica y a su taladro (`708` tris, `47 kB`).

## Qué quedó más flojo
- La transición en las esquinas inferiores del taladro y la unión de los hombros de las patas no llevan chaflán redondeado sino poligonal recto.
