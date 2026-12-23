# Errores reales a evitar y lista de crítica visual

## 1. Errores técnicos frecuentes y su solución
1. **GLB > 6 MB con solo ~70k triángulos**:
   - *Causa*: `RoundedBoxGeometry` y `ExtrudeGeometry` generan geometrías sin índice; si se fusionan así, se triplican los vértices.
   - *Solución*: usar `crearColector()` de `kit-impresora.mjs`, que aplica `mergeVertices(geom, 1e-3)` respetando aristas duras (suelda solo posición+normal+UV idénticos) y baja el peso a la mitad.
2. **El calcetín o los conductos violan `z < boquilla`**:
   - *Causa*: `ExtrudeGeometry` con `bevelSize = b` expande el contorno 2D **hacia fuera** en `b` mm en todas las direcciones (un perfil que empieza en `z = 5.3` con bisel `0.9` baja a `4.4 mm`); un `TubeGeometry` de radio `r` baja `r` mm bajo su eje.
   - *Solución*: sumar siempre el `bevelSize` o radio del tubo al calcular la cota mínima (`z_perfil - bevel >= boquilla + 0.25`).
3. **Orientación invertida al extruir en Y (`extruirY`)**:
   - *Causa*: rotar `-Math.PI / 2` en X manda `+Y` de la forma 2D a `-Z` (volcando conductos por debajo de la boquilla).
   - *Solución*: usar `extruirY` del kit (`rotateX(+Math.PI / 2)`), donde `shape.x -> X` y `shape.y -> +Z`.
4. **Choque inesperado de `plate` con `base`**:
   - *Causa*: retenes circulares de rodamientos o cables traseros de la cama que cuelgan 2 mm por debajo del carro reducen `plate.min.z` y hacen que las guías Y de `base` superen `F + plate.min.z + 0.5`.
   - *Solución*: fijar una cota suelo estricta `plateMinZ` para todo `plate` (bloques, retenes y cables) y dejar el tope de las guías de `base` al menos `0.5 mm` por debajo de `F + plateMinZ`.
5. **Z-fighting (parpadeo en tiras o aros)**:
   - *Causa*: pegar ranuras, aros o chapas sobre la misma cara plana de otra pieza (p. ej., canal de guía lineal o placa PEI sobre su cuerpo, o adorno sobre una columna).
   - *Solución*: modelar rebajes y canales **directamente en la sección 2D** de la extrusión (como `addGuiaLinealMGNX` o rebajes de columna/travesaño) y separar siempre capas superpuestas al menos `0.15 mm`.
6. **Clips, cables o soportes invadidos por `beam`**:
   - *Causa*: `ver.mjs` no comprueba choques de `beam` con `base`; un clip a media columna atraviesa el carro Z en `i3`, y en `corexy` el carro lateral de `beam` en `Y = ±hy` (casquillos, bloque lateral y poleas) puede atravesar soportes fijos, poleas traseras o motores NEMA.
   - *Solución*: en `i3`, pasar cables/tubos fijos por detrás del máximo `Y` de `beam` o bajo `z = 0`. En `corexy`, compactar el carro lateral de `beam` y dejar margen libre (al menos `2–5 mm`) entre su extremo en `Y = ±hy` y los soportes, poleas y motores traseros/delanteros de `base`.
7. **Fallos de `GLTFExporter` en Node con texturas**:
   - *Causa*: Node no tiene `FileReader`, `ImageData` ni `OffscreenCanvas` (necesarios para `DataTexture` y `roughnessMap`).
   - *Solución*: usar `exportarGLB` de `kit-impresora.mjs`, que instala los shims mínimos y codifica PNG con `node:zlib`.
8. **Tapa frontal abombada con arrugas o traspasos**:
   - *Causa*: deformar una `BoxGeometry` deja pliegues diagonales en sus aristas, y hundir bruscamente un rebaje circular en una malla esférica pellizca los polígonos vecinos.
   - *Solución*: usar `tapaAbombada` (superelipsoide continuo sin `recess` brusco) y encastrar el aro biselado del ventilador con falda metida dentro del domo y el fondo oscuro `0.2 mm` por delante del ápice.

## 2. Lista de crítica visual (director de arte en cada vuelta)
Revisa siempre `vistas.jpg` (las 6 tomas, fondo claro y oscuro) y `detalle.jpg` (cabezal y cama):
- **Tonos del cuerpo sobre fondo claro y oscuro**: ¿el gris claro se funde con el fondo blanco/gris claro? Nunca uses blanco casi puro (`> #d0d0d0`); usa un **gris claro cálido** (`~#c3c1bc`) y **diferencia al menos dos tonos entre carcasas** (`bodyPrimary` vs `bodySecondary` / `bodyAccent`). En impresoras **oscuras** (p. ej. CoreXY cerradas), usa `crearMaterialesOscuros()` del kit y evita tintes azulados (`B - R >= 10` bajo `RoomEnvironment` se ve azul pizarra; mantén `B - R <= 2..3`).
- **Vidrios en CoreXY cerradas**: usa `MATS.glassClear` del kit (`opacity: 0.12`, tinte neutro `0xe6e8ea`, `depthWrite: false`) para leer con nitidez husillos, cama y cabezal sin velo azulado ni turbiedad.
- **Husillos y ventiladores**: reutiliza `addHusilloZ` (rosca fina sin efecto escalera) y `addRotorVentilador` (7 aspas inclinadas sin parecer emblema de marca) del kit.
- **Columnas, marcos y travesaños**: ¿son prismas lisos y rectos que delatan CAD rápido? Añade pies escalonados, capiteles, juntas entre semicaras, rebajes frontales o cambios de sección como un producto moldeado real.
- **Metales y poleas**: ¿alguna polea o eje sale blanco y quemado bajo la luz direccional (`intensity = 2.2`)? Oscurece y sube la rugosidad (`pulleyMetal`: `#4b5058`, `roughness ~0.46`) en poleas y bridas (`darkMetal`).
- **Tapa del cabezal y ventilador/visor**: ¿es una losa plana? Dale doble curvatura suave real (`tapaAbombada`). ¿El motivo circular del ventilador/extrusor recuerda a un emblema de marca de coches (p. ej., 3 radios en un aro)? Sustitúyelo por **rejilla protectora y/o 5–7 aspas de turbina**.
- **Uniones y continuidad**: comprueba que bisagras de pantalla, patas de goma, patines lineales y extremos de cables/tubos toquen sólidamente sin rendijas ni extremos flotando al aire.
- **Foco donde mira el usuario**: máxima nitidez en boquilla, calcetín, conductos de aire, guía lineal frontal y placa PEI continua (incluyendo la lengüeta); menos complejidad innecesaria detrás.
- **Poses extremas (`vistas.jpg` tomas 2 y 3)**: verifica que en los extremos del recorrido nada se cruce ni salga volando fuera de la estructura.
