# curtains — par de cortinas de lino con barra

- **Medidas finales:** `[2568.0, 164.4, 2383.7] mm` (barra 2500 × Ø28 con remates, dos paños de ~480 × 2338, hueco central 1450).
- **Origen:** centro de la cara trasera que toca la pared (`y = 0`), `z = 0` a media altura, mirando a `-Y`.
- **Hora de inicio:** 19:12:00 · **Hora de fin:** 19:13:15
- **Vueltas:** 2
  1. Primera pasada: dos paños de lino natural con grosor real (ambas caras modeladas), barra de latón mate, remates torneados, 3 soportes de pared y 18 anillas con pinzas (23584 tris, 805 kB, CUMPLE). Se detectó una discontinuidad vertical por el salto de fase discreto en `pIdx`, leve hueco en dos pinzas y trama de lino algo gruesa.
  2. Segunda pasada: se sustituyó el perfil por una suma continua de armónicos y ruido suave (pliegues profundos, redondeados y sin picos de acordeón), se alargaron las pinzas para agarrar bien el borde superior y se afinó el `uv`/normal del lino.
- **Exportación biblioteca:** `23584 → 13998` caras, **250 kB** (muy por debajo de 400 kB).
- **Qué quedó flojo:** la caída de los pliegues es muy limpia, aunque en el borde inferior no hay arrugas de apoyo porque las cortinas terminan justo sobre el suelo.
