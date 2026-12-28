// Lee los módulos sencillos: A0, A1 y A2 en voltios, y D4, D5 y D7 (D7 con su resistencia interna, para un pulsador). Con 'r' lo dice todo.
// Con 't' pregunta a un DHT11 en D8 y dice sus cuatro bytes.
void dht() {
  byte b[4] = {0, 0, 0, 0};
  pinMode(8, OUTPUT);
  digitalWrite(8, LOW);
  delay(20);
  pinMode(8, INPUT_PULLUP);
  if (!pulseIn(8, LOW, 1000UL) && !pulseIn(8, HIGH, 200UL)) { Serial.println("nada"); return; }
  noInterrupts();
  for (byte i = 0; i < 40; i++) {
    unsigned long alto = pulseIn(8, HIGH, 300UL);
    b[i / 8 & 3] = (i < 32) ? (b[i / 8] << 1) | (alto > 45) : b[i / 8 & 3];
  }
  interrupts();
  for (byte i = 0; i < 4; i++) { Serial.print(b[i]); Serial.print(' '); }
  Serial.println();
}

void setup() {
  Serial.begin(115200);
  pinMode(4, INPUT);
  pinMode(5, INPUT);
  pinMode(7, INPUT_PULLUP);
}

void loop() {
  if (!Serial.available()) return;
  char c = Serial.read();
  if (c == 'r') {
    for (byte p = A0; p <= A2; p++) { Serial.print(analogRead(p) * 5.0 / 1023, 2); Serial.print(' '); }
    Serial.print(digitalRead(4)); Serial.print(' ');
    Serial.print(digitalRead(5)); Serial.print(' ');
    Serial.println(digitalRead(7));
  }
  if (c == 't') dht();
}
