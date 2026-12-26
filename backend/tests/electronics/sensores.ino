// Lee nueve sensores como lo haría cualquiera, sin bibliotecas aparte de Wire, y contesta por serie a una letra.
#include <Wire.h>
const int TRIG = 7, ECHO_ = 8, DHT = 4, OBST = 5, LINEA = 6, PIR = 9, FIN = 10;

void setup() {
  Serial.begin(115200);
  pinMode(TRIG, OUTPUT); pinMode(ECHO_, INPUT); pinMode(OBST, INPUT); pinMode(LINEA, INPUT);
  pinMode(PIR, INPUT); pinMode(FIN, INPUT_PULLUP); pinMode(DHT, INPUT_PULLUP);
  Wire.begin();
  Wire.beginTransmission(0x68); Wire.write(0x6B); Wire.write(0); Wire.endTransmission();
}

unsigned long eco(int us) {
  digitalWrite(TRIG, LOW); delayMicroseconds(4);
  digitalWrite(TRIG, HIGH); delayMicroseconds(us); digitalWrite(TRIG, LOW);
  return pulseIn(ECHO_, HIGH, 40000);
}

bool dht(byte *b) {
  pinMode(DHT, OUTPUT); digitalWrite(DHT, LOW); delay(2);
  pinMode(DHT, INPUT_PULLUP);
  if (!pulseIn(DHT, HIGH, 1000)) return false; // los 80 us de respuesta
  for (int i = 0; i < 40; i++) {
    unsigned long t = pulseIn(DHT, HIGH, 1000);
    if (!t) return false;
    b[i / 8] = b[i / 8] << 1 | (t > 45);
  }
  return byte(b[0] + b[1] + b[2] + b[3]) == b[4];
}

int palabra() { int a = Wire.read(); return a << 8 | Wire.read(); }

void loop() {
  if (!Serial.available()) return;
  switch (Serial.read()) {
    case 'u': Serial.print("u "); Serial.println(eco(10)); break;
    case 'c': Serial.print("c "); Serial.println(eco(5)); break;
    case 't': { byte b[5] = {0}; bool ok = dht(b); Serial.print("t "); Serial.print(ok); Serial.print(' ');
      Serial.print(((b[2] & 127) << 8 | b[3]) * (b[2] & 128 ? -1 : 1)); Serial.print(' '); Serial.println(b[0] << 8 | b[1]); break; }
    case 'm': { Wire.beginTransmission(0x68); Wire.write(0x75); Wire.endTransmission(false); Wire.requestFrom(0x68, 1); Serial.print("m "); Serial.print(Wire.read());
      Wire.beginTransmission(0x68); Wire.write(0x3B); Wire.endTransmission(false); Wire.requestFrom(0x68, 14);
      for (int i = 0; i < 7; i++) { Serial.print(' '); Serial.print(palabra()); } Serial.println(); break; }
    case 'd': Serial.print("d "); Serial.print(digitalRead(OBST)); Serial.print(digitalRead(LINEA)); Serial.print(digitalRead(PIR)); Serial.println(digitalRead(FIN)); break;
    case 'a': Serial.print("a "); Serial.print(analogRead(A0)); Serial.print(' '); Serial.print(analogRead(A1)); Serial.print(' '); Serial.println(analogRead(A2)); break;
  }
}
