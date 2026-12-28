// Lee los chips I2C como lo hacen sus librerías, con Wire a secas. Cada letra pide uno:
//   b BMP280 (0x76), h SHT31, i INA219, c TCS34725, r DS3231, s pone el reloj en hora, v VL53L0X
#include <Wire.h>

byte buf[24];

void send(byte dev, const byte *data, byte n) {
  Wire.beginTransmission(dev);
  Wire.write(data, n);
  Wire.endTransmission();
}

void put(byte dev, byte reg, byte value) {
  byte d[2] = {reg, value};
  send(dev, d, 2);
}

void ask(byte dev, byte reg, byte n) {
  send(dev, &reg, 1);
  Wire.requestFrom(dev, n);
  for (byte i = 0; i < n; i++) buf[i] = Wire.read();
}

word be(byte i) { return ((word)buf[i] << 8) | buf[i + 1]; }
word le(byte i) { return ((word)buf[i + 1] << 8) | buf[i]; }

void bmp() {
  ask(0x76, 0xD0, 1);
  Serial.print(buf[0], HEX);
  ask(0x76, 0x88, 24);
  float t1 = le(0), t2 = (int)le(2), t3 = (int)le(4), p[10];
  p[1] = le(6);
  for (byte k = 2; k <= 9; k++) p[k] = (int)le(6 + 2 * (k - 1));
  put(0x76, 0xF4, 0x27);
  ask(0x76, 0xF7, 6);
  float ap = ((unsigned long)buf[0] << 12) | ((unsigned long)buf[1] << 4) | (buf[2] >> 4);
  float at = ((unsigned long)buf[3] << 12) | ((unsigned long)buf[4] << 4) | (buf[5] >> 4);
  float v = (at / 16384.0 - t1 / 1024.0) * t2 + sq(at / 131072.0 - t1 / 8192.0) * t3;
  float a = v / 2 - 64000, b = a * a * p[6] / 32768 + a * p[5] * 2;
  b = b / 4 + p[4] * 65536;
  a = (1 + (p[3] * a * a / 524288 + p[2] * a) / 524288 / 32768) * p[1];
  float q = (1048576 - ap - b / 4096) * 6250 / a;
  q += (p[9] * q * q / 2147483648.0 + q * p[8] / 32768 + p[7]) / 16;
  Serial.print(' ');
  Serial.print(v / 5120, 1);
  Serial.print(' ');
  Serial.println(q / 100, 0);
}

byte crc(byte i) {
  byte c = 0xFF;
  for (byte k = i; k < i + 2; k++) {
    c ^= buf[k];
    for (byte b = 0; b < 8; b++) c = c & 0x80 ? (c << 1) ^ 0x31 : c << 1;
  }
  return c;
}

void sht() {
  byte cmd[2] = {0x24, 0x00};
  send(0x44, cmd, 2);
  delay(20);
  Wire.requestFrom(0x44, 6);
  for (byte i = 0; i < 6; i++) buf[i] = Wire.read();
  Serial.print(crc(0) == buf[2] && crc(3) == buf[5] ? "ok " : "mal ");
  Serial.print(-45 + 175 * (be(0) / 65535.0), 1);
  Serial.print(' ');
  Serial.println(100 * (be(3) / 65535.0), 1);
}

void ina() {
  byte cal[3] = {0x05, 0x10, 0x00};
  send(0x40, cal, 3);
  ask(0x40, 0x02, 2);
  Serial.print((be(0) >> 3) * 0.004, 2);
  ask(0x40, 0x04, 2);
  Serial.print(' ');
  Serial.println((int)be(0) / 10.0, 0);
}

void color() {
  ask(0x29, 0x80 | 0x12, 1);
  Serial.print(buf[0], HEX);
  put(0x29, 0x80 | 0x01, 0xEB);
  put(0x29, 0x80 | 0x0F, 0x01);
  put(0x29, 0x80, 0x01);
  delay(3);
  put(0x29, 0x80, 0x03);
  delay(60);
  for (byte k = 0; k < 4; k++) {
    ask(0x29, 0x80 | (0x14 + 2 * k), 2);
    Serial.print(' ');
    Serial.print(le(0));
  }
  Serial.println();
}

void clock_() {
  ask(0x68, 0x00, 7);
  for (char k = 6; k >= 0; k--) {
    if (k == 3) continue;
    if (buf[k] < 16) Serial.print('0');
    Serial.print(buf[k], HEX);
  }
  ask(0x68, 0x11, 2);
  Serial.print(' ');
  Serial.println((int8_t)buf[0] + (buf[1] >> 6) * 0.25, 2);
}

void setClock() {
  byte d[8] = {0x00, 0x00, 0x30, 0x08, 0x05, 0x15, 0x03, 0x27};
  send(0x68, d, 8);
  Serial.println("puesto");
}

byte peek(byte reg) {
  ask(0x29, reg, 1);
  return buf[0];
}

bool waitFor(byte reg, byte mask, bool wanted) {
  for (int k = 0; k < 500; k++)
    if (((peek(reg) & mask) != 0) == wanted) return true;
  return false;
}

void laser() {
  Serial.print(peek(0xC0), HEX);
  put(0x29, 0x83, 0x00);
  bool a = waitFor(0x83, 0xFF, true);
  put(0x29, 0x00, 0x01);
  bool b = waitFor(0x00, 0x01, false), c = waitFor(0x13, 0x07, true);
  ask(0x29, 0x1E, 2);
  Serial.print(a && b && c ? " " : " atascado ");
  Serial.println(be(0));
}

void setup() {
  Serial.begin(115200);
  Wire.begin();
}

void loop() {
  if (!Serial.available()) return;
  char c = Serial.read();
  if (c == 'b') bmp();
  if (c == 'h') sht();
  if (c == 'i') ina();
  if (c == 'c') color();
  if (c == 'r') clock_();
  if (c == 's') setClock();
  if (c == 'v') laser();
}
