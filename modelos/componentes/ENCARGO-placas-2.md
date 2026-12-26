# Correcciones de placas

He contrastado las fichas con fotos y tablas de los fabricantes. **Las fichas de `backend/.../library/` ya están corregidas: no las toques.** Rehaz modelo, textura, serigrafía, `modelos/.../ficha.json` y `forma.forge` para que casen. Antes de dibujar cada una, **mira su foto** en la página indicada (sin guardar nada). Orden: de más a menos importante.

1. **`esp32_p4_wifi6`: rehacer desde cero.** La que hiciste no es esa placa. Foto, plano de medidas y pines: https://docs.waveshare.com/ESP32-P4-WIFI6
   Negra y alargada, 71,05 × 21 mm, bordes con media luna en los pines, 4 agujeros. Arriba, de USB a antena: USB-C, micrófono, bobina «4R7», BOOT y RESET, conector DISPLAY, memoria, conector CAMERA, 4 agujeros IO9/GND/RXD/TXD, conector blanco USB de 4, y el módulo ESP32-C6-MINI-1 con la antena en el borde. **El ESP32-P4 va por debajo**, con la ranura microSD y el conector SPK. Versión M: con las dos tiras de pines soldadas hacia abajo.
2. **`esp32_p4_function_ev`: recolocar todo.** Los pines eran correctos, pero los conectores estaban en sitios inventados. Foto anotada: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32p4/esp32-p4-function-ev-board/user_guide.html
   Negra. J1 arriba a la izquierda entre dos agujeros; C6 arriba a la derecha, sobresaliendo; altavoz (blanco, 2 pines) a la derecha; DSI y CSI en vertical a la izquierda; P4 en el centro izquierda; RST y BOOT en columna en el centro; interruptor deslizante ON/OFF; abajo, de izquierda a derecha: USB-A, tres USB-C y RJ45. Sin conector de audio redondo ni condensadores electrolíticos.
3. **`arduino_nano`: media vuelta.** D12 y D13 van junto al USB; TX y VIN, junto al ICSP. Gira pines y serigrafía, no los componentes.
4. **`esp32_c3_supermini`:** el lado de 5V sigue 4, 3, 2, 1, 0 (no 0 a 4). Corrige la serigrafía.
5. **`esp32_cam`:** las tiras empiezan junto a la tarjeta SD, no centradas. El LED del flash va en la esquina +X, -Y. Dibujo: https://lastminuteengineers.com/esp32-cam-pinout-reference/

Mismos topes, tres vueltas en las dos primeras y una o dos en las demás, y **CUMPLE** en `ver-componente.mjs` y en `scripts/componente.py` (Python: `C:/Users/eddym/Downloads/Agent3D/backend/.venv/Scripts/python.exe`). Compara tu lámina con la foto del fabricante, elemento a elemento, antes de darla por buena. Otro agy hace sensores en esta copia: no toques sus carpetas ni nada común. No hagas commit. No uses subagentes. No preguntes. Al acabar di, por placa, qué elemento de la foto falta o no casa.
