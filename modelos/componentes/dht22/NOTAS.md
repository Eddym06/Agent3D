# Sensor de temperatura y humedad DHT22

## Resultado de verificación
- `node modelos/ver-componente.mjs modelos/componentes/dht22/modelo.glb`: **CUMPLE** (2 vueltas con inspección visual).
- `backend/.venv/Scripts/python scripts/componente.py dht22`: **CUMPLE**.

## Medidas y ficha
- Caja blanca `15,1 × 25,1 × 7,7 mm` con pestaña superior escalonada y taladro `Ø3 mm` en `[0, 10]`.
- Rejilla frontal calada real (`4 × 6` huecos pasantes) sobre la PCB verde interior, sensor capacitivo de humedad ocre y chip negro.
- 4 patas (`VCC`, `DATA`, `NC`, `GND`) en nodo hermano `pines`, saliendo hacia `-Y` hasta `y = -20 mm, z = 1.5 mm`.

## Lo peor que le queda
- La PCB interior es una placa simplificada sin pistas ni el termistor de lenteja de vidrio real.
