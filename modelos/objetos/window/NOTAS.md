# window — ventana de dos hojas con alféizar

- **Medidas finales:** `[1560.0, 140.0, 1539.8] mm` (hueco 1400 × 1500, marco 60, fondo 90, alféizar 1560 × 140 × 30).
- **Origen:** centro de la cara trasera que toca la pared (`y = 0`), `z = 0` a media altura, mirando a `-Y`.
- **Hora de inicio:** 19:10:49 · **Hora de fin:** 19:12:00
- **Vueltas:** 2
  1. Primera pasada: marco exterior, dos hojas cerradas, astrágalo central, junquillos, junta de goma, cristal transparente (`cristal`, nada detrás), 4 bisagras y manilla de latón, alféizar con gotero. Excedía triángulos (16632) y kB (1166) por `bevelSegments`/`curveSegments` y `roughnessMap`. Se simplificaron los biseles invisibles y se dejó textura de 192×192 (7832 tris, 468 kB, CUMPLE).
  2. Segunda pasada: se corrigió el sentido de `absarc` en la punta inferior de la manilla de latón (estaba invertida) y se engrosó la empuñadura para que quedara redondeada y sólida.
- **Exportación biblioteca:** `7832 → 7144` caras, **290 kB** (muy por debajo de 400 kB).
- **Qué quedó flojo:** la madera blanca es muy uniforme a distancia media; de cerca podría llevar una veta ligeramente más marcada en las uniones a inglete.
