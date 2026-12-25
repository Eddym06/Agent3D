# Encargo: cuatro objetos del escritorio

Diseña con código, en este orden: **mug**, **mouse**, **keyboard** y **monitor**. Se verán a medio metro, junto a modelos fotográficos reales y al portátil de `objetos/laptop`: tienen que parecer fotos de producto, no juguetes. Es la mesa de alguien que diseña: moderna, sobria, cálida.

**Rápido y bien: de 5 a 8 minutos por objeto y 3 vueltas.** Sin planes largos. Modela, mira las imágenes, corrige. Termina uno antes de empezar el siguiente.

## Dónde
Solo dentro de `modelos/objetos/{mug,mouse,keyboard,monitor}/`. No cambies `ficha.json`, el portátil, otras carpetas ni otros programas. No instales ni descargues nada. No hagas commit. No uses subagentes. Cierra solo lo que abras.

## Con qué
- El portátil (`objetos/laptop/modelo.mjs`) es el ejemplo de cómo se usa el kit y se exporta. **Mejora lo que allí falló.**
- Medidas, origen y límites: la `ficha.json` de cada uno. Milímetros, Z arriba, todo bajo el nodo `body`.
- **Letras y dibujos: con fuente de verdad, no con mapas de puntos.** Haz un `textura.py` con Pillow (`../backend/.venv` no está aquí: usa `C:/Users/eddym/Downloads/Agent3D/backend/.venv/Scripts/python`), con `C:/Windows/Fonts/segoeui.ttf` o similar, dibujando al doble y reduciendo. Guarda los píxeles en un archivo `.rgba` y cárgalo en `modelo.mjs` como `DataTexture`. Nada de texto pixelado.

## Cada objeto
- **mug:** cerámica gris azulada con esmalte satinado y base sin esmaltar, color piedra; borde redondeado, pared con grosor visible, asa cómoda bien fundida con el cuerpo (sin costura ni choque), café oscuro dentro con un anillo claro en la orilla. Variación leve de tono, sin dibujo ni texto. Asa hacia +X.
- **mouse:** cuerpo asimétrico para la mano derecha, curvas continuas, dos botones con ranura **hueca** entre ellos, rueda de goma con dientes dentro de su hueco, dos botones laterales a la izquierda, lateral de goma con textura fina y deslizadores debajo. Negro mate o grafito, nunca negro absoluto. Los botones quedan hacia +Y.
- **keyboard:** 87 teclas (sin bloque numérico) en su sitio y tamaño reales, con filas de perfil escalonado, caras cóncavas, cantos redondeados y huecos de verdad entre teclas, por donde se ve la placa. Cuerpo claro, teclas en dos tonos y una de color de acento (Esc). Letras españolas con Ñ, nítidas y al derecho leídas desde -Y. Patas traseras de goma. Sin cable.
- **monitor:** panel fino con marco mínimo, trasera curva con rejilla y hueco de conexiones, brazo del pie y base delgada de metal. Pantalla al frente, hacia -Y, con el material llamado `pantalla`, encendido: un programa de diseño 3D original (una pieza mecánica bien sombreada en el centro, árbol de piezas a un lado, propiedades al otro), con textos cortos en español, nítidos. La imagen, de 1024 px de ancho.

**Sin marcas, logotipos ni nombres comerciales.**

## Errores que no se aceptan
Partes que flotan o se atraviesan, caras invertidas, superficies que parpadean por estar en el mismo plano, cantos afilados, huecos pintados en vez de hechos, letras borrosas, al revés o fuera de sitio, y aspecto de plástico liso sin variación.

## Entrega de cada uno, lista para la app
1. Desde `modelos/`: `node objetos/ID/modelo.mjs` y `node ver-componente.mjs objetos/ID/modelo.glb`. Debe decir **CUMPLE**.
2. **Abre y mira** `vistas.jpg` y `detalle.jpg`, anota los tres peores defectos y corrígelos. Repite.
3. Desde `modelos/`: `C:/Users/eddym/Downloads/Agent3D/backend/.venv/Scripts/python ../scripts/biblioteca.py . ID`. Es el preparador de la app: escribe el modelo reducido y su ficha con las formas de choque. No debe decir PESA DEMASIADO; mejor por debajo de 500 kB. Si al reducir se estropea, ajusta `faces`, `side` o `hulls` en `receta.json`. Corrige también el peso (`mass`, kg) si no es creíble.
4. `NOTAS.md`, media página: medidas, vueltas, hora de inicio y de fin, y qué quedó flojo.

Al acabar los cuatro, di en una línea por objeto cuánto tardaste, el peso final en kB y lo peor que le queda.
