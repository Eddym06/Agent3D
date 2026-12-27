# Resistencia: tensiones y deformación

**Cuándo:** comparar diseños de una pieza maciza, o de dos a cinco que se tocan, con apoyos y cargas conocidos. No sirve para declarar que algo aguantará.

## Pasos
1. `fea_install(do="status")`. Si falta algo, `fea_install(do="install")` descarga Gmsh y CalculiX: pide permiso.
2. Pregunta la carga: cuánto, dónde y hacia dónde. 1 kg colgado son 9,81 N. Si no lo sabe, propón un valor y di que es supuesto.
3. `fea_study(do="create")`. La pieza necesita STEP, un solo sólido y material con módulo de Young.
4. Busca las caras con `measure(do="entities")`: tipo, área, centro y normal. No adivines un id.
5. `fea_study(do="set_fixture")` donde de verdad se sujeta. `fixed` = no se mueve nada; `slide` = apoyada: resbala, pero tampoco se levanta.
6. `fea_study(do="set_load")`: `force` en N totales, `pressure` en MPa, `moment` en N·m. `-z` es hacia abajo en el mundo; `push` empuja contra la cara. Se reparte por toda la cara: si la carga real entra más arriba, añade el par que falta con `moment`.
7. `fea_solve` con `quality: "draft"` para ver si el planteamiento tiene sentido; después `normal`. Una pieza corriente tarda unos 10 s, y 3 s si solo cambian las cargas. Para una cifra que importe, `converge: true`: son hasta tres cálculos y puede tardar minutos.
8. `fea_results(do="show")` lo enseña y `fea_results(do="probe")` lee un punto.

Cuando ya sepas las caras, manda los pasos 3 a 7 juntos con `batch`; `"$1.id"` es el estudio recién creado.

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

## Desde el movimiento
Para una pieza que trabaja dentro de un mecanismo, no copies fuerzas a mano:
1. Simula con `motion_simulate` (mira [simulación](simulacion.md)). La simulación debe ser de la versión actual: si es antigua, repítela.
2. Calcula con `fea_results(do="from_motion", run="run_1a2b3c4d", quality="draft", instants=2)`. Sin `parts` se calculan las 12 piezas propias con más carga (las compradas, si las pides); `instants` elige los peores instantes por fuerza, par, contactos e inercia (no más de 8 por pieza).
3. Lee `parts` ordenadas de peor a mejor: `factor`, `max_von_mises`, `max_displacement`, `time_s`, `instant`, `dominant_load` y `equilibrium_error_percent`. Al acabar, el usuario ve todas las piezas a la vez, cada una según lo cerca que está de su propio límite, con la más débil señalada.
4. Cambia lo que ve: `fea_results(do="show", part="p_…")` una sola pieza; `all=true` todas otra vez; `kind="modes"` (o `stress`, `buckling`, `thermal`) otro tipo de simulación. Él hace lo mismo pulsando una pieza en la vista.

Ejemplo corto para un brazo con una carga en la punta: simula con `motion_simulate` y luego pide
`fea_results(do="from_motion", quality="draft")`. El resultado usa las fuerzas y pares vectoriales de cada junta, los contactos con su punto, el peso y la inercia de cada punto. No inventa una sujeción: fija solo los seis grados de libertad sobrantes en puntos de reacción casi nula y da el desequilibrio. **Si `equilibrium_error_percent` pasa del 2 %, no hay factor fiable** y lo dice. Los avisos indican qué caras se usaron para cada junta o contacto, y si no se encontró una cara no se coloca la carga en cualquier sitio. Entre piezas unidas, la fuerza pasa por donde se tocan (menos de 0,3 mm), no por la junta dibujada; si tiene varios caminos se reparte por área, sin contar el apriete de los tornillos, y lo avisa. En juntas acopladas, la fuerza se pone donde se tocan: entera en el flanco de un diente (con lo que separa las ruedas), en el arco de la polea o en la rosca, y la malla se afina ahí. En una correa falta el tensado previo; un acople `ratio` no dice qué une las piezas y se queda en sus juntas, con un aviso. Los tornillos y tuercas cuentan sin rozamiento. Un pico de choque de un solo paso se distingue de una carga sostenida: si el peor instante es un pico, la cifra es orientativa.

## Vibraciones
`fea_results(do="modes")` calcula las frecuencias naturales (Hz) de una pieza y avisa si algo la hará vibrar:
- Usa un estudio con sus fijaciones (`study`, sus cargas no cuentan) o `free: true` con `part` para la pieza suelta.
- `masses`: lo que lleva encima y no está dibujado, en kg y caras donde va atornillado. Se reparte como masa sin rigidez ni giro.
- `sources`: nombre y `rpm` o `hz` (un número o [mínimo, máximo] si arranca), con `orders` (por defecto [1, 2]; un ventilador de 5 aspas usa 5). Avisa de fuentes a menos del 20 % de un modo y, aparte, de un arranque que lo cruza.
- `run`: una simulación guardada; saca de ella giros constantes y picos periódicos sostenidos de juntas de la pieza, y dice hasta qué frecuencia puede ver (mitad del muestreo).
Devuelve cada modo con su frecuencia, hacia dónde se mueve y el punto que más se mueve en el mundo, y la masa arrastrada por eje. La forma se guarda normalizada (máximo 1): no es un desplazamiento en mm ni da tensiones. `fea_results(do="show", shape=2)` enseña un modo.

Ejemplo: un soporte de motor de 1,5 kg a 2400 rpm con dos armónicos y el motor de 0,8 kg atornillado a una cara:
`fea_results(do="modes", study="st_…", masses=[{"name": "motor", "kg": 0.8, "faces": ["f_…"]}], sources=[{"name": "motor", "rpm": [0, 3000], "orders": [1, 2]}], quality="draft")`.

Leer: `warnings` arriba trae primero los cruces de arranque y las cercanías, con la distancia en % y qué hacer (más rigidez o menos masa suben el modo; menos rigidez o más masa lo bajan; u otra velocidad). Dos modos con la misma frecuencia (viga cuadrada, placa redonda) son dos y su dirección es arbitraria dentro del par. Los modos de 0 Hz de una pieza suelta o a medio sujetar no son vibración. No se conoce el amortiguamiento: se avisa de la resonancia, no de cuánto se moverá. Un plástico impreso tiene otra rigidez según la dirección y la sujeción real cede: la frecuencia real suele salir más baja.

## Pandeo
`fea_results(do="buckling", study="st_…", modes=3, quality="normal")` calcula con cuánta carga la pieza se aparta de lado (`*BUCKLE` de CalculiX, las mismas cargas y sujeciones que `fea_solve`; el peso propio, si está activado, también se multiplica).
- Devuelve `load_factor` (multiplica todas las cargas) y `load_n` (carga total en N), `material_factor` (límite elástico o rotura del mismo caso elástico) y `governs` (`buckling` o `material`, el que se alcanza antes).
- `modes` trae cada forma con su `factor`, `direction_text` y `world_point`. La forma se guarda normalizada a 1: no tiene mm ni tensiones. `fea_results(do="show", shape=2)` la enseña.
- Factores negativos van aparte en `reverse`: pandean con la carga al revés y no son peligro para la carga actual. A tracción no hay positivo: es una respuesta correcta (`load_factor: null`).
- `warnings` dice si el factor es menor que 3, si pandeo y material están cerca (se suman y falla antes), si el pandeo es teórico porque antes cede el material, y qué cambiar: más grueso en la dirección en que se dobla, más corto, un apoyo a media altura o un nervio. El pandeo lineal es optimista: una pieza real y una lámina fina curva pandean antes. Un plástico impreso pandea con el tiempo a menos carga.
- Se niega sin cargas, sin sujeciones, si la pieza puede moverse entera, sin material, con malla abierta o en caucho y TPU. Menos de dos elementos en el grosor de una pared fina sale avisado.

Ejemplo: una pata de 200×20×10 mm de acero, empotrada abajo y cargada a compresión con 1 kN:
`fea_results(do="buckling", study="st_…", modes=3, quality="draft")`. Compara `load_factor` con `material_factor`, mira la dirección de la primera forma y, si el factor es bajo, engorda la sección en esa dirección.

## Calor
`fea_results(do="thermal", study="st_…", heat=[…], quality="draft")` calcula la temperatura en régimen **estacionario** (la que acaba alcanzando, no cuánto tarda) y, si el estudio tiene sujeciones, la dilatación y la tensión elástica que produce; las cargas del estudio se suman. Con `part` en vez de `study` calcula el calor y la dilatación libre, sin factor. `ambient` es la temperatura sin tensión (20 °C por defecto).
- Cada condición de `heat` lleva `faces` y **una sola** de: `temperature` (°C, temperatura fija), `power_w` (W en total entre sus caras, negativo si sale) o `air_temperature` con `h` (aire alrededor: °C y W/m²·K; aire quieto 5–10, ventilador 25–100). Sin temperatura fija ni aire, solo potencia no tiene equilibrio y se niega. No se calcula radiación ni aire en movimiento; el contacto entre piezas no entra.
- Las propiedades térmicas (conductividad W/m·K, dilatación 1/K, calor específico J/kg·K y temperatura de ablandamiento °C) salen de la tabla de materiales. Si el material no está en la tabla, se dice qué falta y se pueden pasar en la llamada: `conductivity`, `expansion`, `softening`.
- Usa mm, N, MPa y mW: 1 W = 1000 mW; la conductividad en W/m·K es el mismo número en mW/mm·K; `h` en W/m²·K se multiplica por 1e-3. Un error de unidades da mil veces más o menos.
- Devuelve `max_temperature` y `min_temperature` con su punto, `softening` (`exceeded` y `volume_percent` del volumen que pasa del ablandamiento), `expansion` (mm), `max_von_mises`, `factor`, `thermal_stress` y `mechanical_stress` separados (el total es la suma de los campos), y `heat` con el calor firmado de cada condición más `heat_balance` (`in_w`, `out_w`, `error_percent`). `fea_results(do="show", field="temperature")` lo enseña y `fea_results(do="probe")` da la temperatura en puntos y caras.
- Si se pasa de la temperatura de ablandamiento no se da factor: ahí el cálculo elástico ya no vale. Las propiedades son las de temperatura ambiente; cerca de ablandarse un plástico pierde casi toda su rigidez. Un plástico impreso con relleno conduce menos que macizo y distinto según la dirección. Una cara sujeta `fixed` entera no deja dilatarse esa cara y exagera la tensión junto a ella: mejor `slide` o sujetar lo justo.
- Se niega sin condiciones de calor, solo potencia sin salida, dos temperaturas distintas en la misma cara, cara inexistente, temperatura bajo el cero absoluto, `h` negativo, material sin datos térmicos, malla abierta o si cambia el diseño (el resultado queda desfasado al cambiar material o condiciones).

Ejemplo: un soporte de motor a 70 °C sujeto por una cara, con aire a 20 °C y h = 10:
`fea_results(do="thermal", study="st_…", heat=[{"faces": ["f_9c8b7a6d"], "temperature": 70}, {"faces": ["f_1a2b3c4d"], "air_temperature": 20, "h": 10}], quality="draft")`.
Lee primero `max_temperature`, `softening`, `max_von_mises`, `factor` y `warnings`: si el factor es bajo, separa la fuente de calor, deja holgura para que dilate, usa apoyos `slide` o añade una vía de escape (aletas o más aire).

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

## Deformación al imprimir
`fea_results(do="warp")` dice cuánto se curva la pieza al soltarla de la cama, en la postura de `print_prepare(do="orient")`. Da `material`, `air` (el aire junto a la pieza) y `printer`.
- `basis: "estimated"`: compara posturas, materiales o temperaturas. **No des los milímetros como ciertos.** `measured`: corregido con piezas de esa impresora; di también `blind_error_percent`.
- `material`: también con fibra (`petg_cf`, `nylon_cf`…). `data` dice de dónde sale el dato de ese plástico: cuéntalo.
- `reference`: piezas parecidas medidas por otros se quedaron cerca; aun así es un borrador. En piezas de más de 6 mm de alto da de más.
- `compensate`: la dobla al revés para que salga recta. `supported` necesita `supports: true` al laminar; `flat` no, pero la base sale curva. Da siempre `likely_mm`, no solo `left_mm`.
- Para bajarla: menos largo apoyado, aire más caliente, otro material, otra postura o partir la pieza.
- Si la persona trae medidas, crea cada barra, calcúlala con sus datos y anótala con `fea_results(do="warp_measure")`. Solo medidas reales. Cómo se hacen: `docs/medir-deformacion.md`.
