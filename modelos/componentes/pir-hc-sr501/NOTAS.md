# Detector de movimiento PIR HC-SR501

## Resultado de verificación
- `node modelos/ver-componente.mjs modelos/componentes/pir-hc-sr501/modelo.glb`: **CUMPLE** (6 420 triángulos, 11 mallas, 281 kB en bruto / 135 kB empaquetado).
- `backend/.venv/Scripts/python scripts/componente.py pir_hc_sr501`: **CUMPLE**.

## Medidas y ficha
- Placa FR-4 verde `32 × 24 × 1,6 mm` con dos taladros M2 (`Ø2,1 mm`) a `±14 mm` (`28 mm` entre centros).
- Cúpula blanca de Fresnel facetada (`Ø23 mm`) con ápice en `[0, 0, 20]` (coincide con `sensor.eye`).
- Cara inferior: dos potenciómetros naranjas (`TX`, `SX`), chip `BISS0001` (comprobado sin espejo en `detalle.jpg`), puente amarillo `H`/`L`, cuatro condensadores electrolíticos SMD en las esquinas del dorso y 3 pines rectos hacia `-Z` en `[-2.54|0|2.54, -10, -9]`.

## Lo peor que le queda
- La cúpula de Fresnel es opaca (sin la cápsula metálica PIR visible tras un plástico translúcido).
- Los cuatro electrolíticos y los SMD traseros no llevan pistas de cobre dibujadas.
