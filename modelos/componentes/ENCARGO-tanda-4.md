# Encargo: tanda 4, componentes más usados y antena de radio

Sigue la skill `modelos/.agents/skills/componentes-electronicos/SKILL.md` con sus `references/` y `plantillas/`. Léela entera: ahora obliga a **investigar en internet** y a **verificar la lógica**. Las reglas de `modelos/componentes/ENCARGO-tanda-3.md` (apartado «Reglas» y «Pines y electrónica») valen igual; léelas también.

**Que sean realistas y lo mejor posible.**

## Qué haces tú y qué no
Por cada pieza:
1. `modelos/componentes/ID/`: modelo, `ficha.json`, `NOTAS.md`, `vistas.jpg`, `detalle.jpg`. `ver-componente.mjs` debe decir CUMPLE.
2. `modelos/componentes/datos-oficiales/ID.json`: pines, cifras y protocolo con dirección abierta y cita exacta (`references/investigacion.md`). Ejecuta `scripts/verificar.py` de la skill si encuentras un Python en el equipo, y corrige lo que no aparezca.
3. En `NOTAS.md`, apartado **Lógica**: qué tiene que hacer según la hoja (conexiones internas, registros u órdenes, tiempos, fórmulas), qué librería usa la gente con ella, y los casos que hay que probar, también los de mal conectado.

No toques `backend/`, `frontend/`, `docs/`, el kit común ni carpetas de otras piezas. La ficha de la aplicación y la lógica las programo y pruebo yo con lo que dejes. No descargues librerías ni nada de internet (leer páginas sí), no instales, no hagas nada con git, no uses subagentes, no preguntes. Si una pieza ya tiene `NOTAS.md`, está hecha: sáltala.

## Lotes
### Lote 1
| ID | Qué es |
|---|---|
| `antena-nrf24l01` | Módulo de radio nRF24L01+ con amplificador y antena de látigo (PA+LNA), conector 2x4 |
| `nfc-pn532` | Módulo NFC PN532 con su antena de pistas en la placa e interruptores de modo (I2C, SPI, HSU) |
| `protoboard-830` | Protoboard de 830 puntos; anota exactamente qué agujeros están unidos. Un nodo `pin_` por agujero con su nombre de fila y columna; une la geometría para no pasar de 12 mallas |

### Lote 2
| ID | Qué es |
|---|---|
| `raspberry-pi-pico` | Placa Raspberry Pi Pico (RP2040) con sus 40 pines y USB |
| `esp8266-nodemcu` | Placa NodeMCU con ESP8266; di qué versión (ancho) y sus nombres D0..D8 con su GPIO |
| `driver-tb6612` | Módulo de driver doble de motor TB6612FNG |
| `driver-drv8825` | Módulo de driver paso a paso DRV8825 con disipador |

### Lote 3
| ID | Qué es |
|---|---|
| `pca9685` | Módulo de 16 canales PWM para servos PCA9685, I2C |
| `receptor-ir` | Módulo receptor de infrarrojos VS1838B; anota también el protocolo NEC del mando |
| `led-rgb` | Módulo LED RGB KY-016; di si trae resistencias y cuál es el común |

Al terminar tu lote escribe `modelos/componentes/INFORME-tanda-4-lote-N.md`: por pieza, fuentes, triángulos, mallas, kB, lo no encontrado y lo más flojo.
