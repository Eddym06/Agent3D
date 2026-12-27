# Brazo de metal: cinco ejes y garra de tres dedos

Brazo de escritorio en aluminio 6061 que coge un cilindro de 40 mm, lo levanta, gira 80 grados, lo deja y vuelve. Todo cálculo es un borrador, no una certificación. No se ha fabricado ni montado.

Abrir `brazo-metal.a3d`, encender el montaje con la placa inferior de la base como anclaje y dejar correr unos 18 s.

## Qué lleva
- Ejes: base (±90°), hombro (-30 a 75°), codo (-60 a 70°), muñeca (-90 a 40°), giro de muñeca (±90°) y garra.
- Garra: un MG90S mueve una manivela, un émbolo y tres dedos de dos falanges con yemas de TPU. Los enlaces son acoples (manivela-émbolo-dedo, falange = 0,5 x dedo).
- Servos: DS3235 en el hombro; DS3225 en base, codo y muñeca; MG90S en giro y garra.
- Electrónica: ESP32 DevKit V1, fuente de 12 V 10 A, fusible de 10 A, reductor de 6 V 15 A (Pololu D24V150F6) para los servos, reductor de 5 V (D24V5F5) con diodo 1N5819 a VIN, condensador de 2200 µF y masa común. Señales: GPIO 13, 14, 27, 26, 25 y 33.
- `brazo.ino` (C++, rutina suave), `brazo.forge` (generado por `generar.py`), `obj.forge` (el cilindro).
- Peso: 1,77 kg con la carga. Alcance horizontal hasta las puntas: unos 390 mm (cuenta geométrica).

## Comprobado
| Qué | Resultado | Cómo |
|---|---|---|
| Coger y dejar el cilindro de 40 x 50 mm y 100 g | Lo levanta unos 30 mm, lo gira 80° y lo deja de pie | ESP32 emulada y física en vivo |
| Bola de 45 mm y 100 g | La coge y la deja (con la geometría anterior al último cambio del travesaño y los topes) | Igual |
| Rutina sin choques | 0 en 80 posiciones | `parts.check_collisions` a lo largo del recorrido |
| Par en la peor postura, 100 g | Hombro 1,53 N·m (margen 2,0), codo 0,87 (2,6), muñeca 0,36 (6,3) | `joints.hold`; par de tiendas y hojas a 6 V |
| Tensión en los servos | 5,99 a 6,0 V | Circuito simulado |
| Corriente | Pico simulado 2,9 A en el reductor y 1,6 A de la fuente. A mano, todos bloqueados: 10,4 A de 15 | Simulado y suma de hojas |
| Piezas | Brazo A: 9,0 MPa, factor 31; antebrazo A: 3,5 MPa, 79; torreta: 2,7 MPa, 102 | CalculiX, cargas supuestas en un plano, sin torsión ni golpes |
| Cables | Entrada de 12 V sin avisos | `cables.check` |

## Mecanizado y grabado
Las placas A y B del brazo y la A del antebrazo tienen su programa en `fresadora/`, hecho y simulado por Agent3D: 0 mm³ comidos de la pieza y 0 mm³ de más por esa cara, en 4,3, 12,3 y 6,5 min estimados. Quedan los 6 mm de suela por quitar al darles la vuelta y los agujeros de los cantos. El de la placa B avisa de que la fresa entra recta en un hueco pequeño. Los nombres AGENT3D, BRAZO y ANTEBRAZO van grabados con láser (`-grabado.nc`). Velocidades orientativas: no se ha cortado nada de verdad.

## No cumple o no comprobado
- **La caja de 45 mm no la coge bien:** solo la tocan dos dedos, se inclina y la arrastra. Los tres dedos van acoplados rígidos; haría falta un diferencial o dedos con muelle.
- **Hay choques fuera de la rutina.** De 160 posturas combinadas de hombro, codo, muñeca y garra, 50 chocan consigo mismas (sobre todo travesaño con antebrazo con el codo en 70°, y garra con brazo con la muñeca en 40°) y 28 solo con la base o la mesa. Los topes de cada junta no bastan: el programa tiene que evitar esas combinaciones. No se hizo recorrido exhaustivo.
- **Atornillar la base a la mesa.** Extendido de lado, el momento (unos 1,5 N·m) supera al que la sujeta (unos 1,2). Estimación a mano.
- El servo de la garra queda bloqueado apretando (700 mA): en uno real calienta.
- El mazo de la base se dobla a 8,8 mm de radio (mínimo 12) con la base a -90°. No se tendieron cables físicos por brazo y garra; las conexiones eléctricas sí están.
- Los acoples sustituyen a las bielas: la física no resuelve el lazo cerrado. La manivela es una aproximación lineal del yugo (error de unas 0,5 mm).
- Faltan tornillos, tuercas, arandelas y los soportes del condensador y del fusible. No se comprobó el orden de armado.
- Los casquillos, rodamientos y servos son formas sencillas. Medidas de DS3225 y DS3235 de hojas y tiendas: medir los reales.
- Fabricación: las placas salen en 3 ejes, pero los agujeros roscados en cantos piden otra sujeción; la muñeca, tres; el vástago del émbolo, torno; la rótula de la falange proximal se compra aparte.

## Zonas lisas para grabar
Coordenadas en el mundo con las juntas a cero (brazo vertical, antebrazo hacia +X).

| Pieza | Id | Cara | Centro | Tamaño |
|---|---|---|---|---|
| Brazo, placa A | `p_16c58493` | exterior, normal +Y | (0, 35,5, 133) | 15 en X por 60 en Z |
| Brazo, placa B | `p_7470acd4` | exterior, normal -Y | (0, -35,5, 133) | 15 en X por 60 en Z |
| Antebrazo, placa A | `p_68c312fa` | exterior, normal +Y | (48, 18,95, 202) | 60 en X por 15 en Z |
