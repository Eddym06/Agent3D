# Estructuras y reglas exactas de `ver.mjs`

## 1. Sistema de coordenadas y presupuesto
- **Unidades**: `1 unidad = 1 mm`. Sin conversión a metros ni giro a Y-arriba.
- **Ejes**: `+X` derecha, `+Z` arriba, frente hacia `-Y` (`+Y` es la parte trasera).
- **Nodos raíz obligatorios** (hijos directos de la escena, rotación `(0,0,0)`, escala `(1,1,1)`):
  - `base` en `(0, 0, 0)`: `min.z >= -0.05`.
  - `plate` en `(0, 0, F)`: cubre `[-BW/2, +BW/2] × [-BD/2, +BD/2]`; ningún vértice dentro de `|x| < BW/2 && |y| < BD/2` puede superar `z = +0.05`.
  - `beam` en `(0, 0, F)`: `min.z >= barra` (en `i3` además queda detrás de la boquilla).
  - `head` en `(0, 0, F)`: `|min.z| <= 0.05` (punta de boquilla en `(0,0,0)`); ningún vértice con `z < boquilla - 0.06` puede tener `hypot(x, y) > 6`.
- **Límites duros**: `triangulos <= 150000`, `mallas <= 60`, tamaño `<= 6000 kB`.

## 2. Cinemática y colisiones según `ficha.json`
Sea `[BW, BD, BH] = ficha.cama`, `hx = BW / 2`, `hy = BD / 2`, `F = plate.position.z`, `P = bbox(plate)`, `h = bbox(head)`.

### Estructura `i3` (cama móvil en Y, pórtico móvil en Z)
- **Movimiento en `ver.mjs`**:
  - `plate.position.y = -y` (`y ∈ [-hy, +hy]`)
  - `head.position.set(x, 0, F + z)` (`x ∈ [-hx, +hx]`, `z ∈ [0, BH]`)
  - `beam.position.z = F + z`
- **Choque `plate` vs `base` comprobado**: ningún vértice `v` de `base` puede caer en:
  - `v.z ∈ (F + P.min.z + 0.5, F + 30)`
  - `v.x ∈ (P.min.x, P.max.x)`
  - `v.y ∈ (P.min.y - hy, P.max.y + hy)`
  - *Regla de diseño*: bajo `|x| < |P.min.x|`, el chasis y guías Y de `base` deben quedar `<= F + P.min.z`. Columnas, alas laterales y pantalla deben ir fuera de `P.min.x .. P.max.x`.
- **Choque `head` vs `base` comprobado**: ningún vértice `v` de `base` puede caer en:
  - `v.z ∈ (F + 5, F + BH + h.max.z)`
  - `v.x ∈ (h.min.x - hx, h.max.x + hx)`
  - `v.y ∈ (h.min.y, h.max.y)`
  - *Regla de diseño*: columnas y travesaño superior van detrás de `head` (`v.y > h.max.y`) y/o fuera de `±(hx + |h.max.x|)`. Además, vigila a mano que `beam` en `z = BH` (`F + BH + beam.max.z`) no atraviese el travesaño superior.

### Estructura `corexy` (cama móvil en Z, puente en Y, cabezal en X e Y)
- **Posición de guardado**: `plate`, `beam` y `head` se guardan todos en `(0, 0, F)`, donde **`F` es la altura de la cama arriba del todo** (en `z_print = 0`, cuando la cama casi toca la boquilla).
- **Movimiento en `ver.mjs`**:
  - `plate.position.z = F - z` (`z ∈ [0, BH]`, la cama **baja** desde `F` hasta `F - BH`)
  - `head.position.set(x, y, F)` (`x ∈ [-hx, +hx]`, `y ∈ [-hy, +hy]`)
  - `beam.position.y = y` (`y ∈ [-hy, +hy]`, la barra corre adelante y atrás)
- **Choque `plate` vs `base` comprobado**: `ver.mjs` compara **cada vértice** de `base` contra la **caja envolvente (AABB) completa** de `plate` (`[P.min.x, P.max.x] × [P.min.y, P.max.y]`):
  - `v.z ∈ (F + P.min.z + 0.5 - BH, F)`
  - `v.x ∈ (P.min.x, P.max.x)`
  - `v.y ∈ (P.min.y, P.max.y)`
  - *Regla de diseño*: el hueco vertical bajo la cama debe quedar libre hasta el suelo de la cámara (`z <= F - BH + P.min.z`), y `F` debe ser suficientemente alto para que `F - BH + P.min.z >= suelo_interior` (normalmente `F >= BH + |P.min.z| + altura_base_inferior`, p. ej. `F ≈ 300..330 mm` para `BH = 256`). Además, **los husillos y varillas Z de `base` van por fuera** de la caja completa de `plate` (incluyendo sus brazos en voladizo): no basta con esquivar un brazo puntual porque se comprueba todo el rectángulo.
- **Choque `head` vs `base` comprobado**: `ver.mjs` compara **cada vértice** de `base` contra la **caja barrida completa** de `head`:
  - `v.z ∈ (F + 5, F + h.max.z)`
  - `v.x ∈ (h.min.x - hx, h.max.x + hx)`
  - `v.y ∈ (h.min.y - hy, h.max.y + hy)`
  - *Regla de diseño*: el volumen superior donde barre `head` en X e Y (a altura `F + 5 .. F + h.max.z`) debe quedar completamente despejado de marcos, columnas, filtros, husillos y paredes de `base` (los husillos Z y sus varillas también van por fuera de esta caja barrida).
- **Choque `beam` vs `base` (NO lo comprueba `ver.mjs`)**: en los extremos `Y = -hy` y `Y = +hy`, verifica que casquillos de rodamiento, bloques laterales, tornillos y poleas de `beam` no atraviesen los soportes delanteros/traseros, poleas fijas, correas cruzadas ni motores NEMA de `base`.
- **Impresoras CoreXY cerradas**:
  - La puerta frontal y la tapa superior deben permitir ver nítidamente el interior, la cama y la boquilla desde delante y desde `15°..35°` arriba: usa `MATS.glassClear` (`color: 0xe6e8ea`, `transparent: true, opacity: 0.12, depthWrite: false`) en paneles finos sin solapes, o modela la puerta/tapa abiertas.
  - Asegúrate de que el marco superior frontal de `base` y el borde superior de la puerta no tapen la vista del cabezal ni la boquilla en `detalle.jpg`.

## 3. Cámara de `detalle.jpg` y visibilidad de la boquilla
- **Cámara exacta de `detalle.jpg` en `ver.mjs`**: en la pose `(20, 10, 40)` (escalada por `cama / 256`), la toma izquierda apunta al **centro del cabezal** `t = [o.x, o.y, o.z + 35]` desde `p = [o.x + 170, o.y - 300, o.z + 90]` (`fov = 30°`). Es decir, mira desde ~`29.5°` a la derecha del frente y con una elevación de **~`15°`** respecto a la punta de la boquilla (`atan2(90, hypot(170, 300)) ≈ 14.6°`, ~`9.1°` respecto al centro del cabezal).
- **Visibilidad desde delante y desde `35°` arriba**: un rayo desde `(0, 0, 0)` hacia delante-arriba a `35°` tiene pendiente `z = (-y) · tan(35°) ≈ 0.700 · (-y)`.
  - Toda pieza delante de la boquilla (`y < 0`) dentro del ancho central debe respetar `z > 0.70 · (-y) + margen`.
  - Mantén los conductos de aire flanqueando los lados (`±X`), dejando el frente central despejado para ver la boquilla, el calcetín de silicona y el bloque/disipador.
  - En `corexy` cerrada, recuerda también el ángulo rasante de **~`15°`** de `detalle.jpg`: una fascia frontal muy baja o un marco grueso arriba de la puerta corta la tapa del cabezal o la tira LED.
