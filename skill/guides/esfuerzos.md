# Resistencia: tensiones y deformación

**Cuándo:** comparar diseños de **una** pieza maciza con apoyos y cargas conocidos. No sirve para declarar que algo aguantará.

## Pasos
1. `fea_install(do="status")`. Si falta algo, `fea_install(do="install")` descarga Gmsh y CalculiX: pide permiso.
2. Pregunta la carga: cuánto, dónde y hacia dónde. 1 kg colgado son 9,81 N. Si no lo sabe, propón un valor y di que es supuesto.
3. `fea_study(do="create")`. La pieza necesita STEP, un solo sólido y material con módulo de Young.
4. Busca las caras con `measure(do="entities")`: tipo, área, centro y normal. No adivines un id.
5. `fea_study(do="set_fixture")` donde de verdad se sujeta. `fixed` = no se mueve nada; `slide` = apoyada: resbala, pero tampoco se levanta.
6. `fea_study(do="set_load")`: `force` en N totales, `pressure` en MPa, `moment` en N·m. `-z` es hacia abajo en el mundo; `push` empuja contra la cara. Se reparte por toda la cara: si la carga real entra más arriba, añade el par que falta con `moment`.
7. `fea_solve` con `quality: "draft"` para ver si el planteamiento tiene sentido; después `normal`. Una pieza corriente tarda unos 10 s, y 3 s si solo cambian las cargas. Para una cifra que importe, `converge: true`: son hasta tres cálculos y puede tardar minutos.
8. `fea_results(do="show")` lo enseña y `fea_results(do="probe")` lee un punto.

Cuando ya sepas las caras, manda los pasos 3 a 7 juntos con `batch`; `"$1.study.id"` es el estudio recién creado.

## Cómo leerlo
- `factor` 1 = empieza a deformarse para siempre (o a romper, si `basis` es `ultimate`). Un factor de cientos casi siempre delata una carga o una unidad equivocada.
- `mesh_dependent: true`: el máximo está en una esquina viva o en el borde de una fijación y crece al afinar. Usa `max_away` y `factor_away`, y dilo.
- Una pieza impresa se calcula maciza; entre capas es más débil. El resultado lo valora aparte.

## Errores comunes
- **`not_held`:** falta sujetar en una dirección. El mensaje dice hacia dónde se escapa y `faces_that_would_hold`, qué caras planas lo frenarían: elige solo una que apoye de verdad.
- **Sujetarla de más:** con tornillos, fija la cara donde apoya cada cabeza. Fija el agujero solo si el tornillo va ajustado en él, y la base entera solo si va pegada. Si la carga empuja **de lado**, fijar solo las cabezas esconde el vuelco: la tracción de los tornillos y la tensión en la base salen más bajas de lo real. Calcula también con la base fija y di que los tornillos no están calculados. Si dudas, calcula dos sujeciones y da el rango.
- **Olvidar los tornillos:** el estudio mira la pieza, no lo que la sujeta. Dilo.
- **Dar la cifra de un borrador** como definitiva.

## Comprobar
Las reacciones suman la carga, la deformada tiene la forma que esperas y el máximo cambia poco al afinar. Cuenta: carga, apoyos, material, malla, factor, avisos y el ensayo físico que propone.
