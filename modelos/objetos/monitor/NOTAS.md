# Monitor de sobremesa de 27 pulgadas — Notas

- **Hora de inicio / fin**: 17:49:31 – 17:51:10
- **Medidas**: panel 613 × 362 mm (pantalla visible 597 × 336 mm hacia `-Y`), grosor borde 8 mm / centro 45 mm, base 240 × 200 × 8 mm, alto total 515,8 mm (`[-307.3, -101.2, 0]` a `[307.3, 101.2, 515.8]` mm), masa 5.2 kg.
- **Resultado**: `ver-componente.mjs` -> **CUMPLE** (10 222 triángulos, 7 mallas, 638 kB). `biblioteca.py` -> **337 kB** (10 222 → 10 222 caras).

## Vueltas
1. **Vuelta 1**: textura `pantalla.rgba` (1024×576, 16:9) generada con `textura.py` en Pillow + Segoe UI al doble de resolución (`2048×1152` → Lanczos) mostrando una aplicación CAD original en español ("Taller 3D") con brida escalonada sombreada, árbol de piezas y propiedades. Trasera curva continua (8 → 45 mm), rejilla superior con lamas, hueco de conexiones con puertos metálicos, columna de aluminio con pasa-cables real y base delgada con patas de goma. Fallos: la cota `Ø 156 mm` quedaba parcialmente tapada por el borde de la brida, el brillo emisivo de la pantalla lavaba un poco los biseles y la rejilla trasera quedaba demasiado hundida en la concha.
2. **Vuelta 2**: cota reubicada delante de la pieza, `emissiveIntensity` ajustado a `0.62` para mayor contraste en la pieza sombreada y rejilla superior trasera ligeramente realzada con lamas más legibles.

## Qué quedó flojo
- La trasera curva y el marco perimetral fino son dos piezas encajadas (sin costura booleana única con filete continuo en el borde lateral).
- El dibujo del visor 3D es una proyección isométrica vectorial en 2D en lugar de un render ray-traced con reflejos ambientales.
