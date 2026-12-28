// GPS en D4 (SoftwareSerial, leído con TinyGPSPlus), HC-05 en D2 (recibe) y D3 (manda), y RC522 por SPI con CS en D10.
//   g dice la posición; b manda "hola" por Bluetooth y repite lo que le llegó; r busca una tarjeta y lee su número
#include <SPI.h>
#include <SoftwareSerial.h>
#include <TinyGPSPlus.h>

SoftwareSerial gps(4, 5), blue(2, 3);
TinyGPSPlus where;

void put(byte reg, byte value) {
  digitalWrite(10, LOW);
  SPI.transfer(reg << 1);
  SPI.transfer(value);
  digitalWrite(10, HIGH);
}

byte peek(byte reg) {
  digitalWrite(10, LOW);
  SPI.transfer(0x80 | (reg << 1));
  byte v = SPI.transfer(0);
  digitalWrite(10, HIGH);
  return v;
}

// Manda a la tarjeta y devuelve cuántos bytes contestó
byte talk(const byte *out, byte n, byte bits, byte *back) {
  put(0x01, 0x00);
  put(0x04, 0x7F);
  put(0x0A, 0x80);
  for (byte i = 0; i < n; i++) put(0x09, out[i]);
  put(0x0D, bits);
  put(0x01, 0x0C);
  put(0x0D, 0x80 | bits);
  byte irq = 0;
  for (int k = 0; k < 200 && !(irq & 0x31); k++) irq = peek(0x04);
  if (!(irq & 0x30)) return 0;
  byte got = peek(0x0A);
  for (byte i = 0; i < got; i++) back[i] = peek(0x09);
  return got;
}

void card() {
  byte back[18], wake = 0x26;
  Serial.print(peek(0x37), HEX);
  put(0x14, 0x83);
  if (talk(&wake, 1, 7, back) != 2) { Serial.println(" nada"); return; }
  byte anti[2] = {0x93, 0x20};
  if (talk(anti, 2, 0, back) != 5) { Serial.println(" sin numero"); return; }
  byte pick[9] = {0x93, 0x70};
  memcpy(pick + 2, back, 5);
  put(0x01, 0x00);
  put(0x05, 0x04);
  put(0x0A, 0x80);
  for (byte i = 0; i < 7; i++) put(0x09, pick[i]);
  put(0x01, 0x03);
  pick[7] = peek(0x22);
  pick[8] = peek(0x21);
  Serial.print(' ');
  for (byte i = 0; i < 4; i++) Serial.print(back[i], HEX);
  byte sak = talk(pick, 9, 0, back);
  Serial.print(' ');
  Serial.println(sak == 3 ? back[0] : 0xFF, HEX);
}

void setup() {
  Serial.begin(115200);
  pinMode(10, OUTPUT);
  digitalWrite(10, HIGH);
  SPI.begin();
  blue.begin(9600);
  gps.begin(9600);
  blue.listen();
}

void loop() {
  static char heard[32];
  static byte n = 0;
  if (blue.isListening())
    while (blue.available() && n < 31) heard[n++] = blue.read();
  if (!Serial.available()) return;
  char c = Serial.read();
  if (c == 'r') card();
  if (c == 'b') {
    blue.print("hola");
    heard[n] = 0;
    Serial.println(n ? heard : "-");
    n = 0;
  }
  if (c == 'g') {
    gps.listen();
    unsigned long begun = millis();
    while (millis() - begun < 2500)
      while (gps.available()) where.encode(gps.read());
    Serial.print(where.location.isValid() ? "si " : "no ");
    Serial.print(where.location.lat(), 4);
    Serial.print(' ');
    Serial.print(where.location.lng(), 4);
    Serial.print(' ');
    Serial.println(where.passedChecksum());
    blue.listen();
  }
}
