# Pandeo: con cuánta carga una pieza esbelta se dobla de golpe

Una columna, una biela o una pared fina no fallan porque el material llegue a su límite: se apartan de lado de repente, a veces con mucha menos carga. Hoy `fea.solve` da un factor de tensión y no lo avisa. Queremos que la IA pregunte: «¿esta pata aguanta sin pandear, y qué manda aquí, el pandeo o el material?». Vale para cualquier pieza: una pata, un soporte de chapa, un tubo, una pared impresa.

**Parte de lo que ya hay.** En esta rama está `fea.modes` (`plugins/fea/modes.py`), ya revisado: vibraciones con CalculiX, formas guardadas con `shapes`, `fea.show(shape=)`, `summary.kind`. Lo que los dos comparten (lanzar CalculiX, leer formas, normalizar, describir hacia dónde se mueve, guardar el resultado) se saca a un sitio común y lo usan ambos; no lo copies. Las pruebas de vibraciones tienen que seguir pasando.

**El comando:** `fea.buckling` (trabajo largo, cancelable). Recibe el estudio (con sus sujeciones y sus cargas), cuántas formas (3 por defecto, 10 como mucho) y la calidad, como `fea.solve`.

**Devuelve,** lo más importante arriba y corto:
- `load_factor`: por cuánto hay que multiplicar todas las cargas del estudio para que pandee, y qué carga total es esa en N;
- qué manda: compara con el factor del material del mismo caso (se calcula aquí, elástico, con lo que ya hay en `run.py`), y dice cuál se alcanza antes;
- cada forma con su factor, hacia dónde se aparta dicho en palabras y dónde está el punto que más se mueve, en el mundo;
- los avisos y qué cambiar (más grueso en la dirección en que se dobla, más corto, un apoyo a media altura, un nervio).

**La física, y es lo que no se puede hacer mal:**
- CalculiX con `*BUCKLE` (el paso lleva las mismas cargas que `solver.py` escribe para lo elástico). `solver.solve` manda lo lineal a memoria: no te sirve tal cual.
- El peso propio también se multiplica por el factor. Si el estudio lo cuenta, dilo.
- Factor negativo: pandea con la carga al revés. No es peligro para esta carga: se aparta de la lista principal y se dice aparte. Una pieza que solo trabaja a tracción no pandea: es una respuesta correcta, no un error. Pide a CalculiX suficientes valores para que los negativos no escondan el primero positivo.
- Dos formas iguales (columna cuadrada o redonda) son dos, no un error.
- El pandeo lineal es optimista: supone una pieza perfecta y la carga bien centrada. Una real pandea antes; en láminas finas curvas, bastante antes (hasta varias veces). Dilo siempre, y no digas nunca «segura». Por debajo de 3 avisa.
- Si el factor de pandeo pasa del de material, el número de pandeo es teórico: la pieza cede antes. Si los dos se parecen (hasta el doble uno del otro), se suman y falla antes que cualquiera: dilo.
- La forma no tiene tamaño: normalizada a 1, sin milímetros ni tensiones.
- Plástico impreso: otra rigidez según la dirección y, con carga mantenida, pandea con el tiempo a menos carga. Dilo.

**Resultado guardado** como el de vibraciones: `summary.kind = "buckling"`, `shapes` con `value` = factor y `unit` = "×". Mira los mismos lectores que ya separan `modes` (listar, desfasado, `checks`, `safety`, `worst_stress`): un pandeo no puede pasar por una tensión. Cuidado con el desfase: aquí sí cuentan las cargas.

**Compruébalo contra cuentas a mano**, ejecutando de verdad Gmsh y CalculiX, con menos de un 3 % donde la viga es esbelta (largo ≥ 20 × ancho):
- Euler, `P = π²·E·I/(K·L)²`, con K = 2 (empotrada y libre), K = 0,5 (empotrada en los dos extremos, uno puede acercarse) y K = 0,699 (empotrada y articulada). Piensa bien cómo se consigue cada sujeción con `fixed` y `slide` (que no entra ni sale, pero resbala) sobre las caras; si una no se puede con lo que hay, dilo en el informe y prueba la que sí se puede de forma equivalente. No la des por buena sin decirlo;
- sección rectangular: pandea hacia el lado delgado, y el segundo factor es el del otro lado, `(b/h)²` veces;
- el doble de carga, la mitad de factor; el doble de largo, un cuarto;
- a tracción: ninguna positiva, y lo dice;
- placa cuadrada fina apoyada o empotrada en los bordes y comprimida, contra la fórmula de placas (`σ = k·π²·E/(12(1−ν²))·(t/b)²`, con el k de esa sujeción);
- barra corta y gruesa: manda el material;
- la pieza girada en el conjunto: mismos factores, direcciones giradas.

**Casos imposibles, con su error y su salida:** sin cargas, sin sujeciones, pieza que se puede mover entera, sin material, malla abierta, caucho y TPU (el pandeo lineal no vale: se niega o sale como borrador con aviso; elige y explícalo), cancelar a mitad, malla demasiado gruesa para una pared fina (menos de dos elementos en el grosor: dilo).

Añádelo al grupo `fea_results` de `plugins/agent/toolset.py` como `buckling`. La lista de herramientas de la IA tiene un límite de 180 000 caracteres y quedan unos pocos miles: descripción de cuatro líneas como mucho y campos de media línea. **No acortes las ayudas de otros comandos para hacer sitio.** Lo largo va en `skill/guides/esfuerzos.md`, en un apartado corto con un ejemplo. El cálculo va en un archivo nuevo del plugin, lo más corto que puedas: sin sinónimos de campos ni datos repetidos en la salida. Una pieza corriente en borrador, en menos de 20 s.
