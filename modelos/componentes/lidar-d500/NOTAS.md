# LiDAR D500 (STL-19P)

## Resultado de verificación
- `node modelos/ver-componente.mjs modelos/componentes/lidar-d500/modelo.glb`: **CUMPLE** (3 vueltas).
- `backend/.venv/Scripts/python scripts/componente.py lidar_d500`: **CUMPLE**.
- Triángulos: `11 170` (tope 45 000).
- Mallas: `12` (tope 12).
- Peso: `448 kB` sin empaquetar, `216 kB` empaquetado (tope 700 kB).
- Nodo móvil: `cabeza` (gira 360° sobre el eje Z en `[0, 0, 0]` sin choques).
- Luz con material propio: `led_on`.

## Medidas y ficha
- Envolvente de la ficha: `54 × 46,3 × 35 mm`, 45 g (carcasa completa del kit D500 / LD19). El módulo desnudo STL-19P interior mide `38,6 × 38,9 × 33,5 mm`.
- Altura del láser (`sensor.eye`): `z = 28 mm`, dirección `+X`.
- Pines (`TX`, `PWM`, `GND`, `VCC`): `[-29, -3|-1|1|3, 6]`. Nota: el conector real del módulo STL-19P es ZH1.5T-4P (paso 1,5 mm); el modelo adapta el espaciado a 2,0 mm para coincidir con la ficha.
- Taladros de montaje en la base (estimados): `±22 × ±18 mm`, `Ø3,1 mm`.

## Serigrafía
- Flecha `0` en `+X`, `CW` (giro horario visto desde arriba) y rótulos `TX`, `PWM`, `GND`, `VCC` junto al borde `-X`.

## Lo peor que le queda
- En la vista inferior los discos metálicos de los 4 tornillos Phillips quedan ligeramente enrasados/ocultos bajo el plano `z = 0`, por lo que solo se aprecian las cruces oscuras.
- Los barriletes ópticos tras la banda oscura no se aprecian de frente a través de un cristal translúcido (banda ahumada opaca).
