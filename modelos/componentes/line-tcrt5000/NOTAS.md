# Sensor de línea TCRT5000

## Resultado de verificación
- `node modelos/ver-componente.mjs modelos/componentes/line-tcrt5000/modelo.glb`: **CUMPLE** (2 vueltas ejecutadas con inspección visual; pendiente revisión final).
- `backend/.venv/Scripts/python scripts/componente.py line_tcrt5000`: **CUMPLE**.
- Luces con material propio: `led_on` (verde), `led_out` (rojo).

## Medidas y ficha
- Placa FR-4 azul `31 × 14 × 1,6 mm`, agujero central `Ø3,1 mm` en `[0.6, 0]`.
- Encapsulado TCRT5000 (`5,8 × 10,2 × 7,0 mm`) colgando bajo la placa en `x = 11 mm` hasta `z = -7 mm` (`ojo`, coincide con `sensor.eye`), con emisor IR azul y fototransistor negro dentro de dos cavidades separadas por tabique.
- Tira acodada de 4 pines (`AO`, `DO`, `GND`, `VCC`) en `-X`, puntas en `[-21.5, -3.81|-1.27|1.27|3.81, 2.8]`, separada en nodo `pines`.

## Lo peor que le queda
- Sin pistas de cobre en la PCB y el rótulo `LM393` queda levemente pequeño a distancia.
