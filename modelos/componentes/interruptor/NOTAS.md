# interruptor

Interruptor basculante pequeño de panel **SPST** (tipo **KCD11**, `15.0 × 10.5 mm`, 2 pines), con bisel hueco, pestañas elásticas de encaje en panel, terminales planos plateados con agujero para soldar y palanca cóncava móvil en su nodo `palanca` con símbolos `I` / `O`.

## Verificación
- Comando: `node modelos/ver-componente.mjs modelos/componentes/interruptor/modelo.glb` → **CUMPLE** (tras 3 vueltas).
- Triángulos: **2 392** (máx. 30 000).
- Mallas: **5** (máx. 12).
- Tamaño: **140 kB** (máx. 900 kB).
- Caja envolvente: `[-8.01, -5.40, 0.00]` a `[8.01, 5.40, 15.82]` mm.
- Comprobación de movimiento: nodo `palanca` gira `±12°` en torno a `Y` en `[0, 0, 12.2]` **sin colisiones** en el `0..100 %` del recorrido.

## Vueltas realizadas
1. **Vuelta 1**: cuerpo, bisel hueco, pestañas snap-in, 2 terminales con agujero y palanca cóncava. Defectos: `I` y `O` quedaban enterrados en la curva de la palanca y el vértice metálico inferior de los pines quedaba a `0.80 mm`.
2. **Vuelta 2**: añadido vértice central en la base de cada terminal (`0.28 mm`) y calculada la altura y pendiente exacta `qZ(x)` para inclinar los símbolos `I` y `O` sobre la curva. Resultado: **CUMPLE**.
3. **Vuelta 3**: `curveSegments: 24` en la palanca para sombreado limpio y ajuste fino de `0.03 mm` en el asiento de `I` y `O`. Resultado: **CUMPLE**.

## Medidas oficiales vs. estimadas
- Bisel nominal `15.0 × 10.5 mm`, recorte recomendado `13.8 × 9.2 mm` y 2 terminales: [Probots KCD11](https://probots.co.in/mini-rocker-switch-spst-2-pin-kcd11-15x10-5mm.html) y [Faranux KCD11](https://faranux.com/product/mini-rocker-switch-2-pin-spst-kcd11/).
- Modelo genérico sin plano único de fabricante universal (`assumed`): curvatura exacta de la palanca, forma de las pestañas laterales y recorrido `±12°`.

## Electrónica
- **Topología**: `SPST` (un polo, un tiro: cerrado en `I`, abierto en `O`).
- **Valores nominales típicos**: `3 A @ 250 V AC` / `6 A @ 125 V AC` (apto para baja tensión DC en proyectos de `3.3–24 V` hasta `~3–6 A` resistivos, `assumed`).
- **Resistencia de contacto**: `≤ 50–100 mΩ`.
- **Resistencia de aislamiento**: `≥ 100 MΩ`.
- **Orden de pines** (2 terminales planos simétricos sin polaridad):
  - `1` (`[-3.6, 0, 0.0]`, sale `[0, 0, -1]`): contacto A.
  - `2` (`[+3.6, 0, 0.0]`, sale `[0, 0, -1]`): contacto B.
- **Vida mecánica**: `~10 000` ciclos.
- **Peso aproximado**: `~2–3 g` (`assumed`).

## Lo más flojo que queda
- No lleva grabado el texto lateral de corriente/tensión (`3A 250V AC`) que algunos KCD11 estampan en el costado negro.
