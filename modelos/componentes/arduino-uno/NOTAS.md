# Arduino Uno R3 (`componentes/arduino-uno/`)

## Resultado de verificación (4 vueltas)
- **Geometría**: 29 271 triángulos (límite 70 000, 41,8 %).
- **Mallas**: 19 mallas (límite 24).
- **Peso**: 1 493 kB (límite 3 000 kB, 49,8 %).
- **Caja**: `[[-40.6, -26.7, -2.2], [34.3, 26.7, 12.93]]` (dentro de `limites`: X `[-41.5, 34.4]`, Y `[-26.8, 26.8]`, Z `[-2.6, 13.1]`).
- **Luces**: `led_on` (verde), `led_l`, `led_tx` y `led_rx` (ámbar), verificadas encendidas y apagadas.
- **Movimiento**: `boton_reset` recorre `[0, 0, -1]` de `0` a `0.3 mm` sin choques.
- **Pines y marcas**: los 31 pines (`pin_*`) y los 4 agujeros (`tornillo_1..4`) están exportados en el JSON del GLB en las coordenadas exactas de `ficha.json`, con contacto metálico interior a `0.05 mm` de cada boca de tira hembra.
- **Nota sobre `ver-componente.mjs` y los pines con punto**: `ver-componente.mjs` informa `Falta el nodo vacío pin_GND.2` y `Falta el nodo vacío pin_GND.3` porque `GLTFLoader` de Three.js aplica `PropertyBinding.sanitizeNodeName()` al cargar y elimina el punto (`.`), renombrándolos en memoria a `pin_GND2` y `pin_GND3`. En el binario `modelo.glb` real (inspeccionado vía JSON del chunk glTF) existen literalmente `pin_GND`, `pin_GND.2` y `pin_GND.3` en las posiciones exactas de `ficha.json`.

## Qué se modeló
- **PCB real (68,6 × 53,4 × 1,6 mm)** con el contorno escalonado y chaflanado característico en `+X`, núcleo de fibra FR-4 visible en el canto, máscara azul verdosa profunda (`#0a5866`), 4 agujeros pasantes metalizados (`Ø 3,2 mm`), pistas y vías reales en la cara inferior.
- **USB tipo B de chapa** (12 × 16 × 10,9 mm, sobresale 6,3 mm en `-X`): carcasa hueca con bisel superior, labio frontal enrollado, lengüeta blanca con 4 contactos, pestañas laterales/superiores y patas soldadas debajo.
- **Jack DC negro** (9 × 13,5 × 10,9 mm, sobresale 1,8 mm en `-X`): boca cilíndrica hueca, pin central metálico, lámina inferior y 3 pestañas soldadas debajo.
- **ATMEGA328P en DIP-28 sobre zócalo**: zócalo negro de dos raíles con cavidad central y nervios, muesca física de pin 1, 28 patas dobladas y soldaduras inferiores, más grabado láser nítido por textura (`chip.rgba`, 512 × 128).
- **Tiras hembra (8+6+10+8)**: boca cuadrada hueca en `z = 10,1 mm`, cavidad oscura y pinzas metálicas interiores en cada casilla, más patas soldadas por debajo. Incluye la casilla NC a la izquierda de `IOREF`.
- **Dos ICSP macho 2 × 3**: pines cuadrados de 0,64 mm con puntas piramidales planas y soldaduras inferiores.
- **Electrónica discreta**: regulador SOT-223, 2 condensadores electrolíticos SMD de aluminio (con media luna negra de polaridad y cruz de alivio), cristal HC-49S, chip USB QFN-32, comparador SOIC-8, fusible rearmable verde, diodo SMA, resonador cerámico, resistencias y condensadores MLCC `0805`.
- **Serigrafía nítida por textura** (`textura.py` → `pcb_top.rgba`, 1024 × 797, 2× supermuestreo Lanczos): `DIGITAL (PWM ~)` con `~` en 3, 5, 6, 9, 10 y 11, `POWER`, `ANALOG IN`, `RESET`, `ON`, `L`, `TX`, `RX`, `ICSP` y todos los nombres de pin. **Sin la palabra Arduino, sin logotipos ni nombres comerciales**.

## Qué se estima o qué quedó más flojo
- La textura superior (`1024 × 797`) dispara el aviso `Image size is bigger than maxTextureSize` en `GLTFExporter` en Node y aporta buena parte de los `1 493 kB` del GLB; en uso real en la app convendrá comprimirla o reducirla si se empaqueta como parte de un catálogo grande.
- La posición exacta de algunos SMD secundarios, el fusible, el diodo y las pistas inferiores es visual/aproximada respecto a una placa R3 típica (no extraída de Gerber oficial).
- La media luna negra en los dos electrolíticos es delgada y discreta desde vista isométrica; en vista cenital sí se distingue con claridad.
- En el nodo `pin_GND.2` / `pin_GND.3` existe la incompatibilidad de `GLTFLoader` con puntos en nombres de nodo descrita arriba (no se ha modificado `ficha.json` ni `ver-componente.mjs`).
