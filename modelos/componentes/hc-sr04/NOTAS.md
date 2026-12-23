# HC-SR04 — Notas del modelo

Modelo procedural en `componentes/hc-sr04/modelo.glb`, generado desde `componentes/hc-sr04/modelo.mjs` reutilizando `.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs` (sin descargas, sin marcas ni logotipos comerciales).

## Resultado de verificación
`node ver-componente.mjs componentes/hc-sr04/modelo.glb` → **CUMPLE**
- Triángulos: **17 684** (límite 30 000)
- Mallas: **12** (límite 12, una por material)
- Tamaño: **815 kB** (límite 1 500 kB)
- Caja envolvente: `[-22.50, -16.00, -2.54]` a `[22.50, 10.00, 13.60]` mm (dentro de los límites de `ficha.json`)
- Nodos y marcas: `body` en `(0, 0, 0)`, `pin_VCC/TRIG/ECHO/GND` en `y = -16, z = -1.27`, `emisor` en `(-13, 0, 13.6)`, `receptor` en `(13, 0, 13.6)`.

## Medidas reales usadas (`ficha.json` y hojas de datos estándar)
- Placa FR-4 con máscara azul: `45 × 20 × 1.6 mm` (fuente: ElecFreaks).
- Cápsulas ultrasónicas: diámetro `16 mm`, separadas `26 mm` entre centros (`x = ±13, y = 0`).
- Tira de 4 pines acodados: paso `2.54 mm`, sección cuadrada `0.64 mm`, centro horizontal en `z = -1.27 mm`, punta en `y = -16 mm`.
- Cristal HC-49S: separación entre patas `4.88 mm`, altura baja estándar (`~3.6 mm`).
- Circuito integrado SOIC (paso `1.27 mm`, ancho de cuerpo `3.9 mm`, envergadura pata a pata `6.0 mm`).

## Medidas estimadas (no detalladas en `ficha.json`)
- **Alto de cápsulas**: `12.0 mm` sobre la cara frontal (`z = 1.6` a `z = 13.6`), alineado exactamente con `marcas.emisor/receptor`. Perfil con ligera conicidad de vaso y reborde enrollado.
- **Rejilla y cono interior**: rejilla metálica en dos capas ortogonales (`paso 0.90 mm`, alambre `0.18 × 0.12 mm`) hundida `0.88 mm` bajo el labio; cono piezoeléctrico interior en aluminio/champán con anillo central y cavidad oscura.
- **Agujeros de montaje**: 4 taladros metalizados en `(±20.4, ±7.9)` con radio interior `0.9 mm` y pad anular `r = 1.48 mm` (`0.62 mm` al canto de placa, `1.34 mm` a las cápsulas).
- **Sitio y bloque del cabezal**: taladros de pines en `y = -8.2`; carcasa plástica negra (`10.16 × 2.54 × 2.54 mm`) apoyada en la cara trasera `z = 0` desde `y = -10.55` hasta `-8.01`.
- **Cristal de cuarzo**: ubicado de pie en `(0, 6.45)`, reborde `10.85 × 4.65 mm`, holgura mínima `0.63 mm` respecto a las cápsulas y `1.22 mm` al borde superior.
- **Electrónica trasera** (disposición inspirada en HC-SR04 clásico, 0 solapes medidos entre las 32 huellas):
  - `U1` (SOIC-16, etapa emisora) en `(-13, 0)`, `U2` (SOIC-8, control) en `(0, 0)`, `U3` (SOIC-14, etapa receptora) en `(13, 0)`.
  - `Q1` (SOT-23) en `(-6.4, 6.2)`.
  - 12 resistencias SMD (`0603`/`0805`), 9 condensadores MLCC (`0805`), 13 vías, pistas a `45°` y 6 meniscos de soldadura (4 de cápsulas en `(±13, ±5)` y 2 de cristal en `(±2.44, 6.45)`).

## Serigrafía funcional
- Frente: `T` junto al emisor (`-X`), `R` junto al receptor (`+X`), `VCC`/`TRIG`/`ECHO`/`GND` verticales sobre sus pines, marco perimetral y aros de cápsula/cristal.
- Dorso: `VCC`/`TRIG`/`ECHO`/`GND` espejados para lectura directa al voltear, y designadores funcionales `U1`, `U2`, `U3`, `Q1`. Sin marcas ni nombres comerciales.

## Qué quedó flojo o mejorable
- La rejilla metálica usa dos capas de barras rectas escalonadas (en lugar de alambre ondulado continuo) para mantener bajo el conteo de triángulos (`720 tris` por cápsula); de cerca se nota ligeramente que los cruces no suben y bajan alternadamente.
- Los valores de los componentes SMD (códigos `103`, `472`...) no llevan texto impreso en su cara superior porque se perderían fuera de macro extremo y elevarían demasiado los triángulos/mallas.
- En el canto de la placa, los 4 taladros usan pared cilíndrica metalizada de 14 lados sin chaflán; correcto a un palmo, algo geométrico en zoom extremo.
