// Programa de las pruebas con una Arduino Leonardo. Por serie: p1500 servo, a tensiones de A0 y D4, v0 a v255 PWM en D6, f flancos en
// 100 ms por D7, b botón, e EEPROM, x130 manda 130 letras seguidas.
#include <EEPROM.h>
#include <Servo.h>
#include "pantalla.h"

Servo servo;
Pantalla lcd;
volatile unsigned int flancos = 0;
void cuenta() { flancos++; }

void setup() {
  Serial.begin(115200);
  Serial.setTimeout(5);
  pinMode(8, INPUT_PULLUP);
  servo.attach(9);
  servo.writeMicroseconds(1500);
  lcd.iniciar();
  lcd.print("Leonardo");
  while (!Serial) {}
  Serial.println("listo");
}

void loop() {
  if (!Serial.available()) return;
  String s = Serial.readStringUntil('\n');
  int n = s.substring(1).toInt();
  switch (s[0]) {
    case 'p': servo.writeMicroseconds(n); break;
    case 'a': Serial.print(analogRead(A0)); Serial.print(' '); Serial.println(analogRead(A6)); break;
    case 'v': analogWrite(6, n); break;
    case 'f': attachInterrupt(digitalPinToInterrupt(7), cuenta, RISING); flancos = 0; delay(100); Serial.println(flancos); break;
    case 'b': Serial.println(digitalRead(8) ? "suelto" : "apretado"); break;
    case 'e': EEPROM.write(7, 99); Serial.print("eeprom "); Serial.println(EEPROM.read(7)); break;
    case 'x': for (int i = 0; i < n; i++) Serial.print((char)('a' + i % 26)); Serial.println(); break;
  }
}
