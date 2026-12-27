# Calor, dilatación y deformación al imprimir

**Cuándo:** una pieza va junto a algo caliente, o quieres saber cuánto se curvará al imprimirla. Necesita Gmsh y CalculiX: [esfuerzos](esfuerzos.md).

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

## Deformación al imprimir
`fea_results(do="warp")` dice cuánto se curva la pieza al soltarla de la cama, en la postura de `print_prepare(do="orient")`. Da `material`, `air` (el aire junto a la pieza) y `printer`.
- `basis: "estimated"`: compara posturas, materiales o temperaturas. **No des los milímetros como ciertos.** `measured`: corregido con piezas de esa impresora; di también `blind_error_percent`.
- `material`: también con fibra (`petg_cf`, `nylon_cf`…). `data` dice de dónde sale el dato de ese plástico: cuéntalo.
- `reference`: piezas parecidas medidas por otros se quedaron cerca; aun así es un borrador. En piezas de más de 6 mm de alto da de más.
- `compensate`: la dobla al revés para que salga recta. `supported` necesita `supports: true` al laminar; `flat` no, pero la base sale curva. Da siempre `likely_mm`, no solo `left_mm`.
- Para bajarla: menos largo apoyado, aire más caliente, otro material, otra postura o partir la pieza.
- Si la persona trae medidas, crea cada barra, calcúlala con sus datos y anótala con `fea_results(do="warp_measure")`. Solo medidas reales. Cómo se hacen: `docs/medir-deformacion.md`.

## Errores comunes
- **Solo potencia, sin salida:** hace falta aire o una temperatura fija.
- **Sujetar entera una cara que tiene que dilatar:** la tensión sale exagerada.
- **Suponer la cabina:** en ABS y ASA cambia mucho. Pregunta qué marca el sensor; en una impresora cerrada, 55-60 °C.

## Comprobar
`heat_balance` cuadra, la temperatura baja al alejarse de la fuente y en la deformación dices si es `estimated` o `measured`.
