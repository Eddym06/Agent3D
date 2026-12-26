# Encargo: diez sensores

Sigue `modelos/.agents/skills/componentes-electronicos/SKILL.md`. La **ficha electrónica y la lógica ya están hechas** en `backend/agent3d/plugins/electronics/library/TIPO/ficha.json`: léela primero. De ahí salen el origen, los ejes, `size`, los pines y por dónde mira el sensor (`sensor.eye`: `at` es el punto y `way` la dirección). Tu modelo y tu `forma.forge` tienen que casar con ella.

| TIPO | ID | Lo que lo hace reconocible |
|---|---|---|
| `lidar_d500` | `lidar-d500` | LDROBOT D500 / STL-19P. Base fija y cabeza que gira en su nodo `cabeza`, sobre el eje Z, con la ventana oscura del láser y del receptor; conector de 4 hilos |
| `hc_sr04` | `hc-sr04` | El modelo ya existe y es bueno: solo revísalo, empaquétalo y hazle la `forma.forge` |
| `sharp_gp2y0a21` | `sharp-gp2y0a21` | Cuerpo negro con sus dos lentes, orejas de montaje y conector JST blanco de 3 |
| `ir_obstacle_fc51` | `ir-obstacle-fc51` | LED transparente y LED negro en el borde, potenciómetro azul, LM393 |
| `line_tcrt5000` | `line-tcrt5000` | TCRT5000 azul y negro colgando por debajo, potenciómetro azul, LM393 |
| `pir_hc_sr501` | `pir-hc-sr501` | Cúpula blanca de Fresnel con su dibujo de facetas, dos potenciómetros naranjas, puente de modo |
| `dht22` | `dht22` | Caja blanca con rejilla de verdad (huecos, no pintados) y 4 patas |
| `light_ldr` | `light-ldr` | LDR con su serpentina, potenciómetro azul, LM393 |
| `imu_mpu6050` | `imu-mpu6050` | GY-521: placa azul, chip QFN con la cruz de los ejes X e Y serigrafiada, 8 pines rotulados |
| `limit_switch` | `limit-switch` | Microinterruptor negro con palanca de metal en su nodo `palanca`, que baja al apretar, y 3 patas |

- Mira fotos y un plano de cada uno antes de dibujar. Puedes leer páginas web; no guardes nada de ellas ni instales nada.
- El punto y la dirección de `sensor.eye` tienen que coincidir con la lente, la cápsula o la punta de la palanca de verdad. Si una medida de la ficha no cuadra con la pieza real, **no la cambies**: haz el modelo con la ficha y dímelo al final.
- Luces con material propio: `led_on`, y `led_out` si el módulo tiene un segundo LED que indica la salida.
- `forma.forge` de todos, con agujeros, puntos de montaje y peso. En el LiDAR, la cabeza no necesita junta: una sola pieza.
- Hasta 30 000 triángulos, 12 mallas y 500 kB ya empaquetado (el LiDAR, 45 000 y 700). Tres vueltas como mínimo por sensor.
- Cada uno acaba con `ver-componente.mjs` y `scripts/componente.py TIPO` en **CUMPLE**, y el GLB empaquetado en `frontend/`. Python: `C:/Users/eddym/Downloads/Agent3D/backend/.venv/Scripts/python.exe`, desde la raíz de esta copia. Termina uno antes de empezar el siguiente, y empieza por el LiDAR.

Otros dos agy hacen placas a la vez en esta misma copia: no toques sus carpetas (`arduino-*`, `esp32-*`), ni el kit, ni la skill, ni archivos comunes (pruebas, `docs/`, `library.ts`), ni ninguna ficha electrónica. No hagas commit. No uses subagentes. No preguntes nada. Cierra solo lo que abras. Al acabar, di por cada sensor: si cumple, cuánto pesa, qué medida de la ficha no cuadra con la real y lo peor que le queda.
