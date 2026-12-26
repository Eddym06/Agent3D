// Para la Mega: el LiDAR entra por Serial1 (D19) y el resultado sale por el USB. Entiende las tramas de un LiDAR D500 (LD19) y dice, dos veces por segundo, lo más cercano, su ángulo, y las tramas malas.
byte t[47];
int n = 0;
unsigned long buenas = 0, malas = 0, antes = 0;
unsigned int cerca = 65535, angulo = 0;

byte suma(byte *p, int k) {
  byte c = 0;
  while (k--) { c ^= *p++; for (byte i = 0; i < 8; i++) c = c & 0x80 ? c << 1 ^ 0x4D : c << 1; }
  return c;
}
unsigned int par(int i) { return t[i] | t[i + 1] << 8; }

void setup() { Serial.begin(115200); Serial1.begin(230400); }

void loop() {
  while (Serial1.available()) {
    byte b = Serial1.read();
    if (n == 0 && b != 0x54) continue;
    if (n == 1 && b != 0x2C) { n = 0; continue; }
    t[n++] = b;
    if (n < 47) continue;
    n = 0;
    if (suma(t, 46) != t[46]) { malas++; continue; }
    buenas++;
    long a = par(4), z = par(42);
    long paso = ((z - a + 36000) % 36000) / 11;
    for (int i = 0; i < 12; i++) {
      unsigned int d = par(6 + 3 * i);
      if (d && d < cerca) { cerca = d; angulo = ((a + paso * i) % 36000) / 100; }
    }
  }
  if (millis() - antes >= 500) {
    antes = millis();
    Serial.print(cerca); Serial.print(' '); Serial.print(angulo); Serial.print(' '); Serial.print(buenas); Serial.print(' '); Serial.println(malas);
    cerca = 65535;
  }
}
