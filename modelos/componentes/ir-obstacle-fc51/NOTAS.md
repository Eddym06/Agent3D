# Detector de obstáculos IR FC-51

## Resultado de verificación
- `node modelos/ver-componente.mjs modelos/componentes/ir-obstacle-fc51/modelo.glb`: **CUMPLE** (3 vueltas).
- `backend/.venv/Scripts/python scripts/componente.py ir_obstacle_fc51`: **CUMPLE**.
- Luces con material propio: `led_on` (verde), `led_out` (rojo).

## Medidas y ficha
- Placa FR-4 azul `31 × 14 × 1,6 mm` con agujero central `Ø3,1 mm` en `[1, 0]`.
- Dos LED infrarrojos de 5 mm (emisor transparente y fotodiodo negro) doblados hacia `+X`, con punta en `[21, 0, 5]` (coincide con `sensor.eye`).
- Tira acodada de 3 pines en `-X` (`OUT`, `GND`, `VCC`) con puntas en `[-21.5, -2.54|0|2.54, 2.8]`.
- Los pines y los LED IR van en el nodo hermano `optica_y_pines` para que `body` conserve el tamaño exacto de la placa.

## Lo peor que le queda
- El agujero metalizado central presenta un ligero artefacto de reflejo en la pared interior en zoom extremo.
- No lleva pistas de cobre dibujadas en la cara inferior ni superior.
