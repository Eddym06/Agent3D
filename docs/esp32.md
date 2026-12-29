# ESP32: programas en C++ dentro de Agent3D

El programa de una ESP32 se compila con `arduino-cli`, corre en `esp-emu` (el emulador oficial de Espressif, en WebAssembly) y mueve los mismos componentes, circuito y física que un Arduino. Es un cálculo aproximado, no una certificación.

## Qué ejecuta
ESP32 clásico (DevKit V1 y CAM), S3, C3 y P4. Si la persona ya tiene el soporte `esp32` de Espressif en `arduino-cli` o Arduino IDE (probado con 3.3.11), se usa el suyo y no se toca. Si no, `firmware.install_tools` con `esp32: true` y `chip` (`esp32`, `esp32s3`, `esp32c3` o `esp32p4`) baja lo de ese chip a `.tools/esp32`:

| Chip | Descarga | En disco |
|---|---|---|
| ESP32 | 143 MB | 0,76 GB |
| ESP32-S3 | 165 MB | 0,82 GB |
| ESP32-C3 | 164 MB | 0,86 GB |
| ESP32-P4 | 174 MB | 0,88 GB |

El segundo chip solo trae lo que falta: del ESP32 al S3, 70 MB. El compilador es el oficial con archivos de menos (`scripts/compiladores/esp32.py`); lo demás viene del GitHub de Espressif. Solo en Windows: en los demás sistemas se pone desde Arduino IDE. Para el resto de la familia hace falta el oficial. El compilador del C3 y el P4 es un paquete nuevo **sin publicar**: hasta entonces se ofrece el oficial.

El P4 se compila para la versión 3 del chip (`ChipVariant=postv3`), la que imita el emulador; con la de serie no arranca. Un P4 real más antiguo necesita la otra.

## Cómo está hecho
- `firmware/host/esp.mjs`: la placa, con la misma interfaz que `avr.mjs`. Cada cosa que se enchufa es un aparato en el bus del emulador y se puede quitar en marcha. `esp_chips.json` dice los pines de cada chip; lo usa también `net.py`.
- **Con circuito**, el emulador corre trozos de 100 µs por delante. Cada cambio de pin lleva su hora y el circuito lo recibe entonces. Al revés, una tensión del circuito llega al conversor con 100 µs de retraso como mucho.
- **Con sensores que contestan a un pulso**, los mismos 100 µs. El ancho del pulso es exacto; el retraso solo afecta a cuándo empieza.
- Las resistencias internas y los puertos serie se leen de los registros del chip, porque el emulador no los cuenta.
- La imagen (4 MB casi vacíos) se guarda comprimida: unos 200 kB por programa.

## Wi-Fi
Hay una red simulada: `WiFi.begin("Agent3D", "agent3d-taller")`, nombre y clave inventados (`firmware/host/wifi.json`). Si el programa sirve una página en el puerto 80, el panel del montaje enseña «Abrir su página» y la IA la pide con `firmware.send` y `http: "GET /servo?a=90"`.

- El programa **no llega a internet ni a la red de casa**: cada conexión que abre se rechaza y se cuenta en `wifi.refused`. El proceso del emulador tampoco puede abrir conexiones.
- La puerta escucha solo en `127.0.0.1`, en un puerto libre, y rechaza peticiones con otro nombre de `Host`. A la página se le añade una regla que solo le deja hablar con su placa.
- Compilar con Wi-Fi tarda de dos a tres minutos la primera vez. Conectarse va casi a tiempo real: 5 s simulados en 5,5 s.
- Una placa por conversación: dos ESP32 no se ven entre sí. Sin HTTPS, sin MQTT hacia fuera y sin punto de acceso propio comprobado.

## Bluetooth
La placa se anuncia y se le habla con `firmware.send` y `ble`: vacío lista los valores, `"UUID"` lee uno y `"UUID 5a"` escribe en hexadecimal. Un solo teléfono a la vez, sin emparejar y sin avisos (`notify`). Comprobado en el ESP32 clásico, no en S3 ni C3.

El emulador necesita los símbolos del programa para el Bluetooth: `symbols.py` guarda un ELF recortado junto a la imagen.

## Velocidad, en este PC con Windows 11 (veces el tiempo real)
| Caso | Velocidad |
|---|---|
| ESP32 a 80 MHz, programa con esperas, solo la placa | 28–34 |
| ESP32 a 80 MHz, programa que no descansa nunca | 1,1–1,3 |
| ESP32 a 240 MHz, programa que no descansa nunca | 0,37 |
| S3, programa con esperas | 10 |
| S3, programa que no descansa nunca | 0,35: a cámara lenta |
| Con servo y física | 7,2 |
| Con circuito y PWM de 1 kHz | 3,2 |

Por eso se compila a 80 MHz. En el S3 el emulador sigue a 240 aunque el programa pida 80.

## Comprobado (`tests/electronics/test_esp32.py`)
Pulso del servo a ±5 µs y brazo donde toca; pantalla por I2C; ultrasonidos a 800 mm (±1,5 %); DHT22; MPU-6050; final de carrera con la resistencia interna; LiDAR a 230 400 baudios sin perder tramas; LED a 3,3 V; divisor de 1650 mV leído en 1649; PWM filtrado de 828 mV leído en 828; interrupciones; `ESP.restart()` y reinicio del montaje. Una página web servida por el programa mueve el servo y enciende un LED, y una escritura por Bluetooth mueve el servo. El P4: servo, pantalla, tensión y salida. De C++ a mover el brazo, en los cuatro chips. **Nada comparado con una placa real.**

## Lo que no hace
- **Serial2 no recibe**: `esp-emu` 1.6.0 pierde esos bytes en el ESP32 y en el S3. Aviso `deaf_serial`; con Serial1 y los mismos pines funciona, y en la placa real también.
- Cámara, tarjeta y SPI: sin conectar.
- La placa no gasta corriente propia, y un ESP32 real pide picos de cientos de mA.
- El conversor es ideal: el de verdad se tuerce cerca de 0 y de 3,3 V.
- S2, C6 y H2 no se ejecutan. En el P4, `Serial1` está sin probar, y no tiene Wi-Fi propio.
- Dos pines de la misma placa unidos por un cable directo: el circuito solo atiende a uno. Con una resistencia en medio, a los dos. Pasa también en Arduino.
