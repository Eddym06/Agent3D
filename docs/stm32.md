# STM32: programas en C++ dentro de Agent3D

La Blue Pill (STM32F103C8) se compila con `arduino-cli` y el soporte oficial de stm32duino, corre en `STM32-Bluepill-emu` (WebAssembly, MIT) y mueve los mismos componentes, circuito y física que un Arduino o una ESP32. Es un cálculo aproximado, no una certificación.

## Qué hace falta
`firmware.install_tools` con `stm32: true`: 94 MB, 380 MB en disco. Todo queda en `.tools/stm32` y `.tools/stm32-bluepill-emu-1ac029b`, con su propia carpeta de datos: no cambia el Arduino de la persona, y si su Arduino ya tiene el soporte de STM32 se usa ese. Versiones y sumas, en `firmware/stm32.lock.json`.

El compilador es el de xPack recortado (`firmware/stm32.py` dice qué se queda), de nuestra publicación en GitHub. Si no se puede bajar, `official: true` baja el oficial, 323 MB, y lo recorta al descomprimir: quedan los mismos archivos. El programa sale idéntico byte a byte con el recortado, con el oficial recortado y con el completo. Para rehacer el paquete: `scripts/compiladores/stm32.py`. Fuera de Windows lo sigue instalando arduino-cli, entero (3 GB).

La carpeta de Agent3D no puede estar muy honda: con unas 100 letras de ruta, GCC pasa de las 260 de Windows y no encuentra sus cabeceras.

## Cómo está hecho
- `firmware/host/stm.mjs`: la placa, con la misma interfaz que `avr.mjs` y `esp.mjs`. Usa solo el WebAssembly del emulador y no su `emulator.js`, que escribe en una dirección de memoria pensada para una demo suya.
- El emulador cuenta una instrucción como un ciclo de 72 MHz. `micros()`, `delay()` y los temporizadores salen exactos entre sí; el tiempo de cálculo de un programa largo, no.
- Los flancos del PWM por hardware no los da el emulador: se calculan leyendo los registros del temporizador.
- Corregido por fuera: lecturas I2C de tres o más bytes, reinicio por `NVIC_SystemReset()` y los pines del depurador (PA15, PB3 y PB4).
- En Windows, una ruta del compilador pasa de 260 letras: se le da la ruta limpia con `-isystem`.

## Comprobado (`tests/electronics/test_stm32.py`)
Biblioteca `Servo` a ±5 µs y brazo donde toca; pantalla por I2C; ultrasonidos a 800 mm (±1,5 %); DHT22; MPU-6050; LiDAR a 230 400 baudios por el segundo puerto; divisor de 1650 mV leído en 1649; PWM filtrado; flancos contados por interrupción; botón con resistencia interna; reinicio. De C++ a mover el brazo con el compilador de verdad. Velocidad en este PC: 1,4 veces el tiempo real sola y 0,9 con circuito. **Nada comparado con una placa real.**

## Lo que no hace
- USB, CAN y SPI: sin conectar. Solo la Blue Pill; no otras STM32.
- `pulseIn()` devuelve 0 en los pines 8 a 15 de cada puerto: es un fallo del soporte 3.1.0 (guarda la máscara del pin en 8 bits), también en la placa real.
- Añadir o quitar un aparato I2C en marcha reinicia la placa.
- Qué pines aguantan 5 V está marcado como supuesto.
