# gas-mq2

Módulo detector de gas combustible y humo MQ-2 (`32 × 20 × 1,6 mm`, altura total `22 mm`) con cápsula fenólica y malla metálica calada antiexplosión, potenciómetro trimmer azul, 2 LED (`led_pwr`, `led_do`), comparador `LM393` en el dorso, 4 taladros de esquina Ø2,4 mm (`tornillo_1..tornillo_4`) y cabecera acodada de 4 pines (`VCC`, `GND`, `DO`, `AO`).

## Verificación del modelo
- `node modelos/ver-componente.mjs modelos/componentes/gas-mq2/modelo.glb`: **CUMPLE** (tras 3 vueltas).
- Presupuesto: `9 630` triángulos, `12` mallas, `401 kB` (límite: `30 000` tris, `12` mallas, `900 kB`).
- Sin marcas ni logotipos comerciales; referencias técnicas (`MQ-2`, `GAS SENSOR`, `LM393`, `PWR`, `DO`, `VCC`, `GND`, `DO`, `AO`).

## Vueltas y correcciones
1. **Vuelta 1**: `15` mallas (3 sobre el tope de 12); la resistencia derecha tocaba el rótulo `VCC`; la cavidad oscura interior tenía margen justo contra el aro cromado.
2. **Vuelta 2**: se unificaron `grilleMetal`→`aluminumCap`, `darkPlastic`→`icBlack` y `pcbTrace`→`pcbMask` conservando `bakelite` y `potBlue` (`12` mallas exactas); se movieron LED y resistencia `DO` a la izquierda para despejar `VCC`; se redujo el radio de la cavidad interior a `6,45 mm`.
3. **Vuelta 3**: verificación visual final sin artefactos, solapes ni recortes en ambas caras (frente y dorso con `LM393`).

## Medidas oficiales vs estimadas
- **Con fuente**: módulo `~32 × 20 × 22 mm`, paso de pines `2,54 mm` (HandsOn / Hanwei MQ-2), comparador `LM393` SOIC-8 (Texas Instruments).
- **Estimadas (`assumed`)**: ubicación de los 4 taladros Ø2,4 mm, reparto exacto de SMD en el dorso y trama simplificada de la malla metálica lateral/superior.

## Electrónica
- **Fuentes**: cápsula Hanwei MQ-2 (`https://www.pololu.com/file/0J309/MQ2.pdf`), módulo HandsOn (`(dirección inexistente, sin verificar)`) y `LM393` TI (`https://www.ti.com/lit/ds/symlink/lm393.pdf`).
- **Alimentación (`VCC`)**: `5,0 V ± 0,2 V DC` (el calentador interno requiere `5 V` estables; **no funciona bien a `3,3 V`**).
- **Calentador**: `R_H = 31 Ω ± 3 Ω`, consumo `≤ 900 mW` (`~150–180 mA`). Requiere precalentamiento (`24 h` inicial de envejecimiento según hoja, `~10–20 min` en cada encendido para estabilizar).
- **Gases y rango**: GLP, propano, metano, hidrógeno, butano, alcohol y humo (`300–10 000 ppm` para gases combustibles).
- **Salidas**:
  - `AO`: tensión analógica proporcional a la concentración de gas (`0–5 V`, sube con gas/humo).
  - `DO`: salida digital TTL desde comparador `LM393` (umbral ajustable con el potenciómetro).
- **Pines (cabecera de 4 pines hacia `+X`, arriba a abajo vista frontal)**:
  1. `VCC` — `+5 V DC`.
  2. `GND` — Masa (`0 V`).
  3. `DO` — Salida digital.
  4. `AO` — Salida analógica.

## Lo más flojo que queda
- La malla cilíndrica usa varillas y aros en lugar de tejido trenzado real; la base no lleva serigrafía troquelada.
