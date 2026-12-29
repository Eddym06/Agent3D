# Electrónica del conjunto

**Cuándo:** el diseño lleva una placa que mueve o muestra algo, y quieres ver si funciona con su programa real. Hay placas Arduino, ESP32 y STM32, servos, pantalla LCD 1602, portapilas, motor 130, motor TT con reductora, controlador L298N y diez sensores, con un LiDAR. Calcula tensiones, corrientes, potencia y temperatura estimada de cada pieza. No calcula ruido ni interferencias; para picos y transitorios, `transient`.

## Pasos
1. `electronics(do="catalog")` da la lista entera, y con `types: ["servo_sg90", "hc_sr04"]`, la ficha de esos: qué es cada pin, su tensión, dónde está el origen y hacia dónde mira. No inventes pines.
   Si la placa ya está en KiCad: `electronics(do="import_board", path="placa.kicad_pcb")`, con el archivo en una carpeta permitida; la persona puede soltar en la ventana el `.kicad_pcb` y el `.kicad_sch` juntos. Lee la placa y su esquema si está al lado, mete la pieza con su contorno y grosor y las conexiones; `unmodeled` lista lo que no sabe simular (un transistor no se adivina). Repítelo con la placa cambiada: conserva el programa y los cables de fuera y dice qué cambió. Los resistores, condensadores, bobinas, diodos y LED entran con su valor y se simulan, con su potencia y su temperatura.
   En una placa importada, `electronics(do="figures")` lista las cifras supuestas: léelas en la hoja de datos y guárdalas con `url` y `page`; nunca de memoria.
2. `electronics(do="apply")` monta todo **de una vez**: `components`, `wires` (`{"from": "uno.D9", "to": "servo.SIG"}`) y `programs`. Lee `warnings` y arréglalos antes de seguir. Si ya hay placa importada, `electronics(do="board_check")` es un borrador de lo que aguantan pistas, vías y zonas: resistencia, caída, calor y avisos; no mira antenas, interferencias, impedancia ni señales rápidas.
   ```json
   {"do": "apply",
    "components": {"uno": {"type": "arduino_uno"}, "pilas": {"type": "battery_aa_4"},
                   "servo": {"type": "servo_sg90", "drives": {"joint": "j_1a2b3c4d", "scale": 1, "offset": -90}},
                   "ojo": {"type": "hc_sr04", "pose": {"position": [0, 60, 40], "quat": [-0.7071, 0, 0, 0.7071]}}},
    "wires": {"s": {"from": "uno.D9", "to": "servo.SIG"}, "v": {"from": "pilas.POS", "to": "servo.VCC"},
              "g": {"from": "pilas.NEG", "to": "servo.GND"}, "masa": {"from": "pilas.NEG", "to": "uno.GND"},
              "v2": {"from": "uno.5V", "to": "ojo.VCC"}, "g2": {"from": "uno.GND", "to": "ojo.GND"},
              "t": {"from": "uno.D7", "to": "ojo.TRIG"}, "e": {"from": "uno.D8", "to": "ojo.ECHO"}},
    "programs": {"uno": {"files": {"main.ino": "#include <Servo.h>\nvoid setup(){}\nvoid loop(){}"}}}}
   ```
   `components` y `wires` son diccionarios: la clave es el nombre que tú elijas. Sin girar, un HC-SR04 mira hacia arriba (+Z); el giro del ejemplo, -90° en X, lo pone a mirar hacia +Y.
3. Un servo mueve una junta con `drives`: valor de la junta = `scale` × ángulo del servo + `offset`. La junta tiene que existir (`joints(do="list")`) y tener bien puestos sus límites.
4. `firmware(do="compile")` y corrige lo que diga ([firmware](firmware.md)).
5. `electronics(do="start")` enciende: el programa corre en un emulador, a la par que la física. Sujeta la base con `anchors` si ninguna junta la une al suelo.
6. `electronics(do="read")` con `seconds` deja pasar el tiempo y dice qué ocurrió. Compara `during` con lo que debía hacer el programa: `angle_min` y `angle_max` del servo, los textos de `screens` y lo que salió por `serial`. Si te preguntan qué se calienta, `electronics(do="thermal")` pinta la escena como una cámara térmica y da las piezas más calientes: déjalo correr unos segundos antes con `read` y di que es una estimación al aire, sin disipador.
7. `motion_live(do="control")` pausa, reinicia o apaga.

**Piezas básicas:** `resistor`, `led`, `button`, `potentiometer`, `capacitor_electrolytic`, `diode_1n4007`, `npn` (2N2222A) y `mosfet_irlz44n` tienen cuerpo propio y se colocan con `pose` como los demás. Se manejan en marcha con `apply`: `closed` 1 aprieta el botón, `position` de 0 a 1 gira el potenciómetro. LED con su resistencia (220 Ω a 5 V); botón de un pin con `INPUT_PULLUP` a GND, y sus patas 1 y 2 son la misma: usa 1 y 3.

**Alimentación:** cada componente necesita su tensión **y** la masa unida a la de la placa. Sin masa común, la señal no llega. En un Uno el I2C son A4 (SDA) y A5 (SCL).

**Placas:** ejecutan su programa `arduino_uno`, `arduino_nano`, `arduino_mega`, `esp32_devkit_v1`, `esp32_cam`, `esp32_s3_devkitc`, `esp32_c3_supermini` y `stm32_bluepill`. Las demás (Leonardo, Uno R4 y las ESP32-P4) se montan y se cablean, pero dan el aviso `cannot_run`: prueba la lógica en una de las otras y dilo.

**ESP32:** se programa en C++ de Arduino (`ledcAttach(pin, 50, 14)` y `ledcWrite` para un servo). Los pines se llaman GPIO18, como en la ficha. El I2C es GPIO21 (SDA) y GPIO22 (SCL), o GPIO8 y GPIO9 en S3 y C3. Trabaja a 3,3 V: `over_voltage` avisa de lo que le llega a 5. Para otro puerto serie usa `Serial1.begin(velocidad, SERIAL_8N1, RX, TX)`: el emulador no entrega lo que llega por Serial2. Tarda unos 0,4 s en arrancar y hasta 3 s en unirse al Wi-Fi: deja correr con `read` antes de pedirle nada. Wi-Fi: `WiFi.begin("Agent3D", "agent3d-taller")`, red simulada sin salida a internet; pide su página con `firmware.send` y `http: "GET /servo?a=90"`. Bluetooth: `ble` vacío lista los valores, `"UUID"` lee y `"UUID 5a"` escribe. Si falta el compilador o el emulador, el error dice `chip` y cuánto pesa: `firmware.install_tools` con `esp32: true` y ese `chip` (unos 160 MB, con permiso).

**STM32 Blue Pill (`stm32_bluepill`):** C++ de Arduino con `Servo.h` y `Wire.h`. Los pines se llaman PA8 o PB9. I2C en PB7 (SDA) y PB6 (SCL); `Serial` sale por PA9 y PA10; otro puerto, `Uart Serial2(PA3, PA2)`. Miden tensión PA0 a PA7, PB0 y PB1, a 3,3 V. El LED es PC13 y luce en bajo. `pulseIn()` devuelve 0 en los pines 8 a 15, también en la placa real: usa PA0 a PA7 o PB3 a PB7. Sin USB, CAN ni SPI. Si falta, `firmware.install_tools` con `stm32: true` (94 MB, con permiso).

**Sensores:** ven las piezas del conjunto, y el programa los lee como a los de verdad. Colócalos con `pose` o `part`: `sensor.eye` dice por dónde miran. En `read`, cada uno cuenta qué ve; compáralo con lo que leyó el programa.
| Tipo | Se lee con | Ojo |
|---|---|---|
| `hc_sr04` | TRIG y ECHO, `pulseIn` | No ve lo girado ni lo blando; haz de unos 30° |
| `sharp_gp2y0a21` | `analogRead` | De 10 a 80 cm; más cerca engaña |
| `ir_obstacle_fc51`, `line_tcrt5000` | digital | Dependen del color de la pieza |
| `pir_hc_sr501` | digital | Aquí salta con cualquier pieza que se mueva |
| `dht22`, `light_ldr` | un hilo; analógica | Lo que miden se pone en `props` |
| `imu_mpu6050` | I2C 0x68 | Nace dormido: escribe 0 en 0x6B. Pégalo a la pieza con `part` |
| `limit_switch` | `INPUT_PULLUP` | COM a GND, NO al pin; apretado se lee 0 |
| `lidar_d500` | serie, 230400 | Solo por D0; tramas de 47 bytes |

**Pilas:** `props: {"config": "serie" | "paralelo" | "mixto"}` en `battery_aa_2` y `battery_aa_4`. Serie suma volts; paralelo suma duración; mixto (4) da 3 V y dura el doble. `charge` empieza con las pilas gastadas: prueba con 20 para ver si el montaje aguanta. Une NEG con el GND de la placa.

**Motores:** nunca de un pin a un motor. Con `driver_l298n`: OUT1 y OUT2 al motor, IN1 e IN2 mandan el sentido y PWM en ENA la velocidad. Pierde de 1,5 a 4 V: con 3 V no mueve nada. Con 4 pilas pon `regulator: 0` y une su pin 5V al 5V de la placa. `drives` de un motor lleva `scale` = 1 / reducción. Para ruedas, `motor_tt`: ya lleva la reductora y su `scale` es 1. El motor 130 solo gira, no empuja.

**Un aparato sin cable USB:** el Uno y el Mega piden de 7 a 12 V por VIN, así que 4 pilas AA (6 V) no bastan. Pon 6 en serie (`battery_aa_4` y `battery_aa_2`: POS de una a NEG de la otra) para VIN y para el 12V del L298N, y limita el PWM para no pasar de los 6 V del motor. Los servos, a unos 5 V que no salgan de la placa. Todas las masas juntas.

**Dentro del diseño:** el servo, el motor, los portapilas y el L298N existen en ForgeDown con su peso, sus agujeros y su eje: `use s = biblioteca.servo_mg90s`. Diseña el soporte a su medida, une lo que mueve a `s.brazo`, y en `apply` da `part` (la pieza del cuerpo) y `drives` a la junta `s.giro` con `offset` -90. `forge(do="learn", topic="servo_mg90s")` enseña sus puntos de montaje.

**Falta un componente:** créalo tú. En `apply`, `types: {"servo_mg996r": {ficha}}`, copiando la ficha de uno parecido del catálogo y cambiando nombre, medidas, pines y cifras. `kind` elige la lógica (servo, motor, battery, driver o sensor; en un sensor, `device` elige qué siente): no se escribe código. Cada cifra lleva `source` con la dirección de la hoja, o `assumed`. Vive en el proyecto y se dibuja como una caja con sus medidas. Si ninguna `kind` sirve, dilo y para.

**Dónde se dibuja:** sin `part` ni `pose`, delante del conjunto. Con `part` y `pose`, pegado a esa pieza y en sus ejes. Solo con `part`, la pieza del STEP ya es su forma. El origen de cada modelo lo explica `about` en el catálogo.

## Un circuito sin placa
- `electronics(do="transient")`: piezas sueltas en el tiempo (un RC, un MOSFET con su motor), con temperatura y rotura. Sus piezas son los `devices` del catálogo.
- `electronics(do="spice")`: el circuito escrito en SPICE, con ngspice. Entero en `netlist`, con sus `.model`; no lee otros archivos. Úsalo para comprobar una cuenta, un filtro o una fuente conmutada.

## Probar fallos
Con el montaje encendido:
- **Cable suelto:** `electronics(do="apply")` con `remove`. El servo afloja y el programa sigue. Vuelve a unirlo con `wires`.
- **Servo atascado:** sujeta la pieza con `motion_live(do="pull")`. Con `stalled: true` empuja al máximo y `current_mA` sube.

## Errores comunes
- **Leer una sola vez al final:** con `seconds: 5` un servo que va y vuelve puede acabar donde empezó. Mira `during`.
- **`servo.write(90)` no da 90° exactos:** la biblioteca Servo usa pulsos de 544 a 2400 µs y este servo de 500 a 2500. Usa `servo.attach(9, 500, 2500)`, o ajusta `pulse_min` y `pulse_max` al servo real.
- **Dar la corriente como medida:** sale del par en la física y de dos valores supuestos. Sirve para ver que sube, no para elegir una fuente.
- **Servos y motores a 5V de la placa:** el USB da unos 500 mA. `usb_overload` avisa si se pasó. Usa pilas.
- **Dar el montaje por acabado sin cablearlo:** las conexiones son solo eléctricas. Tiende los cables de verdad con `cables(do="lay_circuit")`, por lo más discreto.
- **Varios cables al mismo pin:** aquí se puede; en una placa real no caben. Avisa de que hará falta una protoboard o una regleta.
- **Cambiar el programa y no volver a encender:** `stale: true` dice que sigue corriendo el anterior.

## Comprobar
`warnings` vacío, el texto esperado en `screens`, cada servo en su ángulo sin `stalled`, y la junta (`joints`) con el valor que toca. Después `agent_look`. Nunca digas que el montaje real es seguro: di qué se probó y qué no.
