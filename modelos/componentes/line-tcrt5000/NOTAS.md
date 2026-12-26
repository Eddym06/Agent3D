# Sensor de línea TCRT5000

## Resultado de verificación
- `node modelos/ver-componente.mjs modelos/componentes/line-tcrt5000/modelo.glb`: **CUMPLE** (4 968 triángulos, 11 mallas, 224 kB en bruto / 109 kB empaquetado).
- `backend/.venv/Scripts/python scripts/componente.py line_tcrt5000`: **CUMPLE**.
- Luces con material propio: `led_on` (verde), `led_out` (rojo).

## Medidas y ficha
- Placa FR-4 azul `31 × 14 × 1,6 mm`, agujero `Ø3,1 mm` junto a los pines en `[-8,5, 0]` (`m1` en `forma.forge`), un LED indicador a cada lado (`y = ±4,6`), potenciómetro `6 × 6 mm` y `LM393` lado a lado en `x = 1,0`.
- Rótulos del dorso (`AO`, `DO`, `GND`, `VCC`) movidos a `x = -4,2` para quedar despejados respecto al agujero.
- Encapsulado TCRT5000 (`5,8 × 10,2 × 7,0 mm`) colgando bajo la placa en `x = 11 mm` hasta `z = -7 mm` (`ojo`, coincide con `sensor.eye`), con emisor IR azul y fototransistor negro dentro de dos cavidades separadas por tabique.
- Tira acodada de 4 pines (`AO`, `DO`, `GND`, `VCC`) en `-X`, puntas en `[-21.5, -3.81|-1.27|1.27|3.81, 2.8]`, separada en nodo `pines`.

## Lo peor que le queda
- Sin pistas de cobre en la PCB y el rótulo `LM393` queda levemente pequeño a distancia.
