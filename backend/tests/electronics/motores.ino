// Programa de las pruebas de motores. Por serie: v0 a v255 = velocidad, + adelante, - atras, 0 freno, p1500 = pulso del servo.
#include <Servo.h>

Servo servo;

void sentido(bool a, bool b) {
  digitalWrite(7, a);
  digitalWrite(8, b);
}

void setup() {
  Serial.begin(115200);
  Serial.setTimeout(5);
  pinMode(5, OUTPUT);
  pinMode(7, OUTPUT);
  pinMode(8, OUTPUT);
  servo.attach(9, 500, 2500);
  servo.writeMicroseconds(1500);
}

void loop() {
  if (!Serial.available()) return;
  String s = Serial.readStringUntil('\n');
  if (s[0] == 'v') analogWrite(5, s.substring(1).toInt());
  if (s[0] == '+') sentido(true, false);
  if (s[0] == '-') sentido(false, true);
  if (s[0] == '0') sentido(false, false);
  if (s[0] == 'p') servo.writeMicroseconds(s.substring(1).toInt());
}
