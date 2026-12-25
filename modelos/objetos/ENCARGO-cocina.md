# Encargo: cinco objetos de la cocina

Diseña con código, en este orden: **faucet**, **sink**, **microwave**, **wall_cabinet** y **fridge**. Se verán desde medio metro a dos metros, junto a modelos fotográficos (pan, fruta, ollas, tabla de cortar) sobre una encimera clara con azulejo blanco detrás. Cocina actual, sencilla y cálida: acero cepillado, frentes verde salvia mate y algún detalle de roble. Tienen que parecer fotos de producto.

**Rápido y bien: de 2 a 6 minutos por objeto y 3 vueltas.** Modela, mira las imágenes, corrige. Termina uno antes de empezar el siguiente.

## Dónde
Solo dentro de `modelos/objetos/{faucet,sink,microwave,wall_cabinet,fridge}/`. No cambies `ficha.json` ni otras carpetas o programas. No instales ni descargues nada. No hagas commit. No uses subagentes. Cierra solo lo que abras.

## Con qué
- Ejemplos hechos con el kit: `objetos/monitor/modelo.mjs` y `objetos/keyboard/modelo.mjs` (letras con `textura.py`, Pillow y fuente de verdad, dibujadas al doble y reducidas; Python: `C:/Users/eddym/Downloads/Agent3D/backend/.venv/Scripts/python`).
- Medidas, **origen** y límites: la `ficha.json` de cada uno. Milímetros, Z arriba, todo bajo el nodo `body`. Lee bien el origen: no es igual en todos.

## Cada objeto
- **faucet:** base redonda con su arandela, cuerpo, caño alto que sube y se curva en arco continuo, boquilla con rejilla hueca y palanca lateral fina. Acero cepillado, con el brillo alargado en el sentido del cepillado. El caño, un solo tubo sin escalones ni costuras; uniones con el cuerpo redondeadas.
- **sink:** chapa de verdad: borde fino con canto redondeado, seno **hueco** con esquinas y fondo redondeados, ligera caída hacia el desagüe, cesta del desagüe con agujeros hechos. Se ve por dentro: las caras interiores tienen que estar bien orientadas. Acero satinado con marcas muy leves de uso. Nada por encima del borde.
- **microwave:** cuerpo grafito claro, puerta con ventana oscura de trama fina y profundidad, tirador, mando giratorio y pocos botones con textos cortos en español, reloj con la hora 10:24 encendida (material `hora`), rejilla lateral **hecha**, no pintada, y patas.
- **wall_cabinet:** dos puertas lisas verde salvia mate con canto biselado y rendija real entre ellas, tiradores de barra finos de latón cepillado, costados, y cara inferior de roble con una tira de luz empotrada, apagada.
- **fridge:** dos puertas blanco cálido mate, ligeramente curvas en los cantos, rendija y goma entre ellas, tiradores verticales empotrados, zócalo con rejilla y patas. Sin pantalla ni dispensador.

**Sin marcas, logotipos ni nombres comerciales.**

## Errores que no se aceptan
Partes que flotan o se atraviesan, caras invertidas, superficies en el mismo plano que parpadean, cantos afilados, huecos pintados, letras borrosas o al revés, y aspecto de plástico liso sin variación. En la entrega anterior quedó flojo esto: una unión visible entre el asa y la taza, y formas demasiado simples. Cuida las uniones y añade los pequeños detalles que hacen creíble cada objeto.

## Entrega de cada uno, lista para la app
1. Desde `modelos/`: `node objetos/ID/modelo.mjs` y `node ver-componente.mjs objetos/ID/modelo.glb`. Debe decir **CUMPLE**.
2. **Abre y mira** `vistas.jpg` y `detalle.jpg`, anota los tres peores defectos y corrígelos. Repite.
3. Desde `modelos/`: `C:/Users/eddym/Downloads/Agent3D/backend/.venv/Scripts/python ../scripts/biblioteca.py . ID`. No debe decir PESA DEMASIADO; mejor por debajo de 400 kB. Si al reducir se estropea, ajusta `faces` o `side` en `receta.json`. En `sink`, no toques sus `shapes`.
4. `NOTAS.md`, media página: medidas, vueltas, hora de inicio y de fin, y qué quedó flojo.

Al acabar, di en una línea por objeto cuánto tardaste, el peso final en kB y lo peor que le queda.
