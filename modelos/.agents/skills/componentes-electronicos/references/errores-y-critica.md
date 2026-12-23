# Errores reales encontrados y lista de crítica visual

Aprendizajes reales obtenidos al modelar y verificar el `HC-SR04` con `ver-componente.mjs`.

## 1. Errores técnicos reales y cómo evitarlos

1. **Disparar triángulos y peso por usar `RoundedBoxGeometry` en piezas SMD y tapas cilíndricas en serigrafía**:
   - *Qué pasó*: la primera vuelta del HC-SR04 marcó **66 200 triángulos** y **3 035 kB** (más del doble del límite de 30 000 / 1 500 kB). `solderSilver` solo se comió 26 996 tris porque cada resistencia/condensador usaba 4 `RoundedBoxGeometry` (`~108 tris` cada una) y `silkWhite` sumó 10 108 tris por poner cilindros en cada vértice de cada letra.
   - *Solución*: en piezas `< 1 mm` (cuerpos/terminaciones SMD, pads) usa `BoxGeometry` o `PlaneGeometry`. En pistas, vías, marcos, aros y trazos de serigrafía usa geometría plana orientada a la cara (`PlaneGeometry`, `RingGeometry`, `ShapeGeometry`), y solapa ligeramente los extremos de los segmentos en vez de añadir cilindros. Bajó el HC-SR04 de **66 200 → 17 684 tris** y de **3 035 → 815 kB** sin pérdida visual.

2. **Normales invertidas en `LatheGeometry` / `revolucionZ` (se ve la PCB azul a través de las cápsulas)**:
   - *Qué pasó*: al definir la cavidad oscura y el cono piezoeléctrico de dentro hacia fuera (`r = 0.02 → 6.1`), `LatheGeometry` apuntó sus normales hacia `-Z` (abajo). Con *back-face culling*, el cono y el fondo desaparecieron y a través de la rejilla se veía el azul de la placa.
   - *Solución*: en `revolucionZ`, el recorrido **arriba → abajo** y **fuera → centro** genera normales hacia el eje interior y hacia `+Z`; **abajo → arriba** y **centro → fuera** genera paredes exteriores. Comprueba siempre `vistas.jpg` (cenital) y `detalle.jpg` tras cada cambio de perfil.

3. **Doble inversión de normales en la pared interior de un taladro**:
   - *Qué pasó*: aplicar a la vez `scale(-1, 1, 1)` e `index.array.reverse()` se cancela mutuamente y deja la pared interior invisible desde dentro del agujero.
   - *Solución*: usa solo `index.array.reverse(); computeVertexNormals();` (sin escala negativa) sobre el `CylinderGeometry` abierto (`openEnded = true`).

4. **Patas de `SOT-23` inclinadas al revés (flotando)**:
   - *Qué pasó*: rotar el tramo inclinado de una pata con `rotateX(s * 0.65)` sin calcular la dirección exacta entre `(y1, z1)` del cuerpo y `(y2, z2)` del pad dejó el extremo exterior levantado hacia arriba.
   - *Solución*: calcula siempre la pendiente desde las coordenadas reales de ambos anclajes (`Math.atan2(z2 - z1, y2 - y1)`) y usa el punto medio exacto, igual que en `addSOIC` y `addTransistorSOT23` del kit.

5. **`bevelSize` expande la huella real en `ExtrudeGeometry`**:
   - *Qué pasó*: al biselar el cuerpo y reborde del cristal HC-49 con `bevelSize = 0.25`, la pieza creció `0.5 mm` en X e Y y redujo la holgura frente a las cápsulas.
   - *Solución*: resta `2 * bevelSize` al ancho y largo de la `Shape` antes de extruir (ya corregido en `addCristalHC49`).

6. **Serigrafía que pisa pistas, vías o pads**:
   - *Qué pasó*: al mover `U2` encima del SOIC-8 (`y = 3.9`), el texto cruzó una pista del cristal y quedó pegado a una vía. Solo se detecta mirando `detalle.jpg` a alta resolución.
   - *Solución*: mantén `0.4+ mm` de margen entre letras y vías/pads, y comprueba en código las cajas envolventes (AABB) de todas las huellas de cada cara antes de dar por bueno el diseño.

7. **Puntas de pines redondeadas / escalonadas**:
   - *Qué pasó*: `CylinderGeometry` con 4 lados suaviza por defecto las normales entre las 4 caras piramidales y la punta del pin cuadrado parece blanda o mellada en primer plano.
   - *Solución*: convierte la pirámide de la punta con `toNonIndexed(); computeVertexNormals();` para caras planas nítidas (ya incluido en `kit-electronica.mjs`).

8. **Confundir orientación de texto en la cara trasera**:
   - *Qué pasó*: al ver el dorso desde `-Z`, `+X` queda a la izquierda y `-X` a la derecha. Si se dibuja texto como en el frente, sale en espejo.
   - *Solución*: usa `addSerigrafia(..., { face: "bot" })`, que espeja X automáticamente y coloca el texto leyendo en el sentido real al voltear la placa.

9. **Reutilizar `exportarGLB` / `crearColector` copiando código**:
   - *Regla*: impórtalos siempre desde `../../modelos-impresoras/scripts/kit-impresora.mjs` (o a través de `kit-electronica.mjs`). No dupliques shims de Node ni lógica de fusión.

## 2. Lista de crítica visual (director de arte + electrónico)

Revisa **todas** las tomas de `vistas.jpg` (claro, oscuro, cenital, frontal, dorso) y `detalle.jpg` (primer plano claro, pines en oscuro, macro del dorso, vista lejana):

- **Reconocibilidad al instante**: a tamaño real y en la vista lejana de `detalle.jpg`, ¿se identifica el componente en menos de un segundo?
- **Materiales y calibración en claro/oscuro**:
  - ¿El blanco de serigrafía es blanco roto (`~0xe6e8eb`) y no se quema en fondo claro?
  - ¿La placa muestra el **canto FR-4** (`~0x9b8f64`) entre las dos capas finas de máscara?
  - ¿Los metales (aluminio, estaño, rejilla) se distinguen entre sí sin parecer cromado cegador ni gris plástico plano?
  - ¿La cerámica MLCC (`smdCapTan`) contrasta claramente frente a resistencias e integrados (`icBlack`)?
- **Profundidad y detalle mecánico**:
  - Cápsulas, lentes, pantallas o pulsadores tienen cavidad, reborde o forma real — nunca un cilindro/plano ciego.
  - Los pines atraviesan la placa con pad/menisco cóncavo y el bloque plástico toca a ras sin rendijas.
  - Las patas *gull-wing* de SOIC y SOT-23 nacen del cuerpo y mueren en su pad con filete de estaño.
  - Los taladros de esquina son pasantes de verdad y están metalizados por dentro.
- **Serigrafía funcional**:
  - ¿Están los nombres exactos de los pines, polaridades (`+`/`-`) y referencias mínimas (`T`/`R`, `U1`...) sin pisar pistas, vías ni bordes?
  - ¿En el dorso se leen al derecho (no en espejo) y corresponden al pin físico correcto?
  - Cero logotipos, marcas ni nombres comerciales.
- **Cero artefactos y presupuesto holgado**:
  - Sin parpadeo (*Z-fighting*) en capas coplanares: separa máscara (`0`), pistas (`+0.016`), pads (`+0.022`), vías (`+0.026`), serigrafía (`+0.036`).
  - Sin piezas flotando, sin solapes entre huellas y con margen cómodo bajo `maximos` (`~50–70 %` del presupuesto para que 30 copias en escena vayan fluidas).

## Corregido en la revisión
- **Puntas de pin del revés**: la cara ancha de la pirámide quedaba hacia fuera y parecía una mariposa. En la tira recta, además, la punta flotaba a 0,6 mm del pin. Mira siempre las puntas en `detalle.jpg`: lo estrecho va hacia fuera y pegado al pin.
- **Pieza del kit sin mirar**: que se genere sin errores no basta; la primera vez que uses una función del kit, obsérvala renderizada.
