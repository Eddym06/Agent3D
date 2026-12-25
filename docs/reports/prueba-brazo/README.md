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

## Qué arreglar en Agent3D, por gravedad
1. **La física en calidad normal no arranca** con 80 piezas aunque solo haya 7 juntas: `too_many_pairs`. Comprobado, también en vivo.
2. **Respuestas demasiado grandes:** `forge` y hasta `project_get_state` devuelven `result_too_large` con `ok: false` aunque el cambio sí se hizo. Comprobado. Resumen por defecto y detalle a petición.
3. **Choques falsos en borrador:** dedos que atraviesan el cubo, muñeca que se frena con unos tornillos.
4. `forge edit` borra sin avisar los materiales puestos con `parts_edit`.
5. Los redondeos no dicen qué arista falla ni cuánto cabe.
6. Lento: unos 90 s por construir el conjunto con `clear` (comprobado); `try`, más de 5 minutos.
7. `joints.reach` a un punto demasiado lejano culpa a los topes de la pinza en vez de decir que el brazo no da más (comprobado).
8. Falta: par estático por eje, tornillos de biblioteca, y explicar mejor cómo usar un STEP comprado dentro de un conjunto.
9. La cremallera no se acopla sin un paso `gear … rack`; la guía no lo explica. `joints list` separa las fijas y despista al sumar masas.
