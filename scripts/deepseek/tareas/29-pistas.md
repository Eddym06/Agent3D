# Tarea 29: lo que aguantan las pistas

Con la placa leída por `kicad.py` y las corrientes del montaje, `backend/agent3d/plugins/electronics/copper.py`:
- Resistencia de cada red entre sus pads, siguiendo pistas, vías y zonas como una malla de resistencias (cobre 1 oz si no se dice, con su cambio por temperatura). Caída de tensión entre cada par de pads que lleva corriente.
- Calentamiento de cada pista por la fórmula IPC-2221, por fuera y por dentro. Si no puedes leer la norma, usa las constantes conocidas y márcalas como supuestas.
- Zonas de cobre: malla cuadrada suficiente, y di el tamaño de celda y cuánto cambia al hacerla más fina.
- Avisos: pista que pasa de 20 °C de subida, caída mayor del 3 % de la alimentación, vía con demasiada corriente, pad sin unir, con su red, sitio en la placa y qué ancho haría falta.
- Un comando `electronics.board_check`, como trabajo. El resultado es un **borrador**, y dice lo que no mira: antenas, interferencias, impedancia y señales rápidas.
Comprueba con cuentas a mano: pista recta, dos en paralelo, en L, a través de una vía, y un cuadrado de cobre. Pásalo también por las demos.
