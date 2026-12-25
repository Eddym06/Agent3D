# Encargo: cinco objetos de la sala

Diseña con código, en este orden: **rug**, **window**, **curtains**, **tv** y **floor_lamp**. Se verán de uno a tres metros, junto a modelos fotográficos (sofá, sillón, cojines, estantería, planta). Sala actual y cálida: roble, lino, lana y latón mate, con paredes claras. Tienen que parecer fotos de producto.

**Rápido y bien: de 2 a 6 minutos por objeto y 3 vueltas.** Modela, mira las imágenes, corrige. Termina uno antes de empezar el siguiente.

## Dónde
Solo dentro de `modelos/objetos/{rug,window,curtains,tv,floor_lamp}/`. No cambies `ficha.json` ni otras carpetas o programas. No instales ni descargues nada. No hagas commit. No uses subagentes. Cierra solo lo que abras.

## Con qué
- Ejemplos hechos con el kit: `objetos/faucet/modelo.mjs` y `objetos/monitor/modelo.mjs` (letras con `textura.py`, Pillow y fuente de verdad, dibujadas al doble y reducidas; Python: `C:/Users/eddym/Downloads/Agent3D/backend/.venv/Scripts/python`).
- Medidas, **origen** y límites: la `ficha.json` de cada uno. Milímetros, Z arriba, todo bajo el nodo `body`. Lee bien el origen: no es igual en todos.

## Cada objeto
- **rug:** tejido grueso visible, crema cálido con un dibujo geométrico sobrio en gris azulado y terracota apagada, borde rematado y flecos cortos **modelados** en los dos lados estrechos. Bordes algo irregulares y ondulación de 3 o 4 mm: nada de tablero plano.
- **window:** marco y dos hojas de madera pintada de blanco cálido, junquillos, junta, manilla de latón, bisagras y alféizar con vuelo. Cristal transparente (material `cristal`, `transparent`, casi invisible, con brillo). Por detrás del cristal, **nada**: la app pone el exterior.
- **curtains:** dos paños de lino natural a los lados, con pliegues verticales profundos e irregulares que se abren hacia abajo, dobladillo y ondas arriba; barra de latón mate con remates, soportes y anillas. Es tela: ni tubos iguales ni ondas de seno perfectas. Las dos caras visibles.
- **tv:** panel muy fino con marco de 6 mm, pantalla negra con reflejo suave y tinte frío, trasera con volumen, rejillas **hechas** y conexiones, y dos patas de metal en V invertida. Apagado, sin texto.
- **floor_lamp:** trípode de roble con patas torneadas y herraje de latón, pantalla de lino abierta por arriba y por abajo, con grosor, costura y aro; bombilla y portalámparas dentro. La pantalla usa el material `pantalla`, con una luz propia cálida y suave.

**Sin marcas, logotipos ni nombres comerciales.**

## Errores que no se aceptan
Partes que flotan o se atraviesan, caras invertidas, superficies en el mismo plano que parpadean, cantos afilados, huecos pintados, letras borrosas o al revés, y aspecto de plástico liso sin variación. La última entrega (grifo, fregadero, microondas) quedó muy bien: mantén ese nivel. Lo difícil ahora es la tela: tiene que tener peso, pliegues e irregularidad.

## Entrega de cada uno, lista para la app
1. Desde `modelos/`: `node objetos/ID/modelo.mjs` y `node ver-componente.mjs objetos/ID/modelo.glb`. Debe decir **CUMPLE**.
2. **Abre y mira** `vistas.jpg` y `detalle.jpg`, anota los tres peores defectos y corrígelos. Repite.
3. Desde `modelos/`: `C:/Users/eddym/Downloads/Agent3D/backend/.venv/Scripts/python ../scripts/biblioteca.py . ID`. No debe decir PESA DEMASIADO; mejor por debajo de 400 kB. Si al reducir se estropea, ajusta `faces` o `side` en `receta.json`.
4. `NOTAS.md`, media página: medidas, vueltas, hora de inicio y de fin, y qué quedó flojo.

Al acabar, di en una línea por objeto cuánto tardaste, el peso final en kB y lo peor que le queda.
