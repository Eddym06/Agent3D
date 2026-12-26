// Programa de las pruebas con piezas sueltas. Por serie: a = lee A0 y A1, b = lee el botón, l1/l0 = LED, v0 a v255 = PWM del MOSFET, p1500 = servo.
#include <Servo.h>

Servo servo;
volatile unsigned long flancos = 0;

void setup() {
  Serial.begin(115200);
  Serial.setTimeout(5);
  pinMode(2, INPUT_PULLUP);
  pinMode(4, OUTPUT);
  pinMode(5, OUTPUT);
  attachInterrupt(digitalPinToInterrupt(3), [] { flancos++; }, RISING);
  servo.attach(9, 500, 2500);
  servo.writeMicroseconds(1500);
}

void loop() {
  if (!Serial.available()) return;
  String s = Serial.readStringUntil('\n');
  if (s[0] == 'a') { Serial.print(analogRead(A0)); Serial.print(' '); Serial.println(analogRead(A1)); }
  if (s[0] == 'b') Serial.println(digitalRead(2) ? "suelto" : "apretado");
  if (s[0] == 'l') digitalWrite(4, s[1] == '1');
  if (s[0] == 'v') analogWrite(5, s.substring(1).toInt());
  if (s[0] == 'p') servo.writeMicroseconds(s.substring(1).toInt());
  if (s[0] == 'f') { Serial.println(flancos); flancos = 0; }
}
