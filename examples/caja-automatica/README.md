# Caja automática de 3 marchas y marcha atrás

Modelo de una caja automática con tren Simpson: dos trenes planetarios iguales con el sol común, dos embragues y dos frenos de discos. Tiene 103 piezas, dientes reales y cambia sola. Todo cálculo es una estimación, no una certificación. No se ha fabricado ni montado.

Abrir `caja-automatica.a3d`. Guarda las cinco simulaciones de marcha, la del cambio automático y los 36 pasos de montaje.

## Cómo funciona
| Marcha | Embrague de avance | Embrague directo | Freno intermedio | Freno bajo | Relación por cuenta |
|---|---|---|---|---|---|
| N | | | | | no transmite |
| 1 | agarra | | | agarra | 2 + S/R = 2,4167 |
| 2 | agarra | | agarra | | 1 + S/R = 1,4167 |
| 3 | agarra | agarra | | | 1 |
| R | | agarra | | agarra | −R/S = −2,4 |

Corona R = 72 dientes, sol S = 30, satélite P = 21, tres por tren, módulo 1,25. La relación es vueltas de entrada por vuelta de salida.

- El embrague de avance une la entrada con la corona delantera. El directo la une con el sol.
- El freno intermedio para el sol. El bajo para el portasatélites trasero.
- La salida lleva el portasatélites delantero y la corona trasera.

## Par de los embragues
Sale de `medidas.py`: `par = caras · μ · F · rm`, con `rm = 2/3 · (r2³ − r1³) / (r2² − r1²)` y `F = presión · área del pistón − muelle`. Supuestos: μ = 0,10 (papel sobre acero con aceite), presión de 1 bar y muelles de 80 N (embragues) y 40 N (frenos). La entrada de diseño es de 2 N·m.

| | Caras | rm | F | Par | Lo que pide la peor marcha | Margen |
|---|---|---|---|---|---|---|
| Avance | 6 | 39,5 mm | 543 N | 12,9 N·m | 2,00 | 6,4 |
| Directo | 6 | 39,5 mm | 590 N | 14,0 N·m | 2,00 | 7,0 |
| Intermedio | 4 | 61,1 mm | 277 N | 6,8 N·m | 0,83 | 8,1 |
| Bajo | 8 | 61,1 mm | 277 N | 13,6 N·m | 6,80 | 2,0 |

## Comprobado
| Qué | Resultado | Cómo |
|---|---|---|
| Relaciones, con 1 N·m en contra a la salida | 2,4165 · 1,4166 · 0,9999 · −2,4001 | `motion.simulate`, una por marcha |
| Cambio solo, con 0,5 N·m en contra | N → 1 → 2 → 3 a 0,60, 1,36 y 2,55 s, sin volver atrás | Cambia a 175 y 450 °/s de salida |
| Choques | Ninguno, quieta ni en una vuelta de cada junta; ninguno en las simulaciones | `checks.final` y `motion.simulate` |
| Montaje | 36 pasos, y 36 más de los grupos que se montan en la mesa | `steps.verify` |
| Anillos elásticos | Se cierran entre 1,1 y 1,3 mm de radio, con 114 a 136 MPa de 650 | `steps.verify`, acción `snap` |
| Resistencia con 2 N·m de entrada en marcha atrás | Portasatélites trasero, factor 27,8; corona trasera, 11,5; tambor con ventanas, 5,8 | CalculiX, piezas macizas, cargas repartidas |
| Dientes | Factor mínimo 7,1 en el cambio automático | `motion.simulate` |
| Impresión | 33 piezas caben y se pueden imprimir; la carcasa y la tapa delantera, con soportes | `print.check` |

## No lleva o no está comprobado
- No hay convertidor de par: en su sitio va un volante de acero.
- No hay aceite, bomba, cuerpo de válvulas ni conductos. La presión es un dato. Las juntas de los pistones y los muelles de retorno no están dibujados.
- Los pistones no avanzan: en la simulación cada embrague pasa de suelto a apretado como un rozamiento que crece.
- El material de los discos de fricción figura como PETG porque el catálogo no tiene papel de fricción. μ no se ha medido.
- Una caja real lleva ruedas libres para que la 1.ª y la 2.ª no dependan de sincronizar los frenos. Aquí no hay.
- La corona delantera es más estrecha que sus satélites (7 mm de 12) y los tambores tienen ventanas para que se vea el mecanismo.
- Falta mirar el calor de los discos, el desgaste, las vibraciones, el error de fabricación y si caben la mano y la herramienta.
- Imprimir cambia las holguras: las de 0,2 mm entre discos pueden pedir lija.

## Archivos
- `medidas.py`: medidas y cuentas de los embragues. `python medidas.py` las escribe.
- `generar.py`: dibuja las piezas en `caja.forge`.
- `montar.py`: crea el proyecto, comprueba y simula. Con `--final` hace también la prueba final. Tarda unos 10 min.

Los mapas de tensión no se guardan, porque pesan 10 MB. Se rehacen con `fea.solve` en cada estudio.

Para verla: `motion.playback` con la simulación «Cambio automático N-1-2-3», y `steps.show` para el montaje animado.
