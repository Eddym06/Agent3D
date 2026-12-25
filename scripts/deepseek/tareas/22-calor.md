# Calor: qué temperatura coge una pieza y qué le hace

Un motor caliente ablanda el plástico que lo sujeta; una pieza que se calienta y no puede dilatarse se tensa sola y se parte o se comba. Hoy nada de esto se calcula. Queremos que la IA pregunte: «con este motor a 70 °C, ¿hasta dónde llega el calor, se ablanda el soporte y qué tensión aparece?». Vale para cualquier pieza: un soporte de motor, un disipador, una carcasa, un marco entre dos paredes.

**Parte de lo que ya hay.** En esta rama están `fea.modes` y `fea.buckling`, ya revisados. Usa lo que comparten (lanzar CalculiX, guardar, describir) y lo de `run.py` (malla, sujeciones, factor, lectura de tensiones): no lo copies. Sus pruebas tienen que seguir pasando.

**Las propiedades que faltan.** `core/materials.py` tiene el catálogo; el modelo `Material` está en `core/models.py`, que no puedes tocar: mira qué campos tiene y, si falta alguno (conductividad W/m·K, dilatación 1/K, calor específico, temperatura a la que se ablanda), pon una tabla aparte en `core/materials.py` por familia de material, con de dónde sale cada valor. Un material que no esté en la tabla y no dé el dato: error que dice qué falta y deja darlo en la llamada. No inventes.

**El comando:** `fea.thermal` (trabajo largo, cancelable). Recibe:
- el estudio (sus sujeciones y, si las tiene, sus cargas mecánicas, que se suman) o `part` si solo se quiere la temperatura;
- `heat`: lista de condiciones, cada una con sus caras y una sola de estas: temperatura fija (°C), potencia que entra (W en total entre sus caras; negativa si sale) o aire alrededor (temperatura °C y cuánto enfría, W/m²·K);
- `ambient`: temperatura a la que la pieza está sin tensión, 20 °C por defecto;
- calidad, como `fea.solve`.

**Devuelve,** lo más importante arriba y corto: temperatura máxima y mínima y dónde; si alguna zona pasa de la temperatura a la que se ablanda su material (y qué parte del volumen); cuánto se dilata; si hay sujeciones, tensión máxima y factor, separando lo que pone el calor de lo que ponen las cargas; el calor que entra y sale por cada condición, con su balance; y qué cambiar (separar, holgura, otro material, una vía de escape para el calor).

**La física, y es lo que no se puede hacer mal:**
- Unidades: con mm, N, MPa y toneladas, la potencia es mW (N·mm/s): 1 W = 1000. Conductividad: 1 W/m·K = 1 mW/mm·K, el mismo número. Enfriamiento: 1 W/m²·K = 1e-3 mW/mm²·K. Un error aquí da mil veces más o menos.
- Régimen estacionario: cuánto acaba calentándose, no cuánto tarda. Dilo.
- CalculiX: `*HEAT TRANSFER, STEADY STATE` y, con las temperaturas de cada nodo, un paso mecánico con `*EXPANSION`. O, si resuelves la conducción en memoria (es lineal), compruébalo contra CalculiX. Lo mecánico con dilatación no pasa por caminos que solo saben de fuerzas: mira qué hace `fast.py` antes de usarlo.
- Solo con potencia y ninguna salida (ni temperatura fija ni aire) no hay equilibrio: se niega y dice qué añadir.
- La tensión que sale es la elástica **descontando** la dilatación libre. Una pieza que se dilata libre y uniforme tiene tensión cero: es la prueba que delata el error.
- Una pieza sujeta «fija» en una cara entera tampoco deja dilatarse esa cara: la tensión junto a ella sale exagerada. Dilo, como ya se hace con los bordes de fijación.
- Las propiedades cambian con la temperatura (un plástico cerca de ablandarse pierde casi toda su rigidez): el cálculo usa las de temperatura ambiente. Si se pasa de la temperatura de ablandamiento, no des factor: di que ahí ya no vale.
- Sin radiación ni aire en movimiento calculado: lo que enfría el aire es un dato de quien pregunta. Da valores típicos en la guía (quieto 5–10, ventilador 25–100 W/m²·K). El contacto entre dos piezas no se calcula: es de una sola pieza.
- Plástico impreso con relleno: conduce menos que macizo y distinto según la dirección. Dilo.

**Resultado guardado** en el mismo formato: `summary.kind = "thermal"` y un campo `temperature` (°C) por nodo, además de los de siempre si hay parte mecánica. `fea.show(field="temperature")` lo enseña. La interfaz la hago yo: no la toques. Mira los mismos lectores que ya separan `modes` y `buckling`: un resultado solo de temperatura no tiene factor ni tensión y no puede romper ni engañar a `checks`, `safety`, `list_results`, `probe` ni `worst_stress`. `probe` da también la temperatura. Cambiar el material o las condiciones lo deja desfasado.

**Compruébalo contra cuentas a mano**, ejecutando de verdad Gmsh y CalculiX, con menos de un 3 %:
- barra con sus extremos a dos temperaturas: reparto recto y calor `Q = k·A·ΔT/L`;
- barra con potencia en un extremo y temperatura fija en el otro: `ΔT = Q·L/(k·A)`;
- pared con aire por una cara y temperatura fija en la otra: las dos resistencias en serie;
- tubo caliente por dentro y frío por fuera: `Q = 2π·k·L·ΔT/ln(r2/r1)`;
- aleta larga con aire alrededor: `θ/θb = cosh(m(L−x))/cosh(mL)`, `m = √(hP/kA)`;
- barra calentada por igual y libre: se alarga `α·L·ΔT` y no tiene tensión;
- la misma entre dos topes: `σ = E·α·ΔT` de compresión (con sujeciones que dejen crecer de lado, para que sea la cuenta de una barra);
- calor más una carga: la suma de los dos por separado;
- el balance de calor entra = sale, menos de un 1 %;
- la pieza girada en el conjunto: lo mismo.

**Casos imposibles, con su error y su salida:** sin condiciones de calor, solo potencia sin salida, dos temperaturas distintas en la misma cara, cara que no existe, temperatura bajo el cero absoluto, enfriamiento negativo, material sin conductividad, malla abierta, cancelar a mitad.

Añádelo al grupo `fea_results` de `plugins/agent/toolset.py` como `thermal`. La lista de herramientas de la IA tiene un límite de 180 000 caracteres y queda muy poco: descripción de cuatro líneas como mucho y campos de media línea. **No acortes las ayudas de otros comandos para hacer sitio.** Lo largo va en `skill/guides/esfuerzos.md`, en un apartado corto con un ejemplo. El cálculo va en un archivo nuevo del plugin, lo más corto que puedas: sin sinónimos de campos ni datos repetidos en la salida. Una pieza corriente en borrador, en menos de 20 s.
