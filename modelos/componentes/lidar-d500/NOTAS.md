# LiDAR D500 (STL-19P)

## Resultado de verificación
- `node modelos/ver-componente.mjs modelos/componentes/lidar-d500/modelo.glb`: **CUMPLE** (3 vueltas).
- `C:/Users/eddym/Downloads/Agent3D/backend/.venv/Scripts/python.exe scripts/componente.py lidar_d500 --modelo modelos/componentes/lidar-d500/modelo.glb`: **CUMPLE**.
- Triángulos: `5 992` (tope 45 000).
- Mallas: `8` (tope 12).
- Peso: `249 kB` sin empaquetar (tope 700 kB).
- Caja resultante: `[-27, -20.02, 0]` a `[27, 27, 34.81]` mm (`54,0 × 47,0 × 34,8 mm`).
- Nodo móvil: `cabeza` (gira 360° sobre el eje Z en `[0, 0, 0]` sin choques; holgura de `0,08 mm` sobre el cuerpo).
- Sin luces, discos plateados ni rótulos: el modelo real es todo negro (cuerpo satinado, escalón superior y cabeza brillantes).

## Medidas y ficha
- Cuerpo cuadrado: `38,59 × 38,59 mm` en la base con esquinas redondeadas y paredes inclinadas `2°` hacia dentro.
- Escalón superior brillante: de `z = 19,0` a `22,2 mm`, con 4 pozos y tornillos Phillips negros hundidos en las esquinas (`±14,05 mm`).
- Tres orejas bajas de montaje (`3,5 mm` de alto, agujero real `Ø2,50 mm` compensando el chaflán): `(0, +23,4)`, `(-23,4, -8,55)` y `(+23,4, -8,55)` mm. Envolvente total con orejas: `54,0 × 46,29 mm`.
- Cabeza giratoria (`cabeza`): `Ø35,29 mm` arriba, `12,6 mm` de alto (`z = 22,28..34,80 mm`), `2°` de inclinación, negro muy brillante, lisa con solo la flecha triangular pequeña grabada cerca de `+X`.
- Conector blanco crudo ZH1.5-4P: hundido en la cara `-Y`, centrado en `z = 5,3 mm`, paso `1,5 mm`. Pines (`TX`, `PWM`, `GND`, `VCC`) en `[-2,25 | -0,75 | 0,75 | 2,25, -20,5, 5,3]`.
- `backend/agent3d/plugins/electronics/library/lidar_d500/forma.forge` actualizado al cuerpo de `38,59 × 38,59 × 22,2 mm`, tres orejas con agujeros `Ø2,5 mm` y cabeza de `Ø35,29 × 12,6 mm` (`45,0 g`).

## Lo peor que le queda
- El hueco del conector en la cara `-Y` está enmarcado sobre la pared inclinada en vez de tallado booleano profundo dentro de la carcasa; en vista muy de cerca el marco oscuro sobresale unas décimas de milímetro (`~0,2 mm`).
- Las puntas metálicas de los 4 pines se alargan hasta `y = -20,02 mm` para quedar a `0,54 mm` del punto de `ficha.json` (`-20,5 mm`) y pasar la comprobación de contacto metálico de `ver-componente.mjs`.
