// Programa de las pruebas con un ESP32, en C++. Por serie: p1500 servo, tHola pantalla, u ultrasonidos, c clima, m inercia, b botón, a tensiones,
// l1/l0 salida, v0 a v255 PWM, f flancos contados, s bytes del segundo puerto serie, R reinicio pedido por el programa.
#include <vector>
#include <Wire.h>
#include "pantalla.h"

#if CONFIG_IDF_TARGET_ESP32
const int SERVO = 18, TRIG = 5, ECO = 19, CLIMA = 23, BOTON = 4, SALIDA = 26, PWM = 25, FLANCOS = 27, OIDO = 16, HABLA = 17;
const std::vector<int> MIDEN{34, 35};
#elif CONFIG_IDF_TARGET_ESP32S3
const int SERVO = 18, TRIG = 5, ECO = 19, CLIMA = 21, BOTON = 4, SALIDA = 38, PWM = 39, FLANCOS = 40, OIDO = 16, HABLA = 17;
const std::vector<int> MIDEN{1, 2};
#elif CONFIG_IDF_TARGET_ESP32P4
const int SERVO = 20, TRIG = 5, ECO = 4, CLIMA = 3, BOTON = 2, SALIDA = 26, PWM = 27, FLANCOS = 32, OIDO = 46, HABLA = 47;
const std::vector<int> MIDEN{21, 49};
#else
const int SERVO = 7, TRIG = 5, ECO = 6, CLIMA = 10, BOTON = 4, SALIDA = 2, PWM = 3, FLANCOS = 3, OIDO = 20, HABLA = 21;
const std::vector<int> MIDEN{0, 1};
#endif

class Servo50 {
  int pin;

 public:
  explicit Servo50(int p) : pin(p) {}
  void iniciar() { ledcAttach(pin, 50, 14); }
  void pulso(int us) { ledcWrite(pin, (uint32_t)us * 16384 / 20000); }
};

Servo50 servo(SERVO);
Pantalla pantalla;
volatile uint32_t flancos = 0;
uint32_t oidos = 0, buenos = 0;

void IRAM_ATTR contar() { flancos = flancos + 1; }

void setup() {
  Serial.begin(115200);
  Serial.setTimeout(5);
  servo.iniciar();
  servo.pulso(1500);
  pinMode(TRIG, OUTPUT);
  pinMode(ECO, INPUT);
  pinMode(CLIMA, INPUT_PULLUP);
  pinMode(BOTON, INPUT_PULLUP);
  pinMode(SALIDA, OUTPUT);
  pinMode(FLANCOS, INPUT);
  attachInterrupt(digitalPinToInterrupt(FLANCOS), contar, RISING);
  pantalla.iniciar();
  pantalla.print("Hola");
#if CONFIG_IDF_TARGET_ESP32
  Serial1.begin(230400, SERIAL_8N1, OIDO, HABLA);
#endif
  Wire.beginTransmission(0x68);
  Wire.write(0x6B);
  Wire.write(0);
  Wire.endTransmission();
  Serial.printf("listo %u MHz\n", (unsigned)getCpuFrequencyMhz());
}

bool clima(uint8_t *b) {
  pinMode(CLIMA, OUTPUT);
  digitalWrite(CLIMA, LOW);
  delay(2);
  pinMode(CLIMA, INPUT_PULLUP);
  if (!pulseIn(CLIMA, HIGH, 1000)) return false;
  for (int i = 0; i < 40; i++) {
    uint32_t t = pulseIn(CLIMA, HIGH, 1000);
    if (!t) return false;
    b[i / 8] = b[i / 8] << 1 | (t > 45);
  }
  return uint8_t(b[0] + b[1] + b[2] + b[3]) == b[4];
}

void loop() {
#if CONFIG_IDF_TARGET_ESP32
  while (Serial1.available()) {
    static int antes = -1;
    int b = Serial1.read();
    oidos++;
    if (antes == 0x54 && b == 0x2C) buenos++;
    antes = b;
  }
#endif
  if (!Serial.available()) { delay(1); return; }
  String s = Serial.readStringUntil('\n');
  int n = s.substring(1).toInt();
  switch (s[0]) {
    case 'p': servo.pulso(n); break;
    case 't': pantalla.limpiar(); pantalla.print(s.substring(1)); break;
    case 'u':
      digitalWrite(TRIG, HIGH); delayMicroseconds(10); digitalWrite(TRIG, LOW);
      Serial.printf("u %lu\n", pulseIn(ECO, HIGH, 40000));
      break;
    case 'c': {
      uint8_t b[5] = {0};
      bool ok = clima(b);
      Serial.printf("c %d %d %d\n", ok, ((b[2] & 127) << 8 | b[3]) * (b[2] & 128 ? -1 : 1), b[0] << 8 | b[1]);
      break;
    }
    case 'm':
      Wire.beginTransmission(0x68); Wire.write(0x3F); Wire.endTransmission(false); Wire.requestFrom(0x68, 2);
      { int a = Wire.read(); Serial.printf("m %d\n", (int16_t)(a << 8 | Wire.read())); }
      break;
    case 'b': Serial.println(digitalRead(BOTON) ? "suelto" : "apretado"); break;
    case 'a': for (int pin : MIDEN) Serial.printf("%lu ", (unsigned long)analogReadMilliVolts(pin)); Serial.println(); break;
    case 'l': digitalWrite(SALIDA, n); break;
    case 'v': analogWrite(PWM, n); break;
    case 'f': Serial.println(flancos); flancos = 0; break;
    case 's': Serial.printf("s %lu %lu\n", (unsigned long)oidos, (unsigned long)buenos); break;
    case 'R': Serial.println("adios"); Serial.flush(); ESP.restart();
  }
}
