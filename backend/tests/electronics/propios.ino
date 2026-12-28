// Chips con protocolo propio, escrito a mano como lo hacen sus librerías.
//   d DS18B20 en D2 (busca su ROM y lee); h HX711 (D3 DT, D4 SCK); t TM1637 (D5 CLK, D6 DIO); n anillo NeoPixel en D7;
//   o pantalla SSD1306
#include <Wire.h>

void low() { pinMode(2, OUTPUT); digitalWrite(2, LOW); }
void release() { pinMode(2, INPUT); }

bool reset() {
  low();
  delayMicroseconds(500);
  release();
  delayMicroseconds(70);
  bool there = digitalRead(2) == LOW;
  delayMicroseconds(430);
  return there;
}

void writeBit(bool b) {
  noInterrupts();
  low();
  delayMicroseconds(b ? 3 : 60);
  release();
  delayMicroseconds(b ? 62 : 5);
  interrupts();
}

bool readBit() {
  noInterrupts();
  low();
  delayMicroseconds(3);
  release();
  delayMicroseconds(9);
  bool b = digitalRead(2);
  interrupts();
  delayMicroseconds(55);
  return b;
}

void writeByte(byte v) { for (byte i = 0; i < 8; i++) writeBit(v >> i & 1); }
byte readByte() { byte v = 0; for (byte i = 0; i < 8; i++) v |= readBit() << i; return v; }

byte crc8(const byte *d, byte n) {
  byte c = 0;
  while (n--) {
    c ^= *d++;
    for (byte i = 0; i < 8; i++) c = c & 1 ? (c >> 1) ^ 0x8C : c >> 1;
  }
  return c;
}

void probe() {
  if (!reset()) { Serial.println("nadie"); return; }
  byte rom[8] = {0};
  writeByte(0xF0);  // Búsqueda de ROM: con uno solo no hay choques
  for (byte i = 0; i < 64; i++) {
    bool bit = readBit();
    readBit();
    writeBit(bit);
    if (bit) rom[i / 8] |= 1 << (i % 8);
  }
  reset(); writeByte(0x55);
  for (byte i = 0; i < 8; i++) writeByte(rom[i]);
  writeByte(0x44);
  delay(2);
  reset(); writeByte(0xCC); writeByte(0xBE);
  byte pad[9];
  for (byte i = 0; i < 9; i++) pad[i] = readByte();
  Serial.print(rom[0], HEX);
  Serial.print(crc8(rom, 7) == rom[7] && crc8(pad, 8) == pad[8] ? " ok " : " mal ");
  Serial.println((int)(pad[0] | pad[1] << 8) / 16.0, 2);
}

void weigh() {
  unsigned long begun = millis();
  while (digitalRead(3) == HIGH)
    if (millis() - begun > 500) { Serial.println("mudo"); return; }
  long v = 0;
  for (byte i = 0; i < 24; i++) {
    digitalWrite(4, HIGH);
    delayMicroseconds(1);
    v = v << 1 | digitalRead(3);
    digitalWrite(4, LOW);
    delayMicroseconds(1);
  }
  digitalWrite(4, HIGH); delayMicroseconds(1); digitalWrite(4, LOW);
  if (v & 0x800000) v |= 0xFF000000;
  Serial.println(v);
}

void line(byte pin, bool high) {
  if (high) pinMode(pin, INPUT);
  else pinMode(pin, OUTPUT);
  delayMicroseconds(5);
}

void start() { line(6, true); line(5, true); line(6, false); }
void stop_() { line(5, false); line(6, false); line(5, true); line(6, true); }
bool send(byte v) {
  for (byte i = 0; i < 8; i++) {
    line(5, false);
    line(6, v >> i & 1);
    line(5, true);
  }
  line(5, false);
  line(6, true);
  line(5, true);
  bool ack = digitalRead(6) == LOW;
  line(5, false);
  return ack;
}

void digits() {
  bool ok = true;
  start(); ok &= send(0x40); stop_();
  start(); ok &= send(0xC0); ok &= send(0x06); ok &= send(0x5B | 0x80); ok &= send(0x4F); ok &= send(0x66); stop_();
  start(); ok &= send(0x8F); stop_();
  Serial.println(ok ? "ok" : "sin respuesta");
}

void ws(byte v) {
  for (byte i = 0; i < 8; i++, v <<= 1) {
    if (v & 0x80) {
      PORTD |= 0x80;
      __builtin_avr_delay_cycles(11);
      PORTD &= ~0x80;
      __builtin_avr_delay_cycles(5);
    } else {
      PORTD |= 0x80;
      __builtin_avr_delay_cycles(4);
      PORTD &= ~0x80;
      __builtin_avr_delay_cycles(12);
    }
  }
}

void ring() {
  noInterrupts();
  ws(0); ws(255); ws(0);    // Rojo (verde, rojo, azul)
  ws(255); ws(0); ws(0);    // Verde
  ws(16); ws(32); ws(64);
  interrupts();
  Serial.println("luces");
}

void oled(byte control, const byte *d, byte n) {
  Wire.beginTransmission(0x3C);
  Wire.write(control);
  Wire.write(d, n);
  Wire.endTransmission();
}

void screen() {
  const byte setup_[] = {0x20, 0x00, 0x21, 0, 127, 0x22, 0, 7, 0xAF};
  oled(0x00, setup_, sizeof(setup_));
  const byte dots[] = {0xFF, 0x81, 0x81, 0xFF};
  oled(0x40, dots, 4);
  Serial.println("pintado");
}

void setup() {
  Serial.begin(115200);
  Wire.begin();
  pinMode(3, INPUT);
  pinMode(4, OUTPUT);
  pinMode(7, OUTPUT);
  digitalWrite(5, LOW);
  digitalWrite(6, LOW);
}

void loop() {
  if (!Serial.available()) return;
  char c = Serial.read();
  if (c == 'd') probe();
  if (c == 'h') weigh();
  if (c == 't') digits();
  if (c == 'n') ring();
  if (c == 'o') screen();
}
