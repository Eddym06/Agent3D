# Vibraciones: a qué ritmo vibra una pieza y si algo la va a hacer vibrar

Hoy `fea` solo sabe de cargas quietas. Queremos que la IA pregunte: «¿a qué frecuencia vibra este brazo y se la va a despertar el motor?». Vale para cualquier pieza: un soporte de ventilador, una placa, un brazo, una carcasa.

**El comando:** `fea.modes` (trabajo largo, cancelable). Recibe:
- la pieza y sus sujeciones: un estudio que ya exista (`study`; sus cargas no cuentan y no hacen falta) o `free=true` para la pieza suelta;
- cuántos modos (6 por defecto, 20 como mucho) y la calidad, como `fea.solve`;
- `masses`: lo que la pieza lleva encima y no está dibujado en ella (un motor, una pinza): kg y caras donde va atornillado. Sin eso, un soporte de motor da una frecuencia mucho más alta que la real;
- `sources`: lo que la sacude. Cada uno con nombre y `rpm` o `hz`, y cuántos armónicos (por defecto 1 y 2; un ventilador de 5 aspas o un motor paso a paso piden los suyos con `orders`). Admite un intervalo de velocidades, porque un motor arranca y pasa por todas;
- `run`: una simulación guardada, para sacar de ella a qué ritmos se mueve o recibe fuerza esa pieza.

**Devuelve:** cada modo con su frecuencia en Hz, cómo se mueve dicho en palabras (hacia dónde y dónde está el punto que más se mueve, en el mundo), cuánta masa arrastra en cada eje, y los avisos: qué fuente cae cerca de qué modo, a qué distancia en % y qué hacer (más rigidez, menos masa, otra velocidad). «Cerca» es menos de un 20 %; dilo en el resultado. Si la fuente pasa por el modo al arrancar, dilo aparte. Lo más importante, arriba y corto.

**La física, y es lo que no se puede hacer mal:**
- Unidades: con mm, N y MPa la densidad va en toneladas por mm³ (kg/m³ × 1e-12). Un error aquí da 31,6 veces más o menos.
- CalculiX con `*FREQUENCY` (se ejecuta como ya hace `solver.py`); si resuelves en memoria con la malla de `fast.py`, compruébalo contra CalculiX. No hay cargas: no te apoyes en caminos que las exigen. `solver.solve` manda lo lineal a memoria: no te sirve tal cual.
- La forma de un modo no tiene tamaño: **no des milímetros ni tensiones ni factor**. Guárdala normalizada (máximo 1) y dilo.
- Pieza suelta: los seis primeros modos son moverse entera, a 0 Hz. Sepáralos y no los cuentes como vibración; la matriz es singular y necesita un desplazamiento espectral. Una pieza a medio sujetar (gira en un eje) tiene alguno: es legítimo, avisa y no la niegues.
- Dos modos iguales (viga cuadrada, placa redonda) son dos, no un error: sus direcciones son arbitrarias dentro del par.
- Masa colocada sobre caras: repartida en ellas como masa, sin añadir rigidez. Si el centro del motor queda lejos de la cara, su giro no se cuenta: dilo.
- Lo que no se sabe: el amortiguamiento. Se puede avisar de una resonancia, no decir cuánto se moverá. Un plástico impreso tiene otra rigidez según la dirección. Sujeción perfecta: la real cede y la frecuencia real sale más baja.
- Del movimiento (`run`): las simulaciones guardan fuerzas de junta y velocidades por instante. Un movimiento de una sola vez no tiene ritmo: no te lo inventes; una junta que gira a velocidad constante sí (vueltas por segundo). Una serie muestreada a cierto paso no dice nada por encima de la mitad de su frecuencia: dilo.

**Resultado guardado:** en el mismo formato que los demás (`results.py`) y se enseña con `fea.show`. Lleva todos los modos: añade a la cabecera `shapes: [{"title", "value", "unit"}]` y, tras lo que ya hay en el archivo, un bloque de desplazamientos por forma (float32, vértices × 3). Sin `shapes`, el formato no cambia ni un byte y los archivos viejos se siguen leyendo. `fea.show` acepta `shape` (desde 1). La cabecera lleva `summary.kind = "modes"`. La interfaz la hago yo: no la toques. Mira qué comandos leen `summary` de un resultado (listar, desfasado, `worst_stress`, la impresión, los riesgos, `safety`, `checks`) y que ninguno se rompa ni tome un modo por una tensión.

**Compruébalo contra cuentas a mano**, ejecutando de verdad Gmsh y CalculiX, con menos de un 3 %:
- viga en voladizo de sección rectangular: `f = (β²/2π)·√(E·I/(ρ·A·L⁴))` con β = 1,8751 · 4,6941 · 7,8548, en sus dos direcciones;
- la misma viga suelta (β = 4,7300) y sujeta por los dos extremos (β = 4,7300);
- barra a lo largo: `f = √(E/ρ)/(4L)`;
- viga con una masa en la punta: `f = (1/2π)·√(3EI/((m + 0,2427·M)·L³))`;
- dos materiales: la frecuencia va con √(E/ρ); y el doble de grande todo, la mitad de frecuencia;
- la pieza girada en el conjunto: las mismas frecuencias y las direcciones giradas;
- una fuente puesta a propósito encima de un modo avisa y una lejos no; un arranque que lo cruza, también;
- la suma de masa arrastrada con muchos modos se acerca a la masa total y no la pasa.

**Casos imposibles, con su error y su salida:** sin material o sin densidad, malla abierta, cara que no existe, masa negativa, fuente sin velocidad, estudio sin sujeciones y sin `free`, caucho y TPU (la rigidez solo vale para movimientos pequeños: borrador y aviso), simulación borrada o vieja, cancelar a mitad.

Añádelo al grupo `fea_results` de `plugins/agent/toolset.py` como `modes`. La lista de herramientas de la IA está casi en su límite (`tests/agent/test_agent.py`): descripción de cuatro líneas como mucho y campos de media línea. Lo largo va en la guía `skill/guides/esfuerzos.md`, en un apartado corto con un ejemplo. Pon el cálculo en un archivo nuevo del plugin y no copies lo que ya hay: malla, sujeciones y guardado se reutilizan. Una pieza corriente en borrador, en menos de 20 s.
