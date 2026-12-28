// PCA9685 con Adafruit PWM Servo Driver y PN532 con Adafruit PN532, los dos por I2C. Cada orden es una letra:
//   0, 9: el servo del canal 3 a 1000 µs o a 2000 µs; o: apaga el canal; v: versión del PN532
//   l: número de la tarjeta; e: escribe el bloque 4 y lo lee; k: intenta abrirlo con una clave mala
#include <Wire.h>
#include <Adafruit_PWMServoDriver.h>
#include <Adafruit_PN532.h>

Adafruit_PWMServoDriver servos;
Adafruit_PN532 nfc(2, 3);
byte uid[7], largo;

bool abre(byte mala) {
  byte clave[6] = {255, 255, 255, 255, 255, mala};
  return nfc.readPassiveTargetID(PN532_MIFARE_ISO14443A, uid, &largo, 100) && nfc.mifareclassic_AuthenticateBlock(uid, largo, 4, 0, clave);
}

void setup() {
  Serial.begin(115200);
  servos.begin();
  servos.setPWMFreq(50);
  nfc.begin();
}

void loop() {
  if (!Serial.available()) return;
  char orden = Serial.read();
  if (orden == '0') servos.writeMicroseconds(3, 1000);
  if (orden == '9') servos.writeMicroseconds(3, 2000);
  if (orden == 'o') servos.setPWM(3, 0, 4096);
  if (orden == 'v') Serial.println(nfc.getFirmwareVersion(), HEX);
  if (orden == 'l') {
    if (nfc.readPassiveTargetID(PN532_MIFARE_ISO14443A, uid, &largo, 100)) nfc.PrintHex(uid, largo);
    else Serial.println("nada");
  }
  if (orden == 'e') {
    byte datos[16] = "Hola Agent3D", leido[16] = {0};
    if (abre(255) && nfc.mifareclassic_WriteDataBlock(4, datos) && nfc.mifareclassic_ReadDataBlock(4, leido)) Serial.println((char *)leido);
    else Serial.println("fallo");
  }
  if (orden == 'k') Serial.println(abre(0) ? "abierto" : "cerrado");
}
