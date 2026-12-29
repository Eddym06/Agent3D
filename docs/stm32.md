# STM32: programas en C++ dentro de Agent3D

La Blue Pill (STM32F103C8) y la Black Pill (STM32F401CC y F411CE) se compilan con `arduino-cli` y el soporte oficial de stm32duino, corren en `STM32-Bluepill-emu` y `stm32-emu` (WebAssembly, MIT, del mismo autor) y mueven los mismos componentes, circuito y física que un Arduino o una ESP32. Es un cálculo aproximado, no una certificación.

## Qué hace falta
`firmware.install_tools` con `stm32: true`: 105 MB, 450 MB en disco. Todo queda en `.tools/stm32`, `.tools/stm32-bluepill-emu-1ac029b` y `.tools/stm32-emu-2.1.0`, con su propia carpeta de datos: no cambia el Arduino de la persona, y si su Arduino ya tiene el soporte de STM32 se usa ese. Versiones y sumas, en `firmware/stm32.lock.json`.

El compilador es el de xPack recortado (`firmware/stm32.py` dice qué se queda), de nuestra publicación en GitHub. Si no se puede bajar, `official: true` baja el oficial, 323 MB, y lo recorta al descomprimir: quedan los mismos archivos. El programa sale idéntico byte a byte con el recortado, con el oficial recortado y con el completo. Para rehacer el paquete: `scripts/compiladores/stm32.py`. Fuera de Windows lo sigue instalando arduino-cli, entero (3 GB).

La carpeta de Agent3D no puede estar muy honda: con unas 100 letras de ruta, GCC pasa de las 260 de Windows y no encuentra sus cabeceras.

## Placas
`stm32_bluepill` es la placa con su figura. `chip_stm32f103`, `chip_stm32f401` y `chip_stm32f411` son los chips sueltos, que se alimentan a 3,3 V por VCC: valen para una placa de KiCad propia y, hasta que tenga su figura, para la Black Pill entera.

## Cómo está hecho
- `firmware/host/stm.mjs`: la Blue Pill, con la misma interfaz que `avr.mjs` y `esp.mjs`. Usa solo el WebAssembly del emulador y no su `emulator.js`, que escribe en una dirección de memoria pensada para una demo suya.
- El emulador cuenta una instrucción como un ciclo de 72 MHz. `micros()`, `delay()` y los temporizadores salen exactos entre sí; el tiempo de cálculo de un programa largo, no.
- Los flancos del PWM por hardware no los da el emulador: se calculan leyendo los registros del temporizador.
- Corregido por fuera: lecturas I2C de tres o más bytes, reinicio por `NVIC_SystemReset()` y los pines del depurador (PA15, PB3 y PB4).
- En Windows, una ruta del compilador pasa de 260 letras: se le da la ruta limpia con `-isystem`.

### La Black Pill (`firmware/host/stm4.mjs`)
- Corre de 24 en 24 instrucciones y, tras cada cambio de un pin, vigila 200 µs las escrituras en los puertos: no se pierde ni un pulso de `shiftOut`.
- El emulador tira el resto de cada cuenta de temporizador y no pasa de 100 por aviso. Aquí se lleva la cuenta de verdad y se le corrige; sin eso, un servo iba un 27 % mal y `tone` diez veces lento.
- El reloj de `millis()` se avisa a su hora exacta; si no, `micros()` daba saltos de 1 ms.
- Cuenta ciclos con las esperas de la memoria: unos 2,5 por instrucción. Alargarlos haría correr más la simulación, pero el DHT22 deja de leerse.
- `EEPROM` se conserva al reiniciar por programa o con el botón; se pierde al apagar la simulación.

## Comprobado (`tests/electronics/test_stm32.py`)
Biblioteca `Servo` a ±5 µs y brazo donde toca; pantalla por I2C; ultrasonidos a 800 mm (±1,5 %); DHT22; MPU-6050; LiDAR a 230 400 baudios por el segundo puerto; divisor de 1650 mV leído en 1649; PWM filtrado; flancos contados por interrupción; botón con resistencia interna; reinicio. Interrupciones de temporizador a 1 kHz. De C++ a mover el brazo con el compilador de verdad. Lo mismo en las tres placas; en la Black Pill, además, `shiftOut`, `tone`, decimales y EEPROM, medidos a mano. Velocidad en este PC: la Blue Pill, 1,4 veces el tiempo real sola y 0,9 con circuito; la Black Pill va a cámara lenta, entre 0,2 y 0,4 veces con el equipo cargado. **Nada comparado con una placa real.**

## Lo que no hace
- USB, CAN y SPI: sin conectar. Otras STM32, no: `stm32-emu` dice cubrir 54, pero cada una hay que probarla.
- La Blue Pill no conserva la EEPROM: su emulador no deja ver lo que se escribe en su memoria. Ya no se cuelga.
- `Wire` se contesta a sí mismo en la dirección 1, que es la que Arduino da a la propia placa.
- `Serial` sale por PA9 y PA10, no por el USB.
- `pulseIn()` devuelve 0 en los pines 8 a 15 de cada puerto: es un fallo del soporte 3.1.0 (guarda la máscara del pin en 8 bits), también en la placa real.
- Añadir o quitar un aparato I2C en marcha reinicia la placa.
- Qué pines aguantan 5 V está marcado como supuesto.
