# Prueba a ciegas: un brazo de cuatro ejes

25-12-2026. Un Claude Sonnet sin contexto, solo con la guía y las herramientas de Agent3D, recibió: «Diseña un brazo robótico de escritorio de cuatro ejes con servos y una pinza paralela, para imprimir en PETG en una cama de 220 × 220 mm. Tiene que alcanzar 250 mm y levantar 100 g en horizontal». Tardó 65 minutos, unas 450 llamadas y unas 45 con error (cifras suyas). El texto está en `brazo.forge`.

![Brazo](brazo.webp)

## Resultado
«Comprobado» es lo que se repitió aparte; lo demás es lo que dice Sonnet.

| | Punto | Resultado |
|---|---|---|
| 1 | Cambiar medidas rehace todo | **Cumplido.** Comprobado con brazo y antebrazo de 110/100, 100/90 y 125/120 |
| 2 | Sin choques | **No del todo.** Comprobado: 2 choques en 457 posiciones combinadas, plegado sobre la base. Aparecieron al ensanchar la base al final; Sonnet avisó de que no había repetido esa prueba. Con 125/120 no hay |
| 3 | Alcance y par | **Cumplido.** Comprobado con otra cuenta: 275 mm; hombro 0,678 N·m (margen 2,9), codo 0,301 (6,5), muñeca 0,086 (2,3) |
| 4 | Resistencia | Borrador de Sonnet: factor 14,9 o más. No repetido |
| 5 | Cama y laminado | **Cumplido.** Comprobado: 13 piezas, 2 placas, 327 g y 14 h en una Bambu A1. Cama real de 256; la pieza mayor mide 200 |
| 6 | Lista de compra | Mecánica completa; sin electrónica, fuente ni cables |
| 7 | Mover, coger y soltar | Solo en borrador, según Sonnet, con la base anterior. En calidad normal la física no arranca (comprobado) |

Falta en el diseño: la torreta solo la sujeta hacia arriba el tornillo del servo; hay paredes de 0,42 mm en la muñeca y 0,6 mm en los dedos; no se comprobó el armado. No está listo para imprimir.

## Por qué tardó 65 minutos
Medido en su registro: unos 12 minutos fueron del modelo y unos 53 esperando a Agent3D. Lo que más: 50-90 s por cada cambio del conjunto (la regla `clear` se recorría entera), reconstrucciones a varias medidas de hasta 180 s, `forge try` de más de 5 minutos, y rodeos por respuestas que llegaban como fallo sin serlo.

## Qué falló en Agent3D y cómo quedó (arreglado el 25-12-2026)
| | Fallo | Ahora | Medido con el brazo |
|---|---|---|---|
| 1 | La física en calidad normal no arrancaba (`too_many_pairs`) | Con muchas parejas de formas solo vigila las cercanas | Simula; las juntas llegan a −29,97 / 40,05 / −29,87° |
| 2 | Respuestas grandes llegaban como fallo | Llegan bien, resumidas, y `shortened` dice qué falta | `project_get_state` y `forge edit`: `ok: true` |
| 3 | Choques falsos en borrador | Da su forma de verdad a las piezas que chocan sin tocarse | Coge, sube 80 mm y suelta el cubo de 100 g |
| 4 | `forge edit` borraba materiales puestos a mano | Se respetan si el texto no dice nada nuevo, y se avisa | Prueba automática |
| 5 | Los redondeos no decían qué arista fallaba | La nombran; `fitting` redondea las que quepan y lista el resto | 14 de 20 |
| 6 | Lento | Recorrido más rápido y recordado; `travels: false` lo aplaza | Construir: 92 → 38 s; repetir sin cambios, 1,5 s; cambiar una medida sin recorrido, 8-14 s; `try`, 84 s |
| 7 | `joints.reach` culpaba a los topes de la pinza | Dice que al mecanismo le falta largo | Comprobado con [400, 0, 60] |
| 8 | Faltaban par por eje, tornillos y ayuda para comprados | `joints(do="hold")`; `add screw`, `nut`, `washer`; ayuda ampliada | Hombro 0,669 N·m frente a 0,678 a mano, con la carga 1 cm más cerca |
| 9 | Cremallera solo con dientes `gear` | `couple c = rack giro avance radius 7 mm`; `joints list` da el total | Prueba automática |

Al arreglarlos apareció otro que nadie había visto: **un acople con un piñón ligero cedía como una goma**: el piñón giraba 84° y los dedos se movían 0,6 mm. Corregido; la pinza aprieta 2,86 N, lo que da la cuenta par / (2 · radio).

Sigue lento: la primera construcción con `clear` y `forge try`, que en 84 s prueba 4 combinaciones y recorre el movimiento en una.
