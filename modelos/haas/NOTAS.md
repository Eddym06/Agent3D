# NOTAS — Centro de mecanizado vertical (tipo Haas VF-2)

Modelo 3D procedural (`haas/modelo.glb`) generado con Node + Three.js reutilizando `kit-impresora.mjs`, `torno/piezas.mjs` y `fresadora/piezas.mjs`. Sin marca, logotipo ni nombre en ninguna pieza.

## Referencias consultadas
- Especificaciones de máquina actual (recorridos X/Y/Z, mesa, nariz de husillo, envolvente y cambiador lateral SMTC):
  - https://www.haascnc.com/machines/vertical-mills/vf-series/models/small/vf-2.html (recorridos 762 × 406 × 508 mm, mesa 914 × 356 mm, ranuras en T de 16 mm a paso 125 mm, distancia nariz-mesa 102–610 mm)
  - https://www.haascnc.com/productivity/tool-changers/smtc.html (arquitectura del cambiador lateral con brazo doble y carrusel horizontal)
  - https://www.haascnc.com/productivity/chip-management/chip-auger.html (bandeja inclinada, sinfín helicoidal y descarga lateral)
- Estándar y cotas de portaherramientas CAT40 (cono 7:24, línea de calibre 44,45 mm, brida en V de 63,5 mm, tirante):
  - https://www.haastooling.com/ (referencia de geometría de tirante/retention knob y cono CAT40)
  - https://www.accusizetools.com/ (cotas estándar de tirante CAT40 y ranura en V)

## Decisiones de diseño y contrato (`ficha.json`)
- **Sistema de coordenadas**: mm reales, `+Z` arriba, frente en `-Y`, suelo en `z = 0`, eje del husillo en `x = 0, y = 0`.
- **15 nodos raíz** exactamente en las posiciones de `ficha.json`, sin rotar ni escalar:
  - `base`: patas niveladoras en `z = 0`, bancada de fundición nervada, guías lineales Y (cima `z = 688` para holgura limpia con `saddle`), husillo Y con servomotor, columna trasera (cara delantera `y = 420`, `z = 690..2180`) con guías Z y servomotor superior, bandeja inclinada, sinfín helicoidal y boca de salida a la derecha (`x <= 946`).
  - `enclosure`: laterales y trasera bicolor (gris claro satinado + gris oscuro carbón + acento rojo oscuro discreto), armario eléctrico trasero con puertas/rejillas/seccionador, barras LED interiores. **Sin techo** sobre la zona de mecanizado para permitir vista superior. Frente detenido en `y = -552` (holgura de 8 mm ante `front`).
  - `front`: panel frontal con hueco redondeado `x ∈ [-500, 500]`, dos tapas de servicio inferiores con manillas/rejillas/manómetro, rieles de puertas, carenado izquierdo del cambiador y panel de control CNC en brazo articulado a la derecha (pantalla oscura con gráficos geométricos sin texto, teclado, volante MPG, potenciómetros, botones de marcha/parada y seta de emergencia).
  - `door_l`, `door_r`: puertas correderas con ventana transparente real (`windowGlass`, `transparent: true, opacity: 0.18`), junta interior oscura y tiradores tubulares con bridas (`y >= -824.8`). Se deslizan ±480 mm por delante de `front` sin tocarlo.
  - `saddle`: carro transversal sobre patines Y (`z = 693.5..796.3`), con guías lineales X perfiladas extruidas en X y husillo de bolas X.
  - `table`: mesa de acero rectificado **912 × 355,8 mm** (dentro de ±457 × ±178) con cima exacta en `z = 0`, 3 ranuras en T a lo largo de X (paso 125 mm) y patines inferiores X.
  - `vise`: mordaza de precisión sobre la mesa (`z ∈ [-74.6, -0.3]`), bridas de amarre, husillo central y cuadradillo frontal.
  - `jaw`: UNA mordaza móvil (`y ∈ [0, 54.4]`, `z <= 17.9`) con cara endurecida ranurada, tornillos Allen superiores embutidos y lengüeta guía.
  - `head`: nariz del husillo en `z = 0`, anillo distribuidor y 4 boquillas de refrigerante articuladas de latón cuya salida cae exactamente en `[±64, ±64, 6]` apuntando a `[0, 0, -120]`, carenado frontal moderno bicolor, rejillas y motor vertical superior.
  - `holder`: portaherramientas CAT40 real (`z ∈ [-70, 95.6]`, `r <= 31.65`), tirante superior, cono 7:24, brida con ranura en V centrada en `z = -20`, muescas asimétricas y tuerca ER con agujero central. **1.984 triángulos** (límite 3.500).
  - `changer`: cuerpo fijo del cambiador (`x ∈ [-467, -202]`, `z ∈ [1532, 2020]`) con placa de anclaje a la columna (`y <= 415`), caja de levas **hueca** (`r_in = 34 mm`) para alojar el eje del brazo (`r = 26 mm`) sin intersección BVH, motor reductor y soporte/motor del carrusel.
  - `arm`: brazo doble simétrico a 180° en Z, garras en C centradas en `x = ±280` que abrazan la ranura en V de `holder` con holgura limpia (`r_in = 27.6 mm` vs fondo ranura `26.8 mm`), eje vertical que permanece visible saliendo de `changer` incluso tras bajar 115 mm en la pose 5.
  - `carousel`: disco giratorio en X (`r <= 246`), cubo de unión hacia `changer` (`xLocal ∈ [16, 88]`) y 20 horquillas radiales.
  - `pocket`: funda hueca de nailon técnico (`z ∈ [-88, 11.4]`, `r <= 36.2`), boca en `z = -88` y orejetas superiores de articulación. **936 triángulos** (límite 1.200).

## Resumen de vueltas de revisión
1. **Vuelta 1**: Consolidación de paleta a 11 materiales reales (de 97 a 59 mallas para cumplir `<= 60`). En la inspección visual y métricas se detectaron las guías X de `saddle` extruidas en Y (fallo de `addGuiaLinealHGR` al no tener rama `x/+z`), Z-fighting en el panel inferior de `door_l`, exceso de `table`/`enclosure`/`front`/`door_*`/`changer` en cotas y solape de `mountPlate` con el patín Z de `base`/`head`.
2. **Vuelta 2**: Perfilado propio de guías X en X sobre `saddle`, mesa exacta con 3 ranuras en T sin labios sobresalientes, faldón frontal detallado (2 tapas de servicio con manillas, rejillas y manómetro), puertas sin Z-fighting y recorte de `camBridge`/`mountPlate` en `changer`. Resultado: **0 choques en las 7 poses y los 36 pares `no_chocan`**.
3. **Vuelta 3**: Ajuste fino de tiradores de puertas (`y >= -824.8`), rejillas inferiores del faldón frontal y radio exterior de `camCollar`/`camTop` en `changer` (`x <= -202`). Verificación final: **`CUMPLE`**.

## Métricas finales (`node ver-maquina.mjs haas/modelo.glb`)
- Resultado: **CUMPLE** (`fallos: []`)
- Triángulos totales: **107.700** (límite 150.000)
- Mallas: **59** (límite 60)
- Materiales: **11**
- Tamaño GLB: **3.711 kB** (límite 6.000 kB)
- `holder`: **1.984 tris** (límite 3.500)
- `pocket`: **936 tris** (límite 1.200)

## Qué no se pudo probar aquí
- Solo se validó con `ver-maquina.mjs` (estático por poses); no se ha probado todavía la animación continua del ciclo de cambio ni el rendimiento en el visor completo de Agent3D con virutas y refrigerante activos.
