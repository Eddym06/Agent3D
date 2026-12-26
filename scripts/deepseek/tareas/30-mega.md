# Tarea 30: que la Arduino Mega ejecute su programa

Hoy corren la Uno y la Nano. Haz que corra también `arduino:avr:mega` (ATmega2560). Mira `plugins/firmware/host/avr.mjs`, `serve.mjs`, `devices.mjs`, `electronics/net.py` (`RUNS`) y `tests/firmware`.
- Memoria de 256 kB con salto largo (contador de 22 bits, `EIND` y `RAMPZ`), registros de entrada y salida extendidos, puertos A a L, temporizadores 0 a 5 con su PWM en los pines que tocan, cuatro puertos serie, ADC de 16 canales, I2C, SPI y sus interrupciones. Mira qué trae ya la biblioteca del emulador antes de escribir nada, y no la modifiques dentro de `node_modules`.
- Tabla de pines de la placa D0 a D53 y A0 a A15, con puerto y temporizador. Compruébala con la ficha y con el archivo del núcleo de Arduino, si está en el equipo.
- El LiDAR y los demás aparatos por serie deben poder ir en `Serial1`, `Serial2` y `Serial3`.
- La Uno y la Nano, igual que antes, también en velocidad.
No puedes lanzar Node ni compilar desde aquí. Escribe el código, las pruebas y, en `backend/tests/firmware/mega/`, los `.ino` que hay que compilar; y deja en el informe la lista exacta de lo que falta ejecutar. Repasa dos veces lo que no puedas probar y no lo des por hecho.
