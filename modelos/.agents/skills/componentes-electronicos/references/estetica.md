# Estética y criterio numérico para piezas reales

Las piezas se ven **a un palmo** junto a la placa principal y, a veces, con decenas a la vez en escena. El realismo no sale de «añadir más polígonos», sino de **materiales calibrados, huecos reales, biseles proporcionados y tipografía nítida**.

## 1. Biseles por tamaño (en mm)
| Escala de la pieza | Geometría recomendada | Radio / bisel | Segmentos |
|---|---|---|---|
| Micro (`< 1,5 mm`: SMD `0603`/`0805`, pads, pistas) | `BoxGeometry` / `PlaneGeometry` | `0` (sin bisel) | — |
| Pequeña (`1,5–5 mm`: bloques de tira, SOT, pulsador) | `cajaRedondeada` | `0,10–0,25 mm` | `1` (chaflán limpio) |
| Media (`5–25 mm`: borna, jack DC, condensador, carcasa servo) | `cajaRedondeada` / `ExtrudeGeometry` con `bevelEnabled` | `0,20–0,35 mm` | `1–2` |
| Grande (`> 25 mm`: PCB, portapilas, disipador) | `ExtrudeGeometry` / `cajaRedondeada` | `0,35–1,5 mm` (esquinas en planta) | `2–12` |

> Si usas `ExtrudeGeometry` con `bevelSize`, **resta `2 * bevelSize`** al ancho y largo de la `Shape` para no inflar la huella real. En cajas muy finas (`< 0,5 mm`), **no uses `RoundedBoxGeometry`**: usa `BoxGeometry` para evitar sombreado pellizcado.

## 2. Materiales PBR calibrados (para fondo claro y oscuro)
| Material | Color hex típico | `roughness` | `metalness` | Nota |
|---|---|---|---|---|
| Máscara PCB azul verdosa (placas) | `0x0a5866` | `0.55` | `0.08` | Profunda, nunca verde chillón. Con menos de 0,5 una placa grande se ve blanca de lado |
| Pistas bajo máscara | `0x167485` | `0.28` | `0.22` | Ligeramente más clara y satinada |
| Canto FR-4 (fibra de vidrio) | `0x9b8f64` | `0.78` | `0.02` | Siempre visible en sándwich |
| Serigrafía blanca | `0xe6e8eb` | `0.58` | `0.02` | Blanco roto; no se quema en claro |
| Estaño / pines / soldaduras | `0xd0d4da` | `0.20` | `0.92` | Reflejo nítido |
| Aluminio satinado (USB, electrolítico, cristal) | `0xc2c7ce` | `0.28` | `0.86` | Más cálido y menos espejo que el estaño |
| Latón / contactos / casquillos | `0xc59a45` | `0.28` | `0.88` | Engranajes, bujes, pestañas |
| Epoxi de chips (DIP, SOIC, QFN, SOT) | `0x24282f` | `0.42–0.48` | `0.06–0.08` | Nunca negro absoluto `#000` |
| Plástico negro (tiras, jack, zócalo) | `0x171a1f` | `0.68` | `0.03` | Mate |
| Cavidad oscura (interior de bocas) | `0x101317` | `0.88` | `0.10` | Da profundidad real a huecos |
| Cerámica MLCC (condensadores SMD) | `0xb8864d` | `0.36` | `0.08` | Contrasta contra `icBlack` |
| Disipador anodizado negro | `0x1b1e23` | `0.46` | `0.72` | Metal semimate |

## 3. Qué hace reconocible una pieza al instante
- **Huecos de verdad, no pegatinas negras**: una tira hembra tiene boca cuadrada hueca + fondo oscuro + pinza metálica dentro; un USB-B tiene carcasa de chapa hueca + lengüeta blanca + contactos; un jack DC tiene taladro cilíndrico + pin central.
- **Grosores y juntas reales**: la PCB es un sándwich (FR-4 de `1,5 mm` + máscara de `0,05 mm` en cada cara). En carcasas de dos piezas (servo, motor), marca una ranura oscura de `0,2–0,3 mm` en la junta.
- **Soldadura y anclaje**: todo componente pasante tiene menisco cóncavo de estaño en la cara opuesta (`addSoldadura`). Todo SMD tiene pads planos bajo sus terminaciones.
- **Tornillos y fijación**: en bornas y disipadores usa cabeza metálica con ranura oscura (`addTornilloPhillips`), nunca un cilindro liso.
- **Orientación de chips**: muesca física semicircular en el extremo de pin 1 (`DIP`, `zócalo`) o punto blanco/hendidura (`SOIC`, `QFN`).
- **Texto**: para etiquetas cortas en PCB sencillas basta `addSerigrafia` por trazos. En placas protagonistas con decenas de rótulos pequeños (como el Arduino Uno), genera una textura con `textura.py` (Python + Pillow al `2×` con Lanczos) y aplícala con `DataTexture` (`flipY = false`, `SRGBColorSpace`).

- **Cantos redondos**: el borde curvo de una `ExtrudeGeometry` queda a facetas. Discos, torretas y cubos van con `revolucionZ` o `cilindro`.

## 4. Dónde gastar triángulos y dónde no
- **Sí**: siluetas curvas que se ven en primer plano (contorno real de PCB, revoluciones de condensadores/electrolíticos, orejas de servo con ranura, muelles, carcasa de USB/jack, taladros metalizados).
- **No**: biseles en resistencias/condensadores `0603`/`0805` (usa `BoxGeometry`), tapas cilíndricas en cada vértice de letra, ni cajas sólidas ocultas bajo la placa.
- **Separación antiz-fighting** (desde la superficie de la máscara): pistas `+0.016 mm`, pads `+0.022 mm`, vías `+0.026 mm`, serigrafía `+0.036 mm`.
- **Referencia de presupuesto**: módulos pequeños/medios `≤ 30 000` tris y `≤ 12` mallas; una placa protagonista como el Uno queda cómoda en `~29 000` tris y `19` mallas (muy por debajo de su tope `70 000 / 24`).

## 5. Caso real: por qué el Arduino antiguo se veía mediocre
La función `uno()` (estaba en `models.ts`, ya quitada) tenía estos fallos concretos:
1. **Placa rectangular genérica (`#1f5a52`)**: no tiene el contorno recortado en `+X`, ni el canto FR-4 visible, ni pistas, ni vías, ni soldaduras en la cara inferior.
2. **Conectores macizos**: el USB es una caja gris con una tapa plana blanca delante; el jack DC es un cubo negro sin agujero ni pin central; las tiras hembra son un bloque negro con cuadritos `#050607` planos pegados encima (sin boca hueca ni contacto metálico).
3. **ATmega328P simplificado**: un bloque negro sin zócalo, sin muesca de pin 1, con barras sueltas por los lados en vez de 28 patas dobladas entrando en el zócalo.
4. **Faltan piezas clave**: no tiene condensadores electrolíticos de aluminio, regulador SOT-223, chip USB QFN, comparador SOIC-8, fusible rearmable, diodo SMA, dos ICSP `2×3`, ni resistencias/MLCC SMD.
5. **Solo dos LED y serigrafía escasa**: falta `~` en los pines PWM, `DIGITAL (PWM ~)`, `POWER`, `ANALOG IN`, `RESET`, `TX`, `RX`, `ICSP`, y el texto se dibuja sobre un `CanvasTexture` plano con `ATmega328P` en medio de la placa.

**Qué cambiamos en `modelos/componentes/arduino-uno/modelo.mjs`**:
- Contorno escalonado real en `+X` con sándwich FR-4 + máscara `#0a5866`, 4 taladros metalizados y cara inferior con pistas, vías y soldaduras cóncavas.
- USB tipo B hueco con labio enrollado y lengüeta blanca con 4 contactos; jack DC con taladro cilíndrico y pin central metálico.
- Tiras hembra con boca cuadrada hueca y contactos metálicos interiores a `0,05 mm` del nodo `pin_NOMBRE`, más dos ICSP `2×3` macho.
- ATMEGA328P en DIP-28 sobre zócalo con muesca física y etiqueta láser por textura (`chip.rgba`, `512 × 128`).
- Serigrafía completa nítida por textura (`pcb_top.rgba`, `1024 × 797`, supermuestreo `2×` Lanczos) sin marcas ni nombres comerciales.
- Cuatro LED con material propio (`led_on`, `led_l`, `led_tx`, `led_rx`) y `boton_reset` móvil sin colisión (`0,3 mm`).
