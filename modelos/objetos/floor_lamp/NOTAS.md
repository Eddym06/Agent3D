# floor_lamp — lámpara de pie trípode de roble

- **Medidas finales:** `[505.6, 520.6, 1521.0] mm` (alto 1520, pantalla Ø380/460 × 300, apertura de patas Ø560).
- **Origen:** centro de la huella en el suelo (`z = 0`), de frente a `-Y`.
- **Hora de inicio:** 19:14:15 · **Hora de fin:** 19:15:37
- **Vueltas:** 2
  1. Primera pasada: pantalla de lino abierta con grosor real y material `pantalla` con luz cálida suave (`emissive`), araña y aros de latón, portalámparas E27, bombilla A60, tres patas torneadas de roble con herrajes y casquillos de latón y cable textil (6880 tris, 396 kB, CUMPLE). Se detectaron tres fallos claros en las imágenes: el aro inferior atravesaba la pantalla cónica, la costura vertical estaba rotada al revés y el extremo del cable se curvaba hacia el aire.
  2. Segunda pasada: se calculó el radio interior real de la pantalla (`shadeInnerR(z)`) para los aros y varillas, se invirtió el signo de rotación de la costura y se asentó el extremo del cable en el suelo con clamp en `z >= 0.2`.
- **Exportación biblioteca:** `6880 → 6880` caras, **125 kB** (muy por debajo de 400 kB).
- **Qué quedó flojo:** la punta del cable textil en el suelo no lleva enchufe ni interruptor de pie; el brillo del lino es uniforme a distancia media.
