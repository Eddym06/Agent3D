# Notas del modelo — Bambu Lab A1 mini (`bambu-a1-mini`)

Modelo procedural en milímetros (`+Z` arriba, `+X` derecha, frente `-Y`), estructura `i3` de **una sola columna Z a la derecha (`+X`)** y brazo del eje X en voladizo hacia la izquierda (`-X`). Sin texturas ni mallas descargadas, sin marcas ni texto.

## 1. Medidas reales usadas (de `ficha.json`)
- `estructura`: `"i3"`
- `cama`: `180 × 180 × 180 mm` (zona útil `[-90, +90] × [-90, +90]`, recorrido Z `0..180 mm`).
- `boquilla`: `4.76 mm` libres bajo el cabezal (en `z < 4.70` solo existe la boquilla, `r <= 3.25 <= 6 mm`).
- `barra`: `25 mm` altura mínima de `beam` sobre la punta de la boquilla (`beam.min.z = 26.6 mm`).
- `exterior` objetivo: `347 × 315 × 365 mm`. Resultante con cama centrada: **`340.4 × 322.0 × 365.0 mm`** (`X ∈ [-162.0, 178.4]`, `Y ∈ [-162.0, 160.0]`, `Z ∈ [0, 365.0]`).

## 2. Medidas estimadas (no presentes en `ficha.json`)
- Altura de la cara superior de la cama sobre el suelo: **`F = 78.0 mm`**.
- Patas antivibración: `5.5 mm`; tapa superior de la base bajo la cama: `46.5 mm`; tope barras Y + tornillos: `52.8 mm`.
- Espesor total de cama + carro Y: `plateMinZ = -24.0 mm` (fondo en mundo `z = 54.0 mm`).
- Chapa PEI física: `186 × 186 mm` + lengüeta frontal `13.0 mm` + pestaña trasera limpieza `8.5 mm` (bucle de cable trasero hasta `y = +115 mm`).
- Columna Z única (`+X`): `x ∈ [130, 172]` (`42 mm` ancho), `y ∈ [14, 84]` (`70 mm` fondo), `z ∈ [44.5, 365.0]`.
- Guía lineal vertical Z en cara `-X` de la columna: `x ∈ [127.6, 129.8]`; placa del carro Z en `beam`: `x ∈ [120.5, 126.2]`.
- Pantalla táctil frontal derecha: `58 × 42 × 7.2 mm`, inclinada `-32°` respecto a la vertical, centrada en `(136, -124.5, 55.0)`.
- Brazo X en voladizo: barra estructural `x ∈ [-128, +121]`, guía MGN12 de `228 mm`, purge wiper lateral izquierdo hasta `x = -162`, cámara frontal derecha en `y ∈ [1.2, 12.0]`, motor X compacto en la trasera de la raíz (`x ∈ [92, 122]`).
- Cabezal: envolvente `[-28.9, +28.5] × [-27.7, +21.85] × [0, 84.35] mm`.

## 3. Verificación técnica y numérica de colisiones
Validación automática `node ver.mjs bambu-a1-mini/modelo.glb`: **`CUMPLE`**
- Triángulos: **`59 866`** (`<= 150 000`)
- Mallas: **`36`** (`<= 60`)
- Materiales: **`14`**
- Peso GLB: **`2 971 kB`** (`<= 6 000 kB`)

Comprobación propia de intersección triángulo-triángulo exacta sobre el GLB exportado (`0` intersecciones en todo el recorrido):
- **`beam` vs `base`** (`z = 0, 30, 60, 90, 120, 150, 180`): **`0` choques**.
  - Holgura horizontal carro Z → tornillos guía Z (`X`): **`+0.87 mm`** (`127.07 - 126.20`).
  - Holgura vertical techo brazo X en `z = 180` → base capitel superior (`Z`): **`+11.75 mm`** (`343.65 - 331.90`).
  - Holgura vertical base brazo X en `z = 0` → ala derecha: **`+40.39 mm`**; → pantalla: **`+29.18 mm`**.
- **`plate` vs `base`** (`y = -90, -45, 0, 45, 90`): **`0` choques** (holgura vertical **`+1.20 mm`**, `54.00 - 52.80`).
- **`head` vs `base`** (`(±90, 0), (±90, 180), (0, 0), (0, 180)`): **`0` choques** (holgura lateral a columna en `x = +90`: **`+11.03 mm`**).
- **`head` vs `beam`** (`x = -90, -45, 0, 45, 90`): **`0` choques** (patín trasero en `y = 21.85` frente a cabezas Allen MGN12 en `y = 22.17`, holgura **`+0.32 mm`**).
- **`beam` vs `plate`** (`z = 0`, `y = -90, 0, 90`): **`0` choques** (separación de caja **`26.58 mm`**).
- Visibilidad de la boquilla a `35°` delante-arriba: **`0` vértices bloqueando** el cono central frontal.

## 4. Qué quedó flojo o simplificado
- **Sin tubo PTFE dinámico ni bobina externa montada**: se incluye el hub 4-en-1 con boquillas huecas y el soporte lateral derecho de montaje, pero no se modeló el tubo PTFE móvil ni un portabobinas largo para no salirse de la envolvente ni generar arcos flotantes/estáticos incoherentes en poses extremas.
- **Unión trasera de la columna al carro Z**: el carro Z se mantiene deliberadamente `0.87 mm` separado de la cara frontal de los tornillos de la guía Z para garantizar cero intersección numérica; en zoom extremo rasante se aprecia esa fina rendija técnica.
- **Semicaras de la barra X y purge wiper**: la transición entre el voladizo y el brazo del purge wiper es sobria y funcional; en la A1 mini real presenta un carenado más orgánico y un deflector flexible más fino.
- **Caras traseras e inferiores simplificadas**: la electrónica interna, el husillo oculto de la columna Z y el motor Y interno no se detallan detrás de los paneles cerrados.

## 5. Vueltas realizadas
1. **Vuelta 1**: diseño completo en voladizo; `ver.mjs` marcó `CUMPLE` (57 742 tri), pero la inspección visual detectó la pantalla inclinada al revés (`rotateX` positivo) y Z-fighting en la tapa circular superior de la columna Z; el test numérico detectó solapes de `0.28 mm` (`beam` vs tornillos guía Z) y `0.25 mm` (`head` vs bisel MGN12).
2. **Vuelta 2**: pantalla invertida a `-32°` mirando hacia delante-arriba, tapa superior escalonada sin Z-fighting, holgura de `0.87 mm` en guía Z, taladros oscuros en los 4 racores del hub y marco en nariz frontal Y; la inspección detectó Z-fighting en el rebaje frontal Y (por expansión de `bevelSize = 2.2` en `upperBody`) y un roce de `0.03 mm` entre patín de `head` y casquillos Allen de `beam`.
3. **Vuelta 3**: nariz frontal adelantada fuera del bisel de la base, altura total ajustada exactamente a `365.0 mm` y patín de `head` retrasado a `y = 21.85`; **`CUMPLE`**, cero Z-fighting visual y **`0` intersecciones** en todas las pruebas numéricas.
