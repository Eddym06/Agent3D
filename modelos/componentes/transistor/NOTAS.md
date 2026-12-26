# Transistor NPN TO-92 (P2N2222A)

- **Resultado de verificación**: `CUMPLE`
- **Presupuesto**: `444` triángulos (tope 4 000), `3` mallas (tope 6), `32 kB` (tope 80 kB).
- **Caja**: `[-2,44, -2,00, -4,00]` a `[2,44, 1,94, 4,60]` mm.

## Orden de patas comprobado (P2N2222A)
Según la hoja de datos oficial de **onsemi P2N2222A** (encapsulado TO-92, Case 29-11, **Style 17**), mirando la **cara plana frontal (`-Y`)** con las patas hacia abajo (`-Z`), de izquierda (`-X`) a derecha (`+X`):
- **Pin 1 (`-1,27, 0, -4,00`)**: `C` (Colector)
- **Pin 2 (`0, 0, -4,00`)**: `B` (Base)
- **Pin 3 (`+1,27, 0, -4,00`)**: `E` (Emisor)

*(Nota: el orden **C–B–E** es específico del P2N2222A de onsemi; otros encapsulados genéricos PN2222A usan E–B–C.)*

## Medidas oficiales vs. estimadas
- **Con fuente** (JEDEC TO-226AA / onsemi Case 29-11): ancho `4,45–5,20 mm` (modelado `4,60 mm`), alto `4,32–5,33 mm` (modelado `4,60 mm`), fondo `3,18–4,19 mm` (modelado `3,60 mm`), pata `0,40–0,54 mm` (modelada `0,45 × 0,45 mm`).
- **Paso de pines**: `1,27 mm` (0,05") entre patas contiguas (`2,54 mm` entre extremos).
- **Estimado**: bisel del cuerpo (`0,14 mm`), tamaño y trazado del rótulo láser `P2N / 2222A`, longitud recortada de patas (`4,0 mm`).

## Evolución en 3 vueltas
1. **Vuelta 1**: cuerpo en D con bisel, 3 patas rectas en orden C–B–E y rótulo `P2N / 2222A`. Falló el límite en X (`±3,15 mm` > `±2,6 mm`) porque se usó el parámetro `size` en lugar de `height` en `addSerigrafia`, dejando el texto a `1,4 mm` de altura.
2. **Vuelta 2**: primer intento de ajuste (aún con `size`, siguió fallando en `±3,14 mm`).
3. **Vuelta 3**: se corrigió al parámetro real `height` (`0,88 mm` para `P2N` y `0,64 mm` para `2222A`) con trazo más legible (`0,09` y `0,075 mm`). El texto quedó perfectamente centrado dentro de la cara plana (`444` tris, `32 kB`, `CUMPLE`).

## Qué quedó más flojo
- El dorso curvo extruido (`curveSegments: 20`) muestra facetas verticales suaves en primer plano (`detalle.jpg` abajo a la izquierda).
