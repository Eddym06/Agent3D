# Resistencia: tensiones y deformación

**Cuándo:** comparar diseños de **una** pieza maciza con apoyos y cargas conocidos. No sirve para declarar que algo aguantará.

## Pasos
1. `fea_tools`. Si falta algo, `fea_install_tools` descarga Gmsh y CalculiX: pide permiso.
2. Pregunta la carga: cuánto, dónde y hacia dónde. 1 kg colgado son 9,81 N. Si no lo sabe, propón un valor y di que es supuesto.
3. `fea_create_study`. La pieza necesita STEP, un solo sólido y material con módulo de Young.
4. Busca las caras con `measure_entities`: tipo, área, centro y normal. No adivines un id.
5. `fea_set_fixture` donde de verdad se sujeta. `fixed` = atornillada o pegada; `slide` = apoyada, resbala.
6. `fea_set_load`: `force` en N totales, `pressure` en MPa, `moment` en N·m. `-z` es hacia abajo en el mundo; `push` empuja contra la cara.
7. `fea_solve` con `quality: "draft"` para ver si el planteamiento tiene sentido; después `normal`. Para una cifra que importe, `converge: true`.
8. `fea_show` lo enseña y `fea_probe` lee un punto.

## Cómo leerlo
- `factor` 1 = empieza a deformarse para siempre (o a romper, si `basis` es `ultimate`). Un factor de cientos casi siempre delata una carga o una unidad equivocada.
- `mesh_dependent: true`: el máximo está en una esquina viva o en el borde de una fijación y crece al afinar. Usa `max_away` y `factor_away`, y dilo.
- Una pieza impresa se calcula maciza; entre capas es más débil. El resultado lo valora aparte.

## Errores comunes
- **`not_held`:** falta sujetar en una dirección. El mensaje dice hacia dónde se escapa.
- **Fijar toda la base** cuando son cuatro tornillos: fija los agujeros.
- **Dar la cifra de un borrador** como definitiva.

## Comprobar
Las reacciones suman la carga, la deformada tiene la forma que esperas y el máximo cambia poco al afinar. Cuenta: carga, apoyos, material, malla, factor, avisos y el ensayo físico que propone.
