# Prusa MK4S — Notas del modelo (`prusa-mk4s/modelo.glb`)

## 1. Medidas reales usadas (de `prusa-mk4s/ficha.json`)
- **Estructura**: `i3` (cama móvil en Y, pórtico móvil en Z, cabezal en X/Z).
- **Zona imprimible (`cama`)**: `250 × 210 × 220 mm` (`hx = 125`, `hy = 105`, `BH = 220`).
- **Altura mínima de `beam` sobre la boquilla (`barra`)**: `14 mm` (el modelo deja `beam.min.z = 16.0 mm`).
- **Boquilla libre (`boquilla`)**: `4 mm` (marcado como estimado en `ficha.json`; único elemento bajo `z = 4.0 mm`, `r <= 3.4 mm`).
- **Rasgos del encargo**: marco vertical de chapa plana anodizada, varillas lisas en Z (y husillos T8), piezas negras con acentos naranjas, pantalla delantera inclinada con mando giratorio y bobina superior. Sin marcas, logotipos ni texto.

## 2. Medidas estimadas y decisiones de diseño
- **Altura de cama sobre el suelo (`F`)**: `76.0 mm` (no figura en `ficha.json`). Permite perfiles 3030 sobre patas de `10 mm`, varillas Y Ø10 en `z = 45.7 mm`, módulo xLCD hasta `z = 50.2 mm` y fondo del carro `plate` en `z_local = -25.0 mm` (`z_mundo = 51.0 mm`).
- **Envolvente estática resultante** (frente a `exterior: [500, 550, 400]` estimado en `ficha.json`):
  - `base`: `X [-207.8, +207.8]` (`415.6 mm`), `Y [-241.2, +220.0]` (`461.2 mm`), `Z [0, 560.7 mm]` (arco vertical en **`z = 402.0 mm`**, el resto es portabobinas y bobina `Ø152 mm`).
  - `beam`: `X [-236.3, +210.3]` (`446.6 mm`, incluye motor NEMA 17 X a la izquierda y horquilla tensora a la derecha), `Y [4.0, 46.0]`, `Z_local [16.0, 72.1]`.
  - `plate`: `X [-127.3, +127.3]`, `Y [-116.5, +120.0]`, `Z_local [-25.0, 0.0]`.
  - `head`: `X [-32.0, +32.0]`, `Y [-26.0, +38.8]`, `Z_local [0.0, 97.35]`.
- **Varillas y husillos**: Ø10 mm en X (`y = 31`, `z = 22 / 61`), Y (`x = ±76`, `z = 45.7`) y Z (`x = ±168`, `y = 31`); husillos T8 en `x = ±187`, `y = 31`.
- **Bobina y portabobinas**: bobina compacta `Ø152 mm × 56 mm` (algo menor que una bobina real de 1 kg de ~`200 mm` para equilibrar silueta sobre el arco). Eje en `y = 109`, `z = 484` (fondo en `z = 408`).
- **Fuente (PSU) y caja electrónica (xBuddy)**: estimadas en la trasera del arco, fuera del paso de la cama (`|x| >= 152`).

## 3. Verificación numérica de colisiones e interferencias
Validado con `node ver.mjs prusa-mk4s/modelo.glb` (**`CUMPLE`**, `79 286` triángulos, `36` mallas, `18` materiales, `3 802 kB`) y comprobación triángulo-triángulo exacta sobre el GLB exportado:
- `base` vs `plate` (`y ∈ [-105, +105]`): **0 intersecciones** (tope varillas Y `50.7` vs fondo `plate` `51.0`, holgura `0.3 mm`; umbral `ver.mjs` `51.5`).
- `base` vs `beam` (`z ∈ [0, 220]`): **0 intersecciones** (agujeros de X-ends compensan `bevelSize` con `>= +0.45 mm` radial sobre varillas Z y husillos T8; horquilla/polea derecha en `x = 199.8` libra el husillo T8 en `191.0` por `2.2 mm`; tope `beam` a `z = 220` en `368.1` vs `zTopBracket` en `372.0`, holgura `3.9 mm`; motor X en `y = 46.0` vs arco en `y = 48.0`, holgura `2.0 mm`).
- `base` vs `head` (`x ∈ [-125, +125]`, `z ∈ [0, 220]`): **0 intersecciones** (`head` barrido `±157` vs X-ends `±160` y varillas Z `±163`; `head.max.y = 38.8` vs arco `48.0`, holgura `9.2 mm`; tope `head` a `z = 220` en `393.35` vs bobina `408.0`, holgura `14.65 mm`).
- `beam` vs `head` (`x ∈ [-125, +125]`): **0 intersecciones** (casquillos huecos del carro X compensan `bevelSize` con `+0.45 mm` radial sobre varillas X).
- **Boquilla (`z < 3.94`, `r > 6`)**: `0` vértices. Visibilidad a `35°`: despejada (solo `6` vértices tangentes del calcetín negro en `z = 5.2, rayZ = 5.2`).

## 4. Qué quedó flojo o simplificado
- **Cables móviles**: como los nodos del GLB son rígidos y no se deforman al mover `head` y `plate`, no se modela la funda umbilical larga desde el cabezal hasta la caja xBuddy ni el lazo flexible de la cama; se sustituyen por botas/remates cortos anclados sin cabos sueltos.
- **Correa X**: los dos ramales horizontales terminan dentro de las ranuras de los X-ends (`±160`) sin rodear visiblemente el interior de la polea tensora exterior (`x = 199.8`).
- **Hueco visual en el eje Y**: entre la parte superior de las varillas Y (`z = 50.7`) y la cara inferior plana de los bloques del carro (`z = 51.0`) queda una luz técnica de `0.3 mm` impuesta por la comprobación AABB de `ver.mjs`.
