// Manda el variador por D9 con pulsos de servo y un puente L298N con el solenoide por D7/D8 (ENA puesto de fábrica).
//   0: mínimo (arma); m: medio gas; t: a tope; s: deja de mandar pulsos; e: mete el solenoide; r: lo suelta
#include <Servo.h>
Servo esc;

void setup() {
  Serial.begin(115200);
  pinMode(7, OUTPUT);
  pinMode(8, OUTPUT);
}

void loop() {
  if (!Serial.available()) return;
  char c = Serial.read();
  if (c == '0' || c == 'm' || c == 't') {
    if (!esc.attached()) esc.attach(9, 1000, 2000);
    esc.writeMicroseconds(c == '0' ? 1000 : c == 'm' ? 1500 : 2000);
  }
  if (c == 's') esc.detach();
  if (c == 'e') digitalWrite(7, HIGH);
  if (c == 'r') digitalWrite(7, LOW);
  Serial.println("ya");
}
