// Un relé en D7 (activo en bajo), un zumbador en D6 y un teclado 4x4: filas en D2..D5, columnas en D8..D11.
// Órdenes: a activa el relé; r lo suelta; t pita a 2 kHz; s calla; k barre el teclado y dice qué tecla ve
const byte ROWS[4] = {2, 3, 4, 5}, COLS[4] = {8, 9, 10, 11};
const char KEYS[] = "123A456B789C*0#D";

void setup() {
  Serial.begin(115200);
  pinMode(7, OUTPUT);
  digitalWrite(7, HIGH);
  for (byte r = 0; r < 4; r++) pinMode(ROWS[r], INPUT_PULLUP);
}

void scan() {
  char seen = '-';
  for (byte c = 0; c < 4; c++) {
    pinMode(COLS[c], OUTPUT);
    digitalWrite(COLS[c], LOW);
    for (byte r = 0; r < 4; r++)
      if (digitalRead(ROWS[r]) == LOW) seen = KEYS[r * 4 + c];
    pinMode(COLS[c], INPUT);
  }
  Serial.println(seen);
}

void loop() {
  if (!Serial.available()) return;
  char c = Serial.read();
  if (c == 'a') digitalWrite(7, LOW);
  if (c == 'r') digitalWrite(7, HIGH);
  if (c == 't') tone(6, 2000);
  if (c == 's') noTone(6);
  if (c == 'k') scan();
}
