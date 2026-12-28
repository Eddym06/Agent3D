// TB6612 (D4 AIN1, D5 AIN2, D6 PWMA, D7 STBY) y DRV8825 (D2 STEP, D3 DIR, D11 a D13 M0 a M2). Cada orden es una letra:
//   f: adelante; r: atrás; h: a media velocidad; b: frena (las dos en alto); z: suelta (las dos en bajo); q: STBY en bajo
//   1, 4, 5: micropaso 1, 1/16 y 1/32; p: 320 pulsos al DRV8825
void puente(bool a, bool b, int pwm, bool stby) {
  digitalWrite(4, a);
  digitalWrite(5, b);
  analogWrite(6, pwm);
  digitalWrite(7, stby);
}

void micro(bool m0, bool m1, bool m2) {
  digitalWrite(11, m0);
  digitalWrite(12, m1);
  digitalWrite(13, m2);
}

void setup() {
  Serial.begin(115200);
  for (byte pin = 2; pin <= 13; pin++) pinMode(pin, OUTPUT);
}

void loop() {
  if (!Serial.available()) return;
  switch (Serial.read()) {
    case 'f': puente(1, 0, 255, 1); break;
    case 'r': puente(0, 1, 255, 1); break;
    case 'h': puente(1, 0, 128, 1); break;
    case 'b': puente(1, 1, 255, 1); break;
    case 'z': puente(0, 0, 255, 1); break;
    case 'q': puente(1, 0, 255, 0); break;
    case '1': micro(0, 0, 0); break;
    case '4': micro(0, 0, 1); break;
    case '5': micro(1, 0, 1); break;
    case 'p':
      digitalWrite(3, HIGH);
      for (int i = 0; i < 320; i++) {
        digitalWrite(2, HIGH);
        delayMicroseconds(5);
        digitalWrite(2, LOW);
        delayMicroseconds(1000);
      }
      break;
  }
}
