// Cuenta los flancos de dos encoders en cuadratura: el de un motor (D2 y D3, con interrupciones) y un mando KY-040
// (D7 CLK, D8 DT, D9 pulsador). Con 'm' dice las cuentas del motor; con 'k', las del mando y si está apretado.
volatile long motor = 0;
volatile byte antes = 0;
long mando = 0;
byte visto = 3;
const int8_t PASO[16] = {0, -1, 1, 0, 1, 0, 0, -1, -1, 0, 0, 1, 0, 1, -1, 0};  // [antes A B][ahora A B]: A adelantada suma

void cambio() {
  byte ahora = (PIND >> 2) & 1;
  ahora = (ahora << 1) | ((PIND >> 3) & 1);
  motor += PASO[(antes << 2) | ahora];
  antes = ahora;
}

void setup() {
  Serial.begin(115200);
  pinMode(2, INPUT);
  pinMode(3, INPUT);
  pinMode(7, INPUT);
  pinMode(8, INPUT);
  pinMode(9, INPUT_PULLUP);
  antes = (digitalRead(2) << 1) | digitalRead(3);
  attachInterrupt(digitalPinToInterrupt(2), cambio, CHANGE);
  attachInterrupt(digitalPinToInterrupt(3), cambio, CHANGE);
}

void loop() {
  byte ahora = (digitalRead(7) << 1) | digitalRead(8);
  if (ahora != visto) {
    mando += PASO[(visto << 2) | ahora];
    visto = ahora;
  }
  if (Serial.available()) {
    char c = Serial.read();
    if (c == 'm') { noInterrupts(); long n = motor; interrupts(); Serial.println(n); }
    if (c == 'k') { Serial.print(mando); Serial.print(' '); Serial.println(digitalRead(9) == LOW); }
  }
}
