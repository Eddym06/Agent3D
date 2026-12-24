# Programas de las placas

**Cuándo:** hay que escribir, corregir o probar el programa de una placa del circuito. Corre siempre en un emulador, en un proceso aparte sin acceso a archivos. **Nunca graba una placa real.**

## Pasos
1. La placa tiene que estar en el circuito ([electronica](electronica.md)).
2. `firmware(do="set_program")` con `files`: el principal es `main.ino`; puedes añadir `.h` y `.cpp` propios. Manda cada archivo entero. Los que no nombras se quedan igual.
3. `firmware(do="compile")`. `ok: false` no es un fallo de la herramienta: `errors` trae archivo, línea, columna, el mensaje del compilador y, en `hint`, lo que suele querer decir. Corrige **el primero** y repite: los demás suelen venir de él.
4. `electronics(do="start")` y `electronics(do="read")` para ver si hace lo que debe. `firmware(do="send")` escribe por serie.

**Si falta el compilador** (`compiler_missing`): `firmware(do="status")` dice qué se descargaría. `firmware(do="install")` pide permiso: enséñale el mensaje al usuario. Si ya tiene Arduino IDE 2 con el núcleo AVR, se usa ese.

## Escribir un programa que se pueda comprobar
- Sin `delay` largos en `loop()`: usa `millis()`. Así responde a la vez a la serie y a los sensores.
- Escribe por serie cada cambio de estado, con palabras: es lo que mejor se lee después.
- Bibliotecas disponibles: `Servo`, `LiquidCrystal I2C`, y `Wire` y las demás que trae Arduino. Para una pantalla sin bibliotecas, copia `pantalla.h` de `examples/electronica-servo/`.
- Si falta una biblioteca, mete su `.h` y su `.cpp` en `files`, y respeta su licencia.

## Errores comunes
- **La pantalla no enseña nada:** dirección distinta de la del componente (39 es 0x27; 63 es 0x3F), o SDA y SCL cambiados.
- **Letras raras en `serial`:** no pasa aquí aunque la velocidad no cuadre. En la placa real sí: `Serial.begin` tiene que coincidir con el monitor.
- **`ñ`, tildes y `°`:** el chip de la pantalla no lee UTF-8. Usa `lcd.write(0xDF)` para el grado y evita las tildes.

## Comprobar
Compila sin `errors`, lee también `warnings`, y `size.ram` deja margen: por encima del 75 % un Uno real puede fallar sin avisar.
