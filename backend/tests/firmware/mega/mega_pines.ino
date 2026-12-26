// Puertos A a L, los 16 canales analógicos, I2C y SPI en la Mega 2560.
#include <Wire.h>
#include <SPI.h>

// Un pin de cada puerto que sale en la placa (A..L, sin I).
const uint8_t PINES[] = {22, 53, 30, 38, 5, 4, 39, 40, 41, 6, 7, 8, 16, 17, 14, 15, 42, 43, 44, 45, 46, 47, 48, 49};

void setup() {
  Serial.begin(115200);
  Wire.begin();
  bool bien = true;
  for (uint8_t p : PINES) {
    pinMode(p, OUTPUT);
    digitalWrite(p, HIGH);
    if (digitalRead(p) != HIGH) bien = false;
    digitalWrite(p, LOW);
    if (digitalRead(p) != LOW) bien = false;
  }
  Serial.print("pines ");
  Serial.println(bien ? "ok" : "mal");

  DDRL = 0xFF;
  PORTL = 0x5A;
  uint8_t leido = PINL;
  PORTL = 0;
  Serial.print("puertoL ");
  Serial.println(leido, HEX);

  Serial.print("adc");
  for (uint8_t i = 0; i < 16; i++) {
    Serial.print(' ');
    Serial.print(analogRead(A0 + i));
  }
  Serial.println();

  Wire.beginTransmission(0x27);
  Wire.print("Hola");
  Serial.print("lcd ");
  Serial.println(Wire.endTransmission());
  Wire.beginTransmission(0x11);
  Serial.print("ausente ");
  Serial.println(Wire.endTransmission());
  Wire.beginTransmission(0x48);
  Wire.write(0);
  Wire.endTransmission(false);
  Wire.requestFrom(0x48, 2);
  int raw = Wire.read() << 8;
  raw |= Wire.read();
  Serial.print("sensor ");
  Serial.println(raw);

  SPI.begin();
  uint8_t vuelta = SPI.transfer(0x55);
  Serial.print("spi ");
  Serial.println(vuelta);
  Serial.println("listo");
}

void loop() { delay(100); }
