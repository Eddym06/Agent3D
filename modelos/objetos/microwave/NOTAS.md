# microwave — Microondas moderno de sobremesa

- **Inicio:** 18:29:45
- **Fin:** 18:31:12 (~1 min 27 s)
- **Vueltas:** 2
- **Medidas:** caja `[-241.5, -211.25, 0]` a `[240.0, 178.9, 288.0]` mm (`481.5 × 390.1 × 288.0 mm`). Cuerpo `480 × 350 × 280 mm` sobre patas de `8 mm`, ventana `300 × 170 mm`.
- **Triángulos / mallas:** `8078` triángulos, `8` mallas (GLB fuente: `468.8 kB`).
- **Biblioteca:** `8078` caras (sin decimación), **`260 kB`** (`CUMPLE`). Material emisivo `hora` incluido (`10:24`).

## Cambios entre vueltas
1. **Vuelta 1:** cuerpo grafito claro, patas de goma en `z=0`, puerta con ventana hueca de profundidad real y trama fina, tirador vertical de acero, panel táctil con textos en español hechos con Pillow/Segoe UI (`textura.py`), reloj digital `10:24` (material `hora`), mando giratorio físico, rejilla lateral izquierda hecha con lamas reales y chapa trasera con respiradero.
2. **Vuelta 2:**
   - Retirada la caja maciza que tapaba la etiqueta `Abrir` del panel; sustituida por un fino acento metálico inferior para que el texto se lea entero.
   - Mejorado el acabado grafito claro a micrograno 256×256 sin bloques de 2×2 píxeles.
   - Aumentado ligeramente el contraste de la trama perforada (`trama.rgba`) de la ventana oscura.

## Qué quedó flojo
- La ventana no lleva cristal reflectante separado sobre la trama, sino la propia trama oscura hundida dentro del marco.
- A distancia media la trama perforada se percibe casi negra; solo de cerca se aprecian los puntos.
