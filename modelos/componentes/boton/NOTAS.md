# Pulsador táctil de 6 × 6 mm (tipo Omron B3F-1000)

- **Resultado de verificación**: `CUMPLE`
- **Presupuesto**: `1 196` triángulos (tope 4 000), `4` mallas (tope 6), `66 kB` (tope 80 kB).
- **Caja**: `[-3,72, -3,20, -3,20]` a `[3,72, 3,20, 4,30]` mm.

## Conexión interna comprobada (SPST-NO)
Según la hoja de datos de **Omron B3F-1000** (pulsador táctil 6 × 6 mm):
- **`pin_1` (`[3,25, -2,25, -3,20]`) y `pin_2` (`[-3,25, -2,25, -3,20]`)** están **unidos internamente** (mismo puente metálico inferior).
- **`pin_3` (`[-3,25, 2,25, -3,20]`) y `pin_4` (`[3,25, 2,25, -3,20]`)** están **unidos internamente** (mismo puente metálico superior).
- Al pulsar la tecla negra (`-0,25 mm` en Z), el domo metálico interno une el par `(1, 2)` con el par `(3, 4)` cerrando el circuito.

## Medidas oficiales vs. estimadas
- **Con fuente** (Omron B3F-1000): base `6,0 × 6,0 mm`, altura total `4,3 ± 0,2 mm`, recorrido (`pretravel`) `0,25 mm (+0,2/−0,1 mm)`, paso de pines `6,5 × 4,5 mm`.
- **Movimiento**: nodo `tecla` se traslada `[0, 0, -1]` de `0` a `0,25 mm`, verificado sin colisiones en todo el recorrido (`0..100 %`).
- **Estimado**: altura de tapa metálica (`z = 2,95..3,40 mm`), diámetro de los 4 remaches (`Ø1,0 mm`), diámetro de botón (`Ø3,44 mm`) con holgura radial (`0,26 mm`), perfil en gancho de las 4 patas y longitud bajo placa (`3,2 mm`).

## Evolución en 3 vueltas
1. **Vuelta 1**: base redondeada con `cajaRedondeada`, tapa metálica con cuello y 4 remaches, pestañas laterales, 4 patas en gancho y botón móvil (`2 092` tris, `4` mallas, `110 kB`). Falló el peso (`110 kB` > 80 kB).
2. **Vuelta 2**: se reemplazó `cajaRedondeada` por `ExtrudeGeometry` sin bisel y se redujeron segmentos en tapa/cuello/remaches (`1 420` tris, `79 kB`, `CUMPLE`).
3. **Vuelta 3**: se ajustó `curveSegments` de base/tapa/cuello para ganar margen de peso (`1 196` tris, `66 kB`) y se subieron los remaches de 8 a 10 segmentos.

## Qué quedó más flojo
- El collar metálico alrededor del botón y los 4 remaches muestran ligeras facetas en primer plano (`detalle.jpg` arriba a la izquierda) por el límite de `80 kB`.
