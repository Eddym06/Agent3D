# Deformación al imprimir

**Estado (26-12-2026):** calcula los milímetros y aprende de medidas propias. Falta medir en una impresora de la casa, compensar la pieza y meterlo en `print.explore`. Cómo medir: [medir-deformacion.md](medir-deformacion.md).

## Cómo calcula
`fea.warp` (`plugins/fea/warp.py` y `layers.py`):
1. Gira la pieza a su postura de impresión y la parte en capas de cubos. Las caras horizontales grandes caen justo entre dos capas.
2. Imprime de abajo arriba, pegada a la cama. Cada capa nace con los nudos de abajo donde ya se movieron y los de arriba en su sitio del archivo, que es donde pone el plástico la impresora. Bajo un voladizo supone un soporte.
3. Cada capa encoge al enfriarse. Al final suelta la cama y la pieza se curva.

Lo que encoge una capa a la altura `z` es `A · (1 − e^(−z/25 mm))`, con `A = 7,83e-3 · (capa/0,254)^0,427`. Las de abajo siguen calientes y tiran menos. Solo es la parte que curva; el encogimiento general lo corrige el laminador.

## De dónde sale
De 33 combinaciones de tamaño y capa, dos piezas de cada una, impresas en ABS en una Dimension Elite con cámara a 75 °C y medidas con escáner: [Armillotta, Bellotti y Cavallaro, 2018](https://bura.brunel.ac.uk/bitstream/2438/25747/1/FullText.pdf) ([doi](https://doi.org/10.1016/j.rcim.2017.09.007)), tablas 2 y 5. El escáner daba 0,2 mm incluso en lo recto (textura y ruido): se resta como parte de la medida, no de la pieza.

| Comprobación | Resultado |
|---|---|
| Las 33, con el ajuste hecho | 10,5 % de error medio, 32 % el peor |
| Dos piezas iguales entre sí | 6,9 % |
| Tamaños no usados para ajustar | del 8 % (largo 140) al 21 % (alto 1,5; peor caso 48 %) |
| Barra con encogimiento lineal contra la fórmula de la viga | a menos del 3 % |
| T, L y placa con agujero al afinar la rejilla | cambian menos del 15 % |

## Otros plásticos
Se escala por lo que dilata y por los grados que se enfría ya rígido. **No está comprobado**: sale como `estimated` y solo vale para comparar. PLA, PETG y ABS; el nailon y el TPU se rechazan porque no hay datos.

Se buscaron más medidas publicadas y no se pudieron usar: el [estudio de 2025 con PLA](https://www.mdpi.com/1996-1944/18/19/4537) y el [de ABS de 2021](https://www.mdpi.com/2073-4360/13/21/3849) no dan en el texto lo necesario para repetirlos. No se encontró ninguna tabla abierta de PLA o PETG con medidas de la pieza y deformación.

## Límites que se dicen siempre
- Pieza maciza. No ve el relleno, el ventilador, la velocidad, la temperatura de la cama ni una esquina que se despega.
- `bed_pull` dice dónde tira más de la cama, sin cifra: justo en el borde crece sin parar al afinar.
- Todo sale como borrador.

## Lo que falta
1. **Medidas propias**, y con ellas saber el error de verdad.
2. **Compensar:** deformar la pieza al revés y volver a calcular. Las caras de unión y los agujeros no se tocan sin decirlo.
3. **`print.explore`** con este límite: orientación, material y capa.
4. El tiempo entre capas desde el G-code, y el agarre a la cama con su fallo.
