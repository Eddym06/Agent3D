// Programa de las pruebas con una Raspberry Pi Pico (núcleo arduino-pico), en C++. Por serie: p1500 servo, t pantalla, u ultrasonidos,
// d clima, m inercia, b botón, a tensiones, l1/l0 LED, v0 a v255 PWM, f flancos en 100 ms, s bytes de Serial1, e EEPROM, R reinicio.
#include <EEPROM.h>
#include <Servo.h>
#include <Wire.h>
#include "pantalla.h"

const int SERVO = 15, TRIGO = 14, ECO = 13, DHT = 12, LUZ = 11, BOTON = 10, FLANCOS = 9;
Servo servo;
Pantalla lcd;
volatile uint32_t pulsos = 0;
void cuenta() { pulsos = pulsos + 1; }

void setup() {
  Serial.begin(115200);
  Serial.setTimeout(5);
  Serial1.begin(230400);
  EEPROM.begin(256);
  pinMode(LED_BUILTIN, OUTPUT);
  pinMode(TRIGO, OUTPUT);
  pinMode(ECO, INPUT);
  pinMode(BOTON, INPUT_PULLUP);
  pinMode(FLANCOS, INPUT);
  analogReadResolution(12);
  servo.attach(SERVO, 500, 2500);  // De serie recorta los pulsos a 1000-2000 µs
  servo.writeMicroseconds(1500);
  lcd.iniciar();
  lcd.print("Hola");
  while (!Serial) delay(1);
  Serial.println("listo");
}

void leerDht() {
  uint8_t b[5] = {0};
  pinMode(DHT, OUTPUT); digitalWrite(DHT, LOW); delay(2); pinMode(DHT, INPUT_PULLUP);
  pulseIn(DHT, HIGH, 1000);
  for (int i = 0; i < 40; i++) if (pulseIn(DHT, HIGH, 200) > 45) b[i / 8] |= 128 >> (i % 8);
  Serial.printf("dht %d %d\n", (uint8_t)(b[0] + b[1] + b[2] + b[3]) == b[4], ((b[2] & 127) << 8) | b[3]);
}

void loop() {
  if (!Serial.available()) { delay(1); return; }
  String s = Serial.readStringUntil('\n');
  int n = s.substring(1).toInt();
  switch (s[0]) {
    case 'p': servo.writeMicroseconds(n); break;
    case 'l': digitalWrite(LED_BUILTIN, n); break;
    case 'v': analogWriteFreq(1000); analogWrite(LUZ, n); break;
    case 'a': Serial.printf("%lu %lu\n", analogRead(26) * 3300UL / 4095, analogRead(27) * 3300UL / 4095); break;
    case 'b': Serial.println(digitalRead(BOTON) ? "suelto" : "apretado"); break;
    case 'f': attachInterrupt(digitalPinToInterrupt(FLANCOS), cuenta, RISING); pulsos = 0; delay(100); Serial.printf("%lu\n", pulsos); break;
    case 'd': leerDht(); break;
    case 'u': digitalWrite(TRIGO, HIGH); delayMicroseconds(10); digitalWrite(TRIGO, LOW); Serial.printf("eco %lu\n", pulseIn(ECO, HIGH, 30000)); break;
    case 'm': {
      Wire.beginTransmission(0x68); int hay = Wire.endTransmission();
      Wire.beginTransmission(0x69); int nadie = Wire.endTransmission();
      Wire.beginTransmission(0x68); Wire.write(0x6b); Wire.write(0); Wire.endTransmission();
      Wire.beginTransmission(0x68); Wire.write(0x3b); Wire.endTransmission(false); Wire.requestFrom(0x68, 6);
      int16_t v[3]; for (int i = 0; i < 3; i++) { v[i] = Wire.read() << 8; v[i] |= Wire.read(); }
      Serial.printf("imu %d %d %d %d %d\n", hay, nadie, v[2], v[0], v[1]);
      break;
    }
    case 's': { uint32_t t = millis(), k = 0; while (millis() - t < 300) while (Serial1.available()) { Serial1.read(); k++; } Serial.printf("lidar %lu\n", k); break; }
    case 't': lcd.limpiar(); lcd.print("Pico"); break;
    case 'e': EEPROM.write(7, 99); EEPROM.commit(); Serial.printf("eeprom %d\n", EEPROM.read(7)); break;
    case 'R': Serial.println("adios"); Serial.flush(); delay(5); rp2040.reboot();
  }
}
