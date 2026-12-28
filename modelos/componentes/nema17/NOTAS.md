# Motor paso a paso bipolar NEMA 17 de 40 mm (`nema17`)

## Verificación
- Comando: `node modelos/ver-componente.mjs modelos/componentes/nema17/modelo.glb` → **CUMPLE**
- Triángulos: **2 860** (límite 30 000)
- Mallas: **8** (límite 12)
- Tamaño: **153 kB** (límite 900 kB)
- Caja (`mm`): `x [-21.27, 21.27]`, `y [-25.95, 21.27]`, `z [-0.46, 64.0]`
- Vueltas realizadas: **3**

### Evolución por vuelta
1. **Vuelta 1** (2 764 tris, 8 mallas, 146 kB): cuerpo sándwich 42,3 × 42,3 × 40,0 mm (dos tapas de aluminio + estator negro), 4 taladros M3 reales a 31 mm, resalte Ø22 mm, eje en D Ø5 mm giratorio 360° en nodo `eje` y conector JST-PH 6 pines con 4 contactos latón. Defectos: tornillos Phillips traseros ocultos dentro de la tapa inferior, sombreado suave en "embudo" sobre la arista del resalte frontal y ausencia de rodamiento trasero visible.
2. **Vuelta 2** (2 964 tris, 8 mallas, 165 kB): 4 cabezas Allen con rebaje hexagonal y aro del rodamiento trasero visibles en la cara inferior, 2 nervios guía de polarización en la boca del JST-PH y arista viva en el resalte frontal. Defecto: `toNonIndexed()` dejó facetada la pared cilíndrica del resalte.
3. **Vuelta 3** (2 860 tris, 8 mallas, 153 kB): resalte frontal recompuesto con pared cilíndrica lisa de 48 segmentos + cara superior plana + sello oscuro y pista interior del rodamiento con holgura real (`> 0,15 mm`) respecto al eje en D giratorio.

## Medidas oficiales vs estimadas
- **Oficiales / estándar NEMA 17 (17HS4401)**:
  - Brida frontal: `42,3 × 42,3 mm`, longitud de cuerpo `40,0 mm`.
  - Distancia entre taladros M3: `31,0 × 31,0 mm`.
  - Resalte centrador frontal: `Ø22,0 × 2,0 mm`.
  - Eje de salida: `Ø5,0 mm` con plano en D (`4,5 mm` entre cara plana y opuesta), longitud `24,0 mm` desde la cara frontal (`z = 40` a `64 mm`).
- **Estimadas (`assumed`)**:
  - Chaflán de las 4 esquinas (`5,0 mm`), profundidad de taladros M3 ciegos y geometría del conector JST-PH 6 pines trasero.
  - Orden típico de pines en JST-PH 6 pines / 4 hilos (`A+, B+, A-, B-` en posiciones 1, 3, 4, 6); algunos fabricantes cruzan los pines 3 y 4 o invierten el sentido de giro. **Comprobar siempre continuidad con multímetro antes de conectar.**

## Serigrafía y marcas
- **Lateral `+X` del estator negro**: `NEMA 17`, `1.8 DEG 1.7A`.
- Sin marcas comerciales ni logotipos.
- Nodo móvil: `eje` (pivote en `[0, 0, 42.0]`, gira sobre `[0, 0, 1]` de `0°` a `360°` sin colisiones).
- Nodos de marca: `tornillo_1..4` en `[±15.5, ±15.5, 40.0]`.

## Electrónica
- **Tipo**: motor paso a paso híbrido **bipolar** de 2 fases (4 hilos).
- **Ángulo de paso**: **`1,8°`** (**`200` pasos/vuelta** en paso completo; `400` en medio paso; `3 200` en 1/16 micropaso).
- **Corriente nominal por fase**: **`1,7 A`** (`1,5 A` en variantes equivalentes).
- **Resistencia por fase**: **`1,5 Ω ± 10 %`** (hoja típica 17HS4401).
- **Inductancia por fase**: **`2,8 mH ± 20 %`**.
- **Par de retención (holding torque)**: **`≥ 40 N·cm`** (`0,40 N·m` / `56 oz·in`).
- **Tensión de trabajo**: diseñado para driver de corriente constante (chopper tipo A4988 / DRV8825 / TMC2209) alimentado típicamente a **`12 V – 24 V DC`**.
- **Peso**: ~`280 g`.
- **Pines** (conector JST-PH de 6 vías, paso `2,0 mm`, vistos de frente en `-Y`, pines 2 y 5 vacíos):
  1. `A+` (`-5.0, -25.8, 4.2`): bobina A positivo (negro típico).
  2. `B+` (`-1.0, -25.8, 4.2`): bobina B positivo (azul/verde típico según fabricante).
  3. `A-` (`1.0, -25.8, 4.2`): bobina A negativo (verde/rojo típico según fabricante).
  4. `B-` (`5.0, -25.8, 4.2`): bobina B negativo (rojo/azul típico según fabricante).
- **Fuentes**:
  - HandsOn Tech NEMA 17 PDF: `(dirección inexistente, sin verificar)`
  - GrabCAD 17HS4401 CAD: `https://grabcad.com/library/nema-17-17hs4401-stepper-motor-1`

## Lo más flojo que queda
- El núcleo negro del estator es liso, sin rayado fino individual de las ~60 chapas apiladas.
- No incluye cable arnés JST-PH enchufado ni tuerca/polea en el eje.
