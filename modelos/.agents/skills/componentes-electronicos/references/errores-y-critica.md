# Errores reales encontrados y 12 preguntas de crítica visual

Aprendizajes reales acumulados al modelar y verificar `HC-SR04`, `MG90S`, `pila-aa`, `portapilas-1/2/4`, `motor-130`, `l298n` y `arduino-uno`.

## 1. Errores técnicos reales y cómo evitarlos

1. **`GLTFLoader` borra los puntos (`.`) de los nombres de pin**:
   - *Qué pasó*: en `arduino-uno`, `modelo.glb` contiene literalmente `pin_GND.2` y `pin_GND.3` en su JSON, pero `ver-componente.mjs` falla diciendo `Falta el nodo vacío pin_GND.2` porque `GLTFLoader` de Three.js ejecuta `PropertyBinding.sanitizeNodeName()` y los renombra a `pin_GND2` y `pin_GND3`.
   - *Qué hacer*: no renombres los pines por tu cuenta si `ficha.json` ya tiene puntos. Exporta el nombre exacto de `ficha.json` y documéntalo en `NOTAS.md`. Para componentes nuevos, evita puntos en los nombres de pin (usa `GND2` o `GND_B`).

2. **Textura `DataTexture` invertida verticalmente (`ATMEGA328P` al revés)**:
   - *Qué pasó*: Pillow guarda la fila `0` arriba y Three.js con `flipY = false` coloca la fila `0` en `v = 0`. Al usar `PlaneGeometry` por defecto (`v = 1` arriba), el texto salió reflejado en vertical.
   - *Solución*: invierte `v` en la geometría (`uv.setY(i, 1.0 - uv.getY(i))`) o usa `addEtiquetaTextura(..., { flipV: true })` del kit. En `ShapeGeometry` sobre la placa calcula `uv = ((x + W/2)/W, (H/2 - y)/H)`.

3. **Aviso `Image size is bigger than maxTextureSize` en `GLTFExporter` en Node**:
   - *Qué pasó*: `pcb_top.rgba` a `1372 × 1068` (y también `1024 × 797`) disparó el aviso de `GLTFExporter` en Node y dejó `modelo.glb` en `~1,5 MB`.
   - *Solución*: mantén texturas de etiqueta pequeñas (`512 × 128`) y, para placas grandes, revisa siempre el peso real del `.glb` frente a `maximos.kB`.

4. **`RoundedBoxGeometry` pellizca el sombreado en piezas muy finas**:
   - *Qué pasó*: las pestañas laterales de la chapa del USB tipo B (`0,44 mm` de espesor con radio `0,14 mm`) mostraron una mancha negra en forma de rombo en vista 3/4 oscura.
   - *Solución*: en pestañas, láminas y cuerpos con espesor `< 0,6 mm`, usa `BoxGeometry` limpia.

5. **Disparar triángulos por usar `RoundedBoxGeometry` en SMD o cilindros en cada vértice de letra**:
   - *Qué pasó*: la primera vuelta del HC-SR04 llegó a `66 200` tris y `3 035 kB` (>2× del límite).
   - *Solución*: `BoxGeometry`/`PlaneGeometry` en SMD `< 1 mm`, y trazos planos con ligero solape en `addSerigrafia`. Bajó a `17 684` tris y `815 kB`.

6. **Normales invertidas en `LatheGeometry` / `revolucionZ` y doble inversión en taladros**:
   - *Qué pasó*: perfiles definidos de dentro hacia fuera desaparecieron por *back-face culling*; en taladros, combinar `scale(-1, 1, 1)` e `index.array.reverse()` se canceló.
   - *Solución*: abajo → arriba para exteriores; arriba → abajo y fuera → centro para cavidades interiores. En paredes de taladro usa solo `index.array.reverse(); computeVertexNormals();`.

7. **Patas `SOT-23` flotando y puntas de pin al revés**:
   - *Qué pasó*: rotar una pata con ángulo fijo la levantó del pad; en una tira recta la pirámide de la punta quedó invertida y separada `0,6 mm`.
   - *Solución*: calcula siempre la pendiente desde `(y1, z1)` a `(y2, z2)` con `Math.atan2` y convierte la punta piramidal con `toNonIndexed(); computeVertexNormals();`.

8. **`bevelSize` infla la huella real en `ExtrudeGeometry`**:
   - *Solución*: resta `2 * bevelSize` al ancho y largo de la `Shape` antes de extruir (ya hecho en `addCristalHC49`).

9. **Serigrafía en el dorso en espejo o pisando vías/pistas**:
   - *Solución*: en la cara `-Z` usa `addSerigrafia(..., { face: "bot" })`. Deja `≥ 0,4 mm` de margen entre texto y vías/pads.

10. **Textura plana vs. pieza física que se oculta**:
    - *Qué pasó*: en la primera prueba de la media luna negra de los condensadores electrolíticos del Uno, usar `ShapeGeometry` casi coplanar la perdió visualmente desde vista isométrica.
    - *Solución*: dale un espesor real mínimo (`ExtrudeGeometry` de `0,04–0,06 mm`) y compruébalo en `detalle.jpg`.

## 2. Lista de 12 preguntas para criticar `vistas.jpg` y `detalle.jpg`

Contéstalas **mirando las imágenes**, nunca suponiendo que el código las cumple:

1. **¿Se reconoce al instante?** En la vista lejana (`detalle.jpg`, abajo a la derecha), ¿parece la pieza real en menos de un segundo?
2. **¿La silueta y los huecos son reales?** ¿Las bocas de USB, jack DC, bornas y tiras hembra tienen cavidad oscura y metal interior, no pegatinas negras?
3. **¿El canto de la PCB enseña la fibra FR-4?** ¿Se distinguen las dos capas finas de máscara de soldadura del núcleo color ocre?
4. **¿Todos los metales se diferencian entre sí?** ¿Se nota el contraste entre estaño (`solderSilver`), aluminio (`aluminumCap`), latón (`brass`) y plástico negro?
5. **¿Los blancos y negros sobreviven en fondo claro y oscuro?** ¿La serigrafía no se quema en claro ni los epoxis se vuelven manchas negras en oscuro?
6. **¿Cada pin y cada contacto está en su sitio?** ¿La cabeza del pin o la pinza hembra toca la coordenada exacta de `pin_NOMBRE`?
7. **¿Las soldaduras del dorso se ven fabricadas?** ¿Hay meniscos cóncavos limpios, pistas, vías y taladros metalizados sin caras invisibles?
8. **¿Las piezas móviles tienen holgura real?** En la pose `35 %` y en el recorrido `0..100 %`, ¿el botón, eje o brazo se mueve sin rozar?
9. **¿Los LED distinguen encendido y apagado?** ¿Cada material de `luces` se ve bien tanto apagado (toma clara) como encendido (toma oscura)?
10. **¿Toda la serigrafía está derecha y legible?** ¿No hay letras invertidas, cortadas bajo una tira de pines ni pisando vías o pads?
11. **¿Hay cero marcas comerciales?** ¿Comprobaste que no aparece el nombre de la marca, logotipo ni eslogan comercial en ninguna cara?
12. **¿Cero artefactos y presupuesto holgado?** ¿Sin parpadeo (*Z-fighting*), sin piezas flotando, sin sombreado pellizcado en pestañas finas y con margen bajo `maximos`?
