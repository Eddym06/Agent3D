# Resistencia: tensiones y deformación

**Cuándo:** comparar diseños de una pieza maciza, o de dos a cinco que se tocan, con apoyos y cargas conocidos. No sirve para declarar que algo aguantará.

## Pasos
1. `fea_install(do="status")`. Si falta algo, `fea_install(do="install")` descarga Gmsh y CalculiX: pide permiso.
2. Pregunta la carga: cuánto, dónde y hacia dónde. 1 kg colgado son 9,81 N. Si no lo sabe, propón un valor y di que es supuesto.
3. `fea_study(do="create")`. La pieza necesita STEP, un solo sólido y material con módulo de Young.
4. Busca las caras con `measure(do="entities")`: tipo, área, centro y normal. No adivines un id.
5. `fea_study(do="set_fixture")` donde de verdad se sujeta. `fixed` = no se mueve nada; `slide` = apoyada: resbala, pero tampoco se levanta.
6. `fea_study(do="set_load")`: `force` en N totales, `pressure` en MPa, `moment` en N·m. `-z` es hacia abajo en el mundo; `push` empuja contra la cara. Se reparte por toda la cara: si la carga real entra más arriba, añade el par que falta con `moment`.
7. `fea_solve` con `quality: "draft"` para ver si el planteamiento tiene sentido; después `normal`. Una pieza corriente tarda unos 10 s, y 3 s si solo cambian las cargas. Para una cifra que importe, `normal` con `converge: true`: empieza gruesa, afina solo donde más trabaja la pieza y dice el error que queda. Tarda de 5 a 20 s y sale mejor que `fine` a secas.
8. `fea_results(do="show")` lo enseña y `fea_results(do="probe")` lee un punto.

Cuando ya sepas las caras, manda los pasos 3 a 7 juntos con `batch`; `"$1.id"` es el estudio recién creado.

## Que pese menos
Con el estudio hecho y un requisito `strength` en `checks`, `forge(do="lighten", part)` quita material donde casi no trabaja y calcula hasta dónde puede. No lo hagas a ojo. Escribe en el diseño una línea `aligerado = …`, que se puede cambiar. También mira el pandeo de la versión final. Con `apply: false` solo lo propone.

## Varias piezas que se tocan
Cuando importa si una unión desliza, se abre o aprieta de más: `fea_study(do="create", part="p_a", joined=["p_b"], friction=0.2)`, hasta cuatro piezas además de la principal, con superficies exactas y modelo lineal.
- Las caras de las otras se nombran `p_b:f_1a2b3c4d`. Se tocan las que están a menos de 0,3 mm; la posición es la dibujada.
- Tornillo: `fea_study(do="set_load", kind="clamp", value=2000, faces=[…])` con las caras de los agujeros por los que pasa, y la cabeza y la tuerca se apoyan solas alrededor de las bocas. También valen dos caras planas opuestas. De par a fuerza, a ojo: F ≈ par / (0,2 · diámetro); 1 N·m en un M4 son unos 1250 N. En plástico el apriete baja con el tiempo.
- Roce orientativo: acero con acero 0,15-0,2; plástico con plástico o metal 0,2-0,35. Es un supuesto: dilo.
- Lee `joined.pairs`: `normal_n`, `shear_n`, `friction_used_percent`, `pressure_mpa` y `state` (`holds`, `near`, `slips`, `apart`). Una pieza en `escapes` no se sostiene y no hay factor. Sale un resultado por pieza y se ven todas con una sola escala.
- Siempre es borrador. No cuenta la rigidez del tornillo ni que se afloje. Tarda de 10 s a un par de minutos.

## Muelles, clips y piezas que se doblan
Con `model: "large"` el cálculo sigue a la pieza mientras se dobla. Si sabes cuánto se mueve y no la fuerza, usa la carga `move`, en mm (un clip que se abre 1,5 mm): `flex` da `force_n`, `stiffness_n_mm`, la curva y `limit_percent`, a qué parte del recorrido pasa de su límite. Para que un clip no se quede doblado: más largo, más fino o de un plástico que ceda más. Impreso, mejor tumbado: que no se doble entre capas.

## Fatiga
`fea_results(do="get", cycle="release")` (carga y suelta) o `"reverse"` (a los dos lados) añade `fatigue.text`: «miles», «entre decenas y cientos de miles». Solo en PLA, PETG, ABS, ASA, PC, PC-ABS y PA12, que tienen curvas publicadas de piezas impresas; en los demás se niega y hay que decirlo. **Es un orden de magnitud, no una vida útil:** nunca des un número de ciclos cerrado ni lo uses donde alguien pueda hacerse daño.

Otras preguntas tienen su guía: lo que aguanta cada pieza [en marcha](esfuerzos-movimiento.md), [vibraciones y pandeo](vibraciones.md), [calor y deformación al imprimir](calor.md).

## Cómo leerlo
- `factor` 1 = empieza a deformarse para siempre (o a romper, si `basis` es `ultimate`). Un factor de cientos casi siempre delata una carga o una unidad equivocada.
- `mesh_dependent: true`: el máximo está en una esquina viva o en el borde de una fijación y crece al afinar. Usa `max_away` y `factor_away`, y dilo.
- Una pieza impresa se calcula maciza; entre capas es más débil. El resultado lo valora aparte.

## Errores comunes
- **`not_held`:** falta sujetar en una dirección. El mensaje dice hacia dónde se escapa y `faces_that_would_hold`, qué caras planas lo frenarían: elige solo una que apoye de verdad.
- **Sujetarla de más:** con tornillos, fija la cara donde apoya cada cabeza. Fija el agujero solo si el tornillo va ajustado en él, y la base entera solo si va pegada. Si la carga empuja **de lado**, fijar solo las cabezas esconde el vuelco: la tracción de los tornillos y la tensión en la base salen más bajas de lo real. Calcula también con la base fija y di que los tornillos no están calculados. Si dudas, calcula dos sujeciones y da el rango.
- **Olvidar los tornillos:** un estudio de una pieza no mira lo que la sujeta. Dilo, o calcula la unión con `joined` y `clamp`.
- **Dar la cifra de un borrador** como definitiva.

## Comprobar
Las reacciones suman la carga, la deformada tiene la forma que esperas y el máximo cambia poco al afinar. Cuenta: carga, apoyos, material, malla, factor, avisos y el ensayo físico que propone.
