# Notas del modelo — Fresadora CNC de pórtico con mesa fija

Generado con `node fresadora/modelo.mjs` reutilizando `.agents/skills/modelos-impresoras/scripts/kit-impresora.mjs` y `torno/piezas.mjs` (misma paleta, fundición texturizada, acero rectificado y acento azul petróleo), con piezas nuevas en `fresadora/piezas.mjs`. Validado con `node ver-maquina.mjs fresadora/modelo.glb`: **CUMPLE** (`102.272` triángulos, `56` mallas, `18` materiales, `3.350 kB`).

## Medidas del contrato (`fresadora/ficha.json`)
- Unidades: mm, `+Z` arriba, frente en `-Y`, altura de apoyo de pieza en `z = 250`.
- `base` en `(0, 0, 0)`: `x ∈ [-418.4, 365.5]`, `y ∈ [-355.6, 352.0]`, `z ∈ [0, 430.3]`.
- `vise` en `(0, 0, 250)`: `x ∈ [-87.0, 87.0]`, `y ∈ [-146.0, 134.0]`, `z ∈ [-75.0, 0.0]`.
- `jaw` en `(0, 0, 250)`: `x ∈ [-62.0, 62.0]`, `y ∈ [0.0, 43.8]`, `z ∈ [-14.9, 17.8]`.
- `gantry` en `(0, 0, 250)`: `x ∈ [-317.5, 382.0]`, `y ∈ [59.0, 227.0]`, `z ∈ [-86.0, 392.5]`.
- `saddle` en `(0, 0, 250)`: `x ∈ [-61.5, 61.5]`, `y ∈ [66.0, 139.5]`, `z ∈ [138.0, 484.0]`.
- `spindle` en `(0, 0, 250)`: `x ∈ [-62.9, 62.9]`, `y ∈ [-44.0, 96.7]`, `z ∈ [24.1, 313.1]`.
- `holder` en `(0, 0, 250)`: `x ∈ [-23.2, 23.2]`, `y ∈ [-22.8, 22.8]`, `z ∈ [0.0, 42.0]`.

## Medidas estimadas (no especificadas en `ficha.json`)
- Mesa fija de ranuras en T: `410 × 330 × 34 mm`, cima en `z = 175`, `5` ranuras en T longitudinales a paso `64 mm` (garganta `10.5 mm`, cavidad `19 mm`).
- Guías lineales y husillos Y (duales): raíles HGR en `x = ±278` (base en `z = 192`, altura `20 mm`, cima en `z = 212`), recorrido `y ∈ [-158, 326]`; husillos de bolas duales en `x = ±232, z = 186`, servomotores delanteros en `y = -184..-248`.
- Pórtico (`gantry`): luz interior entre columnas `496 mm` (`x = ±248..±308`), viga puente de fundición nervada con celosía diagonal trasera (`yLocal = 144..208`, `zWorld = 388..576`), librando la pieza máxima de `140 × 140 × 100 mm` (`zWorld = 350`) con `38 mm` de holgura bajo puente y carro.
- Guías y husillo X: dos raíles HGR en la cara frontal del puente (`yLocal = 144`, `zWorld = 420` y `544`, `x ∈ [-242, 242]`), husillo en `zWorld = 482`, servomotor derecho con campana adaptadora.
- Carro X (`saddle`) y eje Z: dos guías verticales HGR en `xLocal = ±38`, `zWorld ∈ [390, 646]` (`256 mm` para mantener los 4 patines Z del cabezal 100 % apoyados en todo el recorrido `z ∈ [62, 220]`), servomotor Z vertical superior en `yLocal = 100`.
- Mordaza autocentrante (`vise` + `jaw`): bancada de fundición + guías rectificadas (`zLocal = -75..0`), 4 bridas alineadas a las ranuras en T (`y = ±64`), husillo trapecial interior visible con hexágono frontal de accionamiento; mordaza móvil de `124 × 44 × 17.8 mm` con placa estriada en `y = 0`, avellanados Allen y lengüeta guía inferior.
- Cabezal y portaherramientas (`spindle` + `holder`): nariz BT30 en `zLocal = 29.2`, dos mangueras articuladas Loc-Line con boquillas de latón, portaherramientas BT30 + pinza ER25 con tuerca almenada y 6 ranuras de expansión en la cara inferior (`z = 0`).
- Pedestal y panel: patas niveladoras de `z = 0` a `22 mm`, armario bicolor con bandeja perimetral baja (`z = 95..124`) y panel de control CNC en brazo articulado en la esquina delantera izquierda (pantalla gráfica abstracta sin texto, teclado `3 × 3`, rueda MPG y seta de emergencia).

## Qué quedó flojo (crítica sincera)
1. **Cadenas portacables estáticas respecto al movimiento real**: la cadena X plegada superior pertenece a `gantry` y la Y inferior pertenece a `base`; al no poder deformarse dinámicamente en un GLB rígido, el extremo superior de la cadena X no sigue fisicamente al carro `saddle` en los extremos de carrera (`pose 1`, `x = -150`) y el brazo derecho `yDragFoot` solo se alinea sobre la canaleta Y sin enlazarse a un tramo superior móvil.
2. **Mangueras de refrigerante y cable umbilical fijos**: las dos Loc-Line están muy bien encuadradas en `pose 0`, aunque en `pose 2`/`pose 4` son rígidas con el cabezal y su distancia a la punta depende de la longitud de herramienta elegida por el programa.
3. **Encuadre de `pose 2` en `vistas.jpg`**: con el cabezal subido al máximo (`z = 220`), la parte superior del motor del husillo y del servo Z queda ligeramente recortada por la cámara fija de `ficha.json`.
4. **Sin fuelles ni cubiertas telescópicas**: se han dejado guías y husillos a la vista deliberadamente para mejorar la legibilidad didáctica y estética de producto; en un entorno industrial real llevarían protecciones contra viruta.
5. **Sin texturas de grabado/dial**: se evitó cualquier texto, escala numérica o logotipo según el encargo.
