# Ratón inalámbrico ergonómico — Notas

- **Hora de inicio / fin**: 17:45:27 – 17:47:28
- **Medidas**: 61,6 × 116,0 × 41,4 mm (`[-29.63, -58, 0]` a `[31.98, 58, 41.38]` mm), botones hacia `+Y`, masa 0.09 kg.
- **Resultado**: `ver-componente.mjs` -> **CUMPLE** (10 872 triángulos, 6 mallas, 439 kB). `biblioteca.py` -> **193 kB** (10 872 → 7689 caras).

## Vueltas
1. **Vuelta 1**: carcasa paramétrica asimétrica para mano derecha, botones principales separados sobre cavidad oscura, rueda dentada en su hueco, botones laterales en `-X` y deslizadores PTFE. Fallos: normales invertidas en el faldón lateral (dejando ver el interior desde abajo), silueta demasiado afilada en los extremos y cresta dorsal aguda por usar `|du|`.
2. **Vuelta 2**: perfil transversal cuadrático suave (sin cresta), silueta super-redondeada y banda lateral cerrada en lazo continuo. Fallo restante: sentido de triángulos aún invertido en la banda lateral y ligera rendija clara en el corte transversal entre lomo y botones.
3. **Vuelta 3**: inversión de índices de la banda lateral (`a, b, c, a, c, d`), caída suave de altura en extremos `v = 0..1` y ampliación de la cavidad interior bajo el corte transversal. Todo cerrado y **CUMPLE**.

## Qué quedó flojo
- Queda una leve onda inferior en el centro del borde trasero (`v = 0`) porque la anchura baja rápido respecto al radio del faldón.
- El patrón micro-diamante de los laterales de goma es sutil a distancia de escritorio.
