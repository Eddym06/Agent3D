# faucet — Grifo monomando de cocina

- **Inicio:** 18:26:54
- **Fin:** 18:28:02 (~1 min 8 s)
- **Vueltas:** 2
- **Medidas:** caja `[-26.2, -223.45, 0]` a `[65.0, 26.2, 350.0]` mm (`91.2 × 249.6 × 350.0 mm`). Base Ø52 mm, caño Ø26 mm, alcance 210 mm, altura total 350 mm.
- **Triángulos / mallas:** `10548` triángulos, `4` mallas (GLB fuente: `375.6 kB`).
- **Biblioteca:** `7916` caras, **`171 kB`** (`CUMPLE`).

## Cambios entre vueltas
1. **Vuelta 1:** base con arandela de goma, cuerpo torneado con ranura de giro, caño semicircular continuo de un solo tubo, boquilla con rejilla concéntrica hueca y palanca lateral.
2. **Vuelta 2:**
   - Corregido el sentido del perfil de la boquilla (`nozzlePts`) para que las normales del borde inferior apunten hacia fuera y desaparezca el filo negro visible en la punta.
   - Suavizada la unión del cuello lateral con el cuerpo mediante faldón acampanado y añadido casquillo redondeado en la raíz de la palanca.
   - Eliminada la ondulación periódica del cepillado y compartida una única textura de acero cepillado de 256×256.

## Qué quedó flojo
- La unión de la base de la palanca con el tambor cilíndrico podría tener un rebaje o tornillo prisionero inferior más marcado en vista muy cercana.
- El cepillado del caño sigue la dirección circunferencial del tubo; visto de cerca se ven ligeros anillos en vez de raya puramente longitudinal.
