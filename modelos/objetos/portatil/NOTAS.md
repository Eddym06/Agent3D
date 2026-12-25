# Portátil moderno de 14 pulgadas — Notas

## Medidas y resultado (`ver-componente.mjs`)
- **Base**: 312 × 221 × 11 mm (cuerpo de aluminio sobre patas de goma de 1,4 mm que apoyan en `z = 0`).
- **Tapa**: 312 × 216 × 4,5 mm (total cerrado 15,5 mm), abierta a 112° sobre bisagra cilíndrica en `+Y`.
- **Pantalla visible**: 302 × 189 mm, material `pantalla` encendido con escritorio alpino, barra superior, dock minimalista y editor con código legible.
- **Caja resultante**: `[-156.32, -110.50, 0.00]` a `[156.32, 190.28, 213.36]` mm (dentro de todos los límites de `ficha.json`).
- **Presupuesto**: **30 540 triángulos** (máx. 60 000), **12 mallas** (máx. 12), **1975 kB** (máx. 2500). Estado: **CUMPLE**.

## Vueltas de trabajo
1. **Vuelta 1**: construcción completa (cuerpo unibody biselado, bandeja hundida, teclado ISO-ES de 79 teclas cóncavas con fuente bitmap propia, panel táctil de vidrio mate, rejillas de altavoz CNC, puertos laterales, bisagra cilíndrica, patas de goma, tornillos y pantalla). Fallos detectados: puertos laterales girados 90° en vertical (bajaban hasta `z = -7,02`), muesca frontal sobresaliendo a `y = -111,90` y grano de aluminio demasiado grueso/ruidoso con rejillas poco contrastadas.
2. **Vuelta 2**: puertos reorientados en horizontal a lo largo de `Y` con marcos metálicos, cavidades oscuras y contactos de cobre/acero; muesca frontal enrasada; aluminio suavizado (128×128 sedoso) y rejillas de altavoz re-contrastadas. Único fallo: los marcos de puerto llegaban a `x = ±156,85` (0,35 mm fuera del límite `±156,5`).
3. **Vuelta 3**: puertos remetidos 0,33 mm hacia el chasis y rejillas de altavoz ajustadas a `z = 11,03`. Validación final: **CUMPLE**.

## Qué quedó flojo
- La profundidad de los puertos laterales se resuelve con marco biselado + cavidad oscura y contactos enrasados en lugar de taladrar un hueco real en la pared lateral (por simplicidad de malla y presupuesto).
- El teclado usa una sola textura atlas (1024×384) y los faldones de las teclas son rectos inclinados sin redondeo individual en las cuatro esquinas de la geometría.
- La `DataTexture` del aluminio mantiene una ligera rugosidad uniforme; podría ganar con un `normalMap` sutil o mapeo UV planar en la tapa trasera.
