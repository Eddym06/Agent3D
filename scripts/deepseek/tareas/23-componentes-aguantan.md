# Cuánto aguanta cada componente de robótica

La biblioteca (`backend/agent3d/plugins/forge/biblioteca/`) tiene componentes que la IA mete en sus diseños por su nombre: soportes de servo, articulaciones, eslabones, pinzas, ruedas. Ninguno dice cuánto aguanta. Queremos que, al elegir uno, la IA lea: «este eslabón de 100 mm en PLA aguanta 40 N en la punta con factor 2; lo primero que falla es el agujero del disco». Y que, si cambia una medida o el material, pueda volver a calcularlo sin inventarse el montaje.

**Qué hay que hacer:**
- Decide qué componentes cargan peso o par, y cuáles no (una caja con tapa, un separador): estos últimos se dicen y se dejan.
- A cada uno que carga, su **caso de trabajo**, escrito en el propio `.forge` con una línea de encabezado como las que ya hay (`// @clave: valor`): qué cara o agujero lo sujeta, dónde y hacia dónde carga, y la carga de referencia. Con nombres de caras del diseño, no con números: tiene que valer con otras medidas.
- Un comando que lo calcule, `forge.strength`: nombre del componente o pieza ya puesta en el proyecto, medidas, material y carga (por defecto, los de referencia). Monta el caso con lo que ya existe (`fea.solve`, `fea.buckling` si es esbelto, `fea.modes` si lleva un motor), sin copiar cálculo, y devuelve la carga que lleva con factor 2, qué falla antes y dónde, y qué cambiar. Cada pieza del componente que trabaja, por separado: un conjunto no se calcula como un bloque.
- Una tabla ya calculada (medidas de serie, PLA y PETG, calidad normal) guardada con la huella del diseño con que se calculó: `forge.help` la enseña en una línea por componente y avisa si el componente cambió después.

**Lo que no se puede hacer mal:**
- Impreso no es macizo: usa la resistencia entre capas que ya calcula `fea` con la orientación de impresión que declara el componente, y da el peor de los dos números. Sin orientación declarada, dilo.
- Una sujeción «fija» en un agujero de tornillo exagera la rigidez y la tensión en su borde: manda la tensión lejos del borde, como hace `fea.solve`, y se dice.
- No sumes lo que no se ha calculado: tornillos, encajes a presión, dientes desgastados, golpes, calor y carga mantenida quedan fuera, y se dice.
- Nunca «aguanta» a secas: siempre carga, factor, material y calidad. Es una estimación, no una certificación.
- Si un componente sale débil, no lo cambies: dilo en el informe con la medida que lo arreglaría. Corregir el diseño lo decide el dueño.

**Compruébalo:** un eslabón sencillo contra la viga en voladizo a mano (menos de un 10 %, con su sección real), el soporte de servo contra una escuadra a mano (orden de magnitud y zona del fallo), el doble de grosor en la dirección en que dobla baja la tensión como toca, y cada componente en sus medidas mínima y máxima: el caso se monta solo o se niega con su motivo. La prueba larga, aparte y corta en CI.

Descripción del comando de cuatro líneas como mucho y campos de media línea: la lista de herramientas de la IA está en su límite, y no se acortan las de otros. Lo largo, en la guía de la biblioteca.
