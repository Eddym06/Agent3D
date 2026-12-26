# Sensor de luz con LDR GL5528

## Resultado de verificación
- `node modelos/ver-componente.mjs modelos/componentes/light-ldr/modelo.glb`: **CUMPLE** (4 128 triángulos, 11 mallas, 201 kB en bruto / 97 kB empaquetado).
- `backend/.venv/Scripts/python scripts/componente.py light_ldr`: **CUMPLE**.
- Luces con material propio: `led_on` (verde), `led_out` (rojo).

## Medidas y ficha
- Placa FR-4 azul `31,1 × 14,1 × 1,6 mm`, agujero `Ø3,1 mm` junto a los pines en `[-8,55, 0]` (`m1` en `forma.forge`), un LED indicador a cada lado (`y = ±4,6`), potenciómetro `6 × 6 mm` y `LM393` lado a lado en `x = 1,0`.
- LDR GL5528 de pie en `x = 12 mm` con serpentina CdS ocre-naranja y electrodos metálicos a `z = 7 mm` (`ojo`, coincide con `sensor.eye`).
- Tira acodada de 4 pines (`AO`, `DO`, `GND`, `VCC`) en `-X`, puntas en `[-21.5, -3.81|-1.27|1.27|3.81, 2.8]`, separada en nodo `pines`.

## Lo peor que le queda
- La cabeza de la LDR es un cilindro opaco sin la cúpula de resina epoxi transparente que recubre la serpentina real.
- Sin pistas de cobre dibujadas en la PCB.
