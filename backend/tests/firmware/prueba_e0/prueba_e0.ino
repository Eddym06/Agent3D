// Programa de la prueba E-0. El mismo archivo sirve para Arduino Uno y para ESP32.
// Fase 1: pulsos de servo de 1000, 1500 y 2000 us cada 20 ms.
// Fase 2: escribe "Hola" y lee dos bytes por I2C.
// Fase 3: lee un botón y un pin analógico.
// Fase 4: un segundo de cuentas sin descanso, el peor caso de velocidad.
#include <Wire.h>

#if defined(ESP32)
#if CONFIG_IDF_TARGET_ESP32S3
const int PIN_SERVO = 18, PIN_BUTTON = 4, PIN_KNOB = 5;
#elif CONFIG_IDF_TARGET_ESP32C3
const int PIN_SERVO = 7, PIN_BUTTON = 6, PIN_KNOB = 1;
#else
const int PIN_SERVO = 18, PIN_BUTTON = 4, PIN_KNOB = 34;
#endif
void servoBegin() { ledcAttach(PIN_SERVO, 50, 14); }
void servoWrite(int us) { ledcWrite(PIN_SERVO, (uint32_t)((us * 16384L + 10000) / 20000)); }
#else
#include <Servo.h>
const int PIN_SERVO = 9, PIN_BUTTON = 2, PIN_KNOB = A0;
Servo servo;
void servoBegin() { servo.attach(PIN_SERVO); }
void servoWrite(int us) { servo.writeMicroseconds(us); }
#endif

const int DISPLAY_ADDR = 0x27;
const int SENSOR_ADDR = 0x48;

void setup() {
  Serial.begin(115200);
  servoBegin();
  const int pulses[] = {1000, 1500, 2000};
  for (int us : pulses) {
    servoWrite(us);
    Serial.print("pulso ");
    Serial.println(us);
    delay(200);
  }

  Wire.begin();
  Wire.beginTransmission(DISPLAY_ADDR);
  Wire.print("Hola");
  Serial.print("pantalla ");
  Serial.println(Wire.endTransmission());

  Wire.beginTransmission(0x11);  // Aquí no hay nadie: tiene que fallar.
  Serial.print("ausente ");
  Serial.println(Wire.endTransmission());

  Wire.beginTransmission(SENSOR_ADDR);
  Wire.write(0);
  Wire.endTransmission(false);
  Wire.requestFrom(SENSOR_ADDR, 2);
  int raw = Wire.read() << 8;
  raw |= Wire.read();
  Serial.print("sensor ");
  Serial.println(raw);

  pinMode(PIN_BUTTON, INPUT_PULLUP);
  delay(1);
  Serial.print("boton ");
  Serial.println(digitalRead(PIN_BUTTON));
  Serial.print("analogico ");
  Serial.println(analogRead(PIN_KNOB));

  Serial.println("cuentas");
  unsigned long start = millis();
  volatile unsigned long n = 0;
  while (millis() - start < 1000) n += 1;
  Serial.print("fin ");
  Serial.println(millis() - start);
}

void loop() { delay(100); }
