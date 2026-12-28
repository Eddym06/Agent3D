# Encargo: tanda 3, componentes electrónicos

Sigue la skill `modelos/.agents/skills/componentes-electronicos/SKILL.md`, con sus `references/` y `plantillas/`, en todo lo que toca al **modelo 3D**. Léela entera antes de empezar.

**Lo que pide el dueño: que sean realistas y lo mejor posible.** Quien tenga la pieza real en la mano tiene que reconocerla al instante y echar en falta casi nada. Ante la duda entre rápido y bien, bien.

## Reglas
- Para cada pieza busca **varias fotos y un plano acotado** (suele estar en el PDF de su hoja de datos) y compáralos con tu lámina en cada vuelta. **Tres vueltas como mínimo**; cuatro en las piezas con mucho detalle.
- Toca solo `modelos/componentes/ID/` de las piezas de tu lote. No toques `backend/`, `frontend/`, `docs/`, el kit común ni otras carpetas. Si el kit te queda corto, pon lo que falte dentro de tu carpeta.
- **Solo el modelo y sus datos.** La lógica y la ficha de la aplicación se hacen después: no crees nada en `library/` ni ejecutes `scripts/componente.py`.
- Cada carpeta lleva `ficha.json` (la del modelo), `modelo.mjs`, `modelo.glb`, `NOTAS.md`, `vistas.jpg` y `detalle.jpg`.
- Milímetros, `+Z` arriba. Un nodo vacío `pin_NOMBRE` en la punta de cada pin, con el nombre que trae serigrafiado el módulo real y en su orden real. Agujeros de montaje huecos y en su sitio exacto, con su marca `tornillo_N`.
- Lo que se mueve va en su nodo (`eje`, `brazo`, `rotor`, `aspas`, `embolo`, `palanca`, `tecla_N`...). Lo que se enciende, con un material de nombre propio.
- Como mucho 30 000 triángulos, 12 mallas y 900 kB por pieza.
- Sin marcas, logotipos ni nombres comerciales. La referencia de un chip sí va. La serigrafía de los pines, completa y legible.
- Nunca inventes una cifra ni una dirección. Cada medida con su `source` real o marcada como estimada. Sin descargar ni guardar nada de internet; puedes leer páginas.
- En `NOTAS.md`, además de lo del modelo, un apartado **Electrónica** con lo que hará falta para simularla, con fuente: tensiones, corrientes, orden de pines, protocolo y dirección I2C, curva o fórmula de la señal, pasos o impulsos por vuelta, par, rpm, caudal, fuerza, peso.
- `node modelos/ver-componente.mjs modelos/componentes/ID/modelo.glb` debe decir **CUMPLE**. Abre y mira las dos láminas en cada vuelta, anota los tres peores defectos y corrígelos.
- Termina una pieza antes de empezar la siguiente. Si una ya tiene su `NOTAS.md`, está hecha: sáltala.
- No preguntes nada, no uses subagentes, no instales nada, no hagas commit. Cierra solo lo que abras.
- Al acabar el lote, escribe `modelos/componentes/INFORME-tanda-3-lote-N.md`: por pieza, direcciones de fotos y planos, triángulos, mallas, kB, cuánto tardaste y lo más flojo que le queda.

## Pines y electrónica: lo más importante
**El dueño exige que pines, electrónica y lógica sean correctos y oficiales, sobre todo en los encoders.**
- La fuente es la hoja o el plano del **fabricante** (del módulo, o del chip que manda: sensor Hall, driver, sensor I2C). Una tienda o un blog no bastan como única fuente.
- Si no existe documento del fabricante (módulos genéricos), dilo con esas palabras en `NOTAS.md`, coteja al menos **dos fuentes independientes** y marca el dato como `assumed`. Si no coinciden, escribe las dos versiones; no elijas en silencio.
- Cada pin: nombre serigrafiado, posición contada desde un punto reconocible, color del cable si lo hay, qué es y a qué tensión.
- En los encoders, además: tipo (Hall o mecánico), canales A y B y su desfase, cuál adelanta en cada sentido de giro visto desde el eje, impulsos por vuelta del eje del motor **y** del eje de salida (con la relación de reducción exacta), cuentas en x1, x2 y x4, salida (colector abierto o push-pull, con o sin pull-up) y tensión de alimentación.

## Lotes

### Lote 1: movimiento
| ID | Qué es |
|---|---|
| `motor-n20-encoder` | Micromotor reductor N20 con encoder magnético: caja de latón con sus engranajes a la vista, eje en D, disco magnético, placa trasera y conector de 6 pines |
| `motor-jgb37-520` | Motorreductor JGB37-520 de 12 V con encoder: reductora de 37 mm con sus tornillos, eje en D de 6 mm, motor 520, encoder trasero y cable de 6 hilos |
| `driver-a4988` | Módulo de driver paso a paso A4988 con su potenciómetro de ajuste, las dos tiras de 8 pines y el disipador |
| `motor-brushless-2212` | Motor brushless 2212 de rotor exterior, con bobinas visibles, eje, cruceta de montaje y tres cables |
| `esc-30a` | Controlador ESC de 30 A para el brushless: funda, cables de potencia, tres cables de motor y conector de señal de 3 pines |
| `ventilador-4010` | Ventilador axial de 40 x 40 x 10 mm de 5 V, con aspas, soportes del cubo y agujeros |
| `bomba-agua` | Minibomba sumergible de corriente continua de 3 a 6 V, con entrada, salida y cables |
| `solenoide-jf0530b` | Solenoide de empuje y tiro JF-0530B con armazón, bobina, émbolo y muelle |

### Lote 2: sensores pedidos
| ID | Qué es |
|---|---|
| `encoder-ky040` | Módulo de encoder rotativo KY-040 con pulsador |
| `joystick-ky023` | Módulo de joystick de dos ejes con pulsador; los dos ejes se mueven |
| `celda-carga-5kg` | Célula de carga de barra de 5 kg, con sus agujeros roscados, resina, flecha y cuatro cables |
| `hx711` | Módulo amplificador HX711 |
| `ina219` | Módulo sensor de corriente y tensión INA219 con su resistencia de derivación y borna |
| `bmp280` | Módulo de presión y temperatura BMP280 |
| `ds18b20` | Sonda DS18B20 estanca: tubo de acero y cable de tres hilos |

### Lote 3: pendientes del plan
| ID | Qué es |
|---|---|
| `paso-a-paso-28byj48` | Motor paso a paso 28BYJ-48 de 5 V con sus orejas, eje plano y conector de 5 hilos |
| `driver-uln2003` | Placa de driver ULN2003 con sus cuatro LED y el conector del 28BYJ-48 |
| `rele-modulo` | Módulo de relé de 5 V de un canal con borna de tornillo y LED |
| `zumbador` | Módulo de zumbador pasivo |
| `oled-ssd1306` | Pantalla OLED I2C de 0,96 pulgadas, 128 x 64; la pantalla con material `pantalla` |

### Lote 4: humedad y ambiente
| ID | Qué es |
|---|---|
| `humedad-suelo-capacitivo` | Sensor capacitivo de humedad de suelo |
| `humedad-suelo-resistivo` | Sonda resistiva de horquilla con su placa comparadora |
| `dht11` | Módulo DHT11 de humedad del aire y temperatura |
| `sht31` | Módulo SHT31 de humedad del aire y temperatura, I2C |
| `gas-mq2` | Módulo de gas y humo MQ-2 |
| `nivel-agua` | Sensor de nivel o lluvia de pistas paralelas |
| `llama` | Módulo detector de llama |
| `microfono` | Módulo de sonido con micrófono electret y ajuste |

### Lote 5: robótica y comunicación
| ID | Qué es |
|---|---|
| `hall-a3144` | Módulo de efecto Hall |
| `vibracion-sw420` | Módulo de vibración SW-420 |
| `color-tcs34725` | Módulo de color TCS34725 |
| `teclado-4x4` | Teclado de membrana 4 x 4 con cinta de 8 pines; cada tecla en su nodo |
| `rfid-rc522` | Lector RFID RC522 |
| `gps-neo6m` | Módulo GPS NEO-6M con antena cerámica |
| `bluetooth-hc05` | Módulo Bluetooth HC-05 sobre placa base |
| `nema17` | Motor paso a paso NEMA 17 de 40 mm con conector |

### Lote 6: energía y pantallas
| ID | Qué es |
|---|---|
| `portapilas-18650` | Portapilas de dos celdas 18650 en serie |
| `lipo-2s` | Batería LiPo 2S con cables y conector de equilibrado |
| `regulador-lm2596` | Módulo reductor de tensión LM2596 con su potenciómetro |
| `cargador-tp4056` | Módulo cargador de litio TP4056 con protección y USB |
| `interruptor` | Interruptor basculante pequeño de panel; la palanca en su nodo |
| `neopixel-anillo` | Anillo de 16 LED direccionables; cada LED con su material `led_N` |
| `tm1637` | Módulo de 4 dígitos de 7 segmentos TM1637 |
| `rtc-ds3231` | Módulo de reloj DS3231 con pila de botón |
