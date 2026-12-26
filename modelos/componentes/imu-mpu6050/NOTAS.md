# Acelerómetro y giróscopo MPU-6050 (GY-521)

## Resultado de verificación
- `node modelos/ver-componente.mjs modelos/componentes/imu-mpu6050/modelo.glb`: **CUMPLE** (2 vueltas con inspección visual).
- `backend/.venv/Scripts/python scripts/componente.py imu_mpu6050`: **CUMPLE**.
- Luz con material propio: `led_on` (verde).

## Medidas y ficha
- Placa FR-4 azul `21 × 16 × 1,6 mm`, dos taladros M3 (`Ø3 mm`) a `±7,5 × +5,0 mm` (`15 mm` entre centros).
- Chip QFN-24 central (`4 × 4 mm`) con 24 pads, marca de pin 1 y rótulo `6050`; cruz de ejes `X`/`Y` serigrafiada arriba.
- 8 pines rectos (`VCC`, `GND`, `SCL`, `SDA`, `XDA`, `XCL`, `AD0`, `INT`) hacia `-Z` en `y = -6,5 mm` hasta `z = -8,5 mm`, separados en nodo `pines`.

## Lo peor que le queda
- Sin pistas de cobre dibujadas ni rótulos duplicados en el dorso.
