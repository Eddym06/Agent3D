// Servo con los temporizadores de 16 bits de la Mega, Timer0 para millis(), interrupción externa y velocidad.
#include <Servo.h>

Servo servo;
volatile uint32_t pulsos = 0;

void cuenta() { pulsos++; }

void setup() {
  Serial.begin(115200);
  pinMode(2, INPUT_PULLUP);
  attachInterrupt(digitalPinToInterrupt(2), cuenta, RISING);
  servo.attach(9, 500, 2500);
  const int anchos[] = {1000, 1500, 2000};
  for (int us : anchos) {
    servo.writeMicroseconds(us);
    Serial.print("pulso ");
    Serial.println(us);
    delay(200);
  }

  Serial.println("cuentas");
  unsigned long inicio = millis();
  volatile unsigned long n = 0;
  while (millis() - inicio < 1000) n += 1;
  Serial.print("fin ");
  Serial.println(millis() - inicio);
  Serial.print("pulsos ");
  Serial.println(pulsos);
  Serial.println("listo");
}

void loop() { delay(100); }
