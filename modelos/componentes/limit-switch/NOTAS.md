# Final de carrera (microinterruptor)

## Resultado de verificación
- `node modelos/ver-componente.mjs modelos/componentes/limit-switch/modelo.glb`: **CUMPLE** (2 vueltas con inspección visual).
- `backend/.venv/Scripts/python scripts/componente.py limit_switch`: **CUMPLE**.
- Nodo móvil: `palanca` (gira `0..6°` sobre el eje Y en `[-7.5, 0, 10.8]` sin choques).

## Medidas y ficha
- Cuerpo negro `19,8 × 6,4 × 10,2 mm` con dos taladros `Ø2,4 mm` en el eje Y separados `9,5 mm` (`±4,75 mm`, `z = 2,9 mm`).
- Pulsador rojo y palanca metálica articulada con punta enrollada en `x = 7 mm` sobre `sensor.eye` (`[7, 0, 10.4]`).
- Tres terminales planos (`COM`, `NO`, `NC`) en nodo `pines`, saliendo hacia `-Z` hasta `z = -3,9 mm`.

## Lo peor que le queda
- Los terminales planos no llevan el agujero troquelado para soldar cable ni el texto `COM/NO/NC` en relieve en ambos lados.
- La ficha de origen (`sensor.eye.at = [7, 0, 10.4]`) queda ligeramente por debajo de la punta en reposo de la palanca (`z ~12,3 mm`) para dejar el recorrido libre de `2 mm` sin chocar con el cuerpo.
