# Deformación al imprimir

**Estado (26-12-2026):** calcula los milímetros y aprende de medidas propias. Compensa la pieza y cuenta la deformación en los ajustes. Falta medir en una impresora de la casa y meterlo en `print.explore`. Cómo medir: [medir-deformacion.md](medir-deformacion.md).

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
`plastics.py`: el tirón es lo que dilata en el plano de la capa por los grados que baja ya rígido. En el nailon, desde que cristaliza.

| Plástico | Dilatación, 10⁻⁶/K | Rígido a | De dónde sale | Piezas medidas |
|---|---|---|---|---|
| ABS | 90 | 105 °C | hoja típica | 33 tamaños, con ellos se ajustó |
| PLA | 68 | 60 °C | hoja típica | ocho barras, no usadas para ajustar |
| Nailon (PA12) | 118 | 151 °C | dilatación medida; la temperatura se ajustó a una pared | una pared |
| PETG | 65 | 78 °C | medida | ninguna |
| ASA, PC | 85 y 62 | 108 y 149 °C | hoja del fabricante; medida | ninguna |
| Nailon con fibra | 36 | 151 °C | medida a ±45° (Onyx) | ninguna igual; el PA12 con otras fibras bajó a entre el 10 y el 65 % |
| ABS y PETG con fibra | 29 y 23 | 107 y 76 °C | medida, con cordón muy grueso | ninguna |
| PLA con fibra | 23 | 60 °C | **supuesto**: un tercio del PLA | ninguna |

En ABS, PETG y nailon la fibra deja la dilatación entre el 31 y el 35 %. De ahí sale la suposición del PLA.

Comprobado con piezas que no se usaron para ajustar:

| Pieza | Calcula | Medido |
|---|---|---|
| PLA 140 × 40 × 3,5 | 0,60 mm | 0,57 y 0,64 |
| PLA 170 × 40 × 3,5 | 0,87 | 0,87 y 0,99 |
| PLA 140 × 40 × 15 | 0,57 | 0,33 y 0,47 |
| PLA 170 × 40 × 15 | 0,78 | 0,29 y 0,51 |
| Pared de ABS 100 × 2 × 50 | 1,6 a 1,8 según la rejilla | 1,5 |

**En piezas altas da de más.** Aquellas de 15 mm no eran macizas. Los valores de PLA se leyeron en una gráfica y no se sabe el aire que había: se supusieron 25 °C (con 30 °C da un 14 % menos).

Fuentes: [barras de PLA, 2020](https://escholarship.org/uc/item/4hz237sk); [pared de ABS, nailon y fibras, patente US 11718732](https://patents.google.com/patent/US11718732B2/en), tablas 3 y 4; dilatación de [ABS, PETG y PC con fibra](https://www.mdpi.com/1996-1944/15/8/2764), [nailon](https://www.mdpi.com/1996-1944/17/18/4668) y [Onyx](https://www.mdpi.com/2073-4360/13/21/3637); [ASA](https://prod.stratasys.com/contentassets/6da978b5d061469987285d6d62171061/mds_fdm_asa_0824a.pdf). No se encontró ninguna tabla abierta con piezas de PETG medidas.

## Compensar
`fea.warp` con `compensate` busca la forma que, al soltarse, acaba siendo la del CAD: imprime, mira cuánto se aparta, lo resta y repite tres veces. `print.slice` lamina esa forma mientras la pieza y su postura no cambien. El CAD no se toca y se guarda un STL.
- `supported`: toda la pieza sale recta, base incluida. Hay que laminar con soportes, porque la base deja de ser plana.
- `flat`: base plana en la cama, sin soportes. Salen rectos la cara de arriba y lo demás; la base, curva.

Una barra de ABS de 140 × 20 × 4 pasa de 1,72 a 0,006 mm, comprobado con otra rejilla; una L, de 0,76 a 0,13. **Eso supone que el cálculo acierta.** Por eso da también `likely_mm`: lo que quedaría si falla lo mismo que en piezas que no conocía (21 %). Laminado con OrcaSlicer de verdad; sin imprimir.

## Ajustes entre piezas
`fits.check` con `warp`: deforma las dos piezas, las coloca lo mejor posible y da el hueco más justo que queda. Si una gira, prueba ocho posiciones. Con `in_place` (bisagra impresa de una vez) avisa de los huecos en vertical más bajos que una capa, que salen soldados. Que los agujeros salgan pequeños no lo calcula: eso lo mide la probeta.

## Hilos
`print.slice` cuenta por placa (`strings`) los viajes por el aire de una pared a otra y cuántos van sin recoger el plástico. Dice dónde pueden nacer hilos, no cuánto plástico queda: no se encontraron medidas para eso.

## Límites que se dicen siempre
- Pieza maciza. No ve el relleno, el ventilador, la velocidad, la temperatura de la cama ni una esquina que se despega.
- `bed_pull` dice dónde tira más de la cama, sin cifra: justo en el borde crece sin parar al afinar.
- Todo sale como borrador.

## Lo que falta
1. **Medidas propias**, y con ellas saber el error de verdad. Lo primero, PETG.
2. **`print.explore`** con este límite: orientación, material y capa.
3. Piezas altas con relleno: hoy da de más.
4. El tiempo entre capas desde el G-code, y el agarre a la cama con su fallo.
