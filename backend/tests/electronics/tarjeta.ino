// RC522 con la librería MFRC522 de verdad, CS en D10 y RST en D9.
//   r lee el bloque 4; w lo escribe y lo vuelve a leer; k prueba con una clave equivocada
#include <SPI.h>
#include <MFRC522.h>

MFRC522 reader(10, 9);

void show(const byte *data) {
  for (byte i = 0; i < 16; i++) {
    if (data[i] < 16) Serial.print('0');
    Serial.print(data[i], HEX);
  }
  Serial.println();
}

bool read4() {
  byte data[18], size = sizeof(data);
  if (reader.MIFARE_Read(4, data, &size) != MFRC522::STATUS_OK) return false;
  show(data);
  return true;
}

void setup() {
  Serial.begin(115200);
  SPI.begin();
  reader.PCD_Init();
}

void loop() {
  if (!Serial.available()) return;
  char c = Serial.read();
  if (c != 'r' && c != 'w' && c != 'k') return;
  MFRC522::MIFARE_Key key;
  for (byte i = 0; i < 6; i++) key.keyByte[i] = c == 'k' ? 0x00 : 0xFF;
  byte atqa[2], size = sizeof(atqa);
  if (reader.PICC_WakeupA(atqa, &size) != MFRC522::STATUS_OK || !reader.PICC_ReadCardSerial()) {
    Serial.println("nada");
    return;
  }
  if (reader.PCD_Authenticate(MFRC522::PICC_CMD_MF_AUTH_KEY_A, 4, &key, &reader.uid) != MFRC522::STATUS_OK) {
    Serial.println("clave mala");
  } else {
    if (c == 'w') {
      byte fresh[16] = "Agent3D";
      if (reader.MIFARE_Write(4, fresh, 16) != MFRC522::STATUS_OK) Serial.println("no escribe");
    }
    if (!read4()) Serial.println("no lee");
  }
  reader.PICC_HaltA();
  reader.PCD_StopCrypto1();
}
