# Raspberry Pi Pico y Arduino Leonardo

Los dos compilan con `arduino-cli` y mueven los mismos componentes, circuito y física que un Uno. Es un cálculo aproximado, no una certificación.

## Raspberry Pi Pico (RP2040)
Está como chip suelto, `chip_rp2040`, con los pines GP0 a GP28. Se alimenta a 3,3 V por `VCC`. Falta la placa con su figura 3D.

**Qué hace falta.** `firmware.install_tools` con `pico: true`: 272 MB, 0,52 GB en disco, en `.tools/pico`. Si el Arduino de la persona ya tiene el soporte de Earle Philhower, se usa ese y no se toca. Se baja todo de sus autores y se recorta aquí; no hay copia nuestra. Versiones y sumas, en `firmware/pico.lock.json`. Solo en Windows.

**Cómo está hecho.** `firmware/host/pico.mjs` envuelve `rp2040js` (Wokwi, MIT) con la misma interfaz que `avr.mjs`. Corregido por fuera:
- Las máquinas PIO iban con el reloj del PC, y el servo no salía: `pico_pio.mjs` las lleva con el del chip.
- Si nadie contesta en I2C, el emulador no lo decía y el programa se quedaba esperando.
- Al reiniciar por programa, la alarma del perro guardián saltaba sin parar.

**Comprobado** (`tests/electronics/test_pico.py`): servo a ±5 µs y brazo donde toca, pantalla por I2C, ultrasonidos a 800 mm (±1,5 %), DHT22, MPU-6050, LiDAR a 230 400 baudios por `Serial1`, divisor y PWM filtrado leídos por el circuito, interrupciones, botón, EEPROM y reinicio. De C++ a mover el brazo. Sola, va de 10 a 12 veces más deprisa que el tiempo real en este PC.

**Lo que no hace.** Un solo núcleo (`setup1()` no corre), sin SPI, Wi-Fi ni Pico 2. El consumo es supuesto: 25 mA.

## Arduino Leonardo (ATmega32U4)
`firmware/host/leonardo.mjs`, sobre el mismo `avr8js` del Uno. `Serial` pasa por su USB, con un ordenador simulado que abre el puerto. Usa el compilador de Arduino de siempre.

**Comprobado** (`tests/electronics/test_leonardo.py`): tabla de pines contra la del núcleo de Arduino, USB, servo, pantalla, PWM del temporizador 4, analógicos (también en D4), interrupción, botón y EEPROM. Sola, 1,9 veces el tiempo real.

**Lo que no hace.** Teclado y ratón por USB, ni SPI.

**Nada de esto se ha comparado con una placa real.**

## Las que se quedan fuera (mirado el 29-12-2026)
- **ESP8266:** el único emulador libre encontrado, `digitake/esp8266-emulator`, no tiene conversor ni I2C, ni forma de unirle el circuito. Leído, no ejecutado.
- **Arduino Uno R4:** Renode imita su procesador, pero no el conversor ni el USB. Según su documentación y su código; no se ha ejecutado.
