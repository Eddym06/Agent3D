# Vibraciones y pandeo

**Cuándo:** hay un motor, un ventilador o algo que gira cerca de la pieza, o la pieza es larga y fina y trabaja a compresión. Necesita Gmsh y CalculiX y, casi siempre, un estudio con sus sujeciones: [esfuerzos](esfuerzos.md).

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

## Errores comunes
- **Olvidar lo que lleva encima:** un motor atornillado baja la frecuencia. Va en `masses`.
- **Leer la forma como un movimiento en mm:** está normalizada.
- **Quedarse con el factor de pandeo solo:** compáralo con `material_factor`; manda el menor.

## Comprobar
Con el doble de grosor la frecuencia sube y el factor de pandeo también. Di la separación en % con cada fuente, qué sujeción supusiste y que el amortiguamiento no se conoce.
