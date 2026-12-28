// Mueve un 28BYJ-48 por un ULN2003 (D8 a D11 a IN1..IN4) y un NEMA 17 por un A4988 (D2 STEP, D3 DIR). Cada orden es una letra:
//   a: 512 pasos enteros en antihorario; b: en horario; w: 512 con los pines en el orden equivocado; f: 512 demasiado deprisa
//   c: 200 pulsos al A4988 con DIR en alto; d: 100 con DIR en bajo
const byte IN[4] = {8, 9, 10, 11};

void bobinas(byte a, byte b) {
  for (byte i = 0; i < 4; i++) digitalWrite(IN[i], i == a || i == b);
}

void unipolar(int pasos, int sentido, bool mal, unsigned int us) {
  static byte fase = 0;
  const byte orden[4] = {0, 2, 1, 3};
  for (int i = 0; i < pasos; i++) {
    fase = (fase + sentido) & 3;
    if (mal) bobinas(orden[fase], orden[(fase + 1) & 3]);
    else bobinas(fase, (fase + 1) & 3);
    delayMicroseconds(us);
  }
}

void pulsos(int n, bool dir) {
  digitalWrite(3, dir);
  for (int i = 0; i < n; i++) {
    digitalWrite(2, HIGH);
    delayMicroseconds(5);
    digitalWrite(2, LOW);
    delayMicroseconds(1000);
  }
}

void setup() {
  Serial.begin(115200);
  for (byte i = 0; i < 4; i++) pinMode(IN[i], OUTPUT);
  pinMode(2, OUTPUT);
  pinMode(3, OUTPUT);
  bobinas(0, 1);
}

void loop() {
  if (!Serial.available()) return;
  char c = Serial.read();
  if (c == 'a') unipolar(512, 1, false, 2000);
  if (c == 'b') unipolar(512, -1, false, 2000);
  if (c == 'w') unipolar(512, 1, true, 2000);
  if (c == 'f') unipolar(512, 1, false, 300);
  if (c == 'c') pulsos(200, true);
  if (c == 'd') pulsos(100, false);
  Serial.println("ya");
}
