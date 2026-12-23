// Programa de las pruebas: hace lo que se le pide por serie. p1500 = pulso, tHola = texto, r = reloj, b = bucle infinito.
#include <Servo.h>
#include "pantalla.h"

Servo servo;
Pantalla pantalla;

void setup() {
  Serial.begin(115200);
  Serial.setTimeout(5);
  servo.attach(9, 500, 2500);
  servo.writeMicroseconds(1500);
  pantalla.iniciar();
  pantalla.print("Hola");
  Serial.println("listo");
}

void loop() {
  if (!Serial.available()) return;
  String s = Serial.readStringUntil('\n');
  if (s[0] == 'p') servo.writeMicroseconds(s.substring(1).toInt());
  if (s[0] == 't') { pantalla.limpiar(); pantalla.print(s.substring(1)); }
  if (s[0] == 'r') Serial.println(millis());
  if (s[0] == 'b') { Serial.println("bucle"); Serial.flush(); for (;;) {} }
}
