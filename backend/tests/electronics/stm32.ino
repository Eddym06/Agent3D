// Programa de prueba de la Blue Pill: cada letra por el puerto serie pide una cosa.
#include <EEPROM.h>
#include <Wire.h>
#include <Servo.h>
#include "pantalla.h"

// pulseIn() del núcleo 3.1.0 falla en los pines 8 a 15 (guarda su máscara en 8 bits), también en la placa real
const int SERVO = PB9, TRIGO = PB12, ECO = PB4, DHT = PB3, LUZ = PA8, BOTON = PB5, VUELTA = PA1;
Servo servo;
Pantalla lcd;
Uart lidar(PA3, PA2);
volatile uint32_t pulsos = 0, avisos = 0;
void cuenta() { pulsos++; }

void setup() {
  Serial.begin(115200);
  Serial.setTimeout(5);
  lidar.begin(230400);
  pinMode(PC13, OUTPUT);
  pinMode(TRIGO, OUTPUT);
  pinMode(BOTON, INPUT_PULLUP);
  analogReadResolution(12);
  servo.attach(SERVO);
  servo.writeMicroseconds(1500);
  lcd.iniciar();
  lcd.print("Hola");
  Serial.println("listo");
}

void leerDht() {
  uint8_t b[5] = {0};
  pinMode(DHT, OUTPUT); digitalWrite(DHT, LOW); delay(2); pinMode(DHT, INPUT_PULLUP);
  pulseIn(DHT, HIGH, 1000);
  for (int i = 0; i < 40; i++) if (pulseIn(DHT, HIGH, 200) > 45) b[i / 8] |= 128 >> (i % 8);
  Serial.printf("dht %d %d\n", (uint8_t)(b[0] + b[1] + b[2] + b[3]) == b[4], ((b[2] & 127) << 8) | b[3]);
}

void loop() {
  if (!Serial.available()) return;
  char c = Serial.read();
  int n = Serial.parseInt();
  while (Serial.available()) Serial.read();
  switch (c) {
    case 'p': servo.writeMicroseconds(n); break;
    case 'l': digitalWrite(PC13, !n); break;
    case 'v': analogWriteFrequency(1000); analogWrite(LUZ, n); break;
    case 'a': Serial.printf("%lu %lu\n", analogRead(PA0) * 3300UL / 4095, analogRead(PA1) * 3300UL / 4095); break;
    case 'b': Serial.println(digitalRead(BOTON) ? "suelto" : "apretado"); break;
    case 'f': attachInterrupt(digitalPinToInterrupt(PB1), cuenta, RISING); pulsos = 0; delay(100); Serial.printf("%lu\n", pulsos); break;
    case 'c': leerDht(); break;
    case 'u': digitalWrite(TRIGO, HIGH); delayMicroseconds(10); digitalWrite(TRIGO, LOW); Serial.printf("eco %lu\n", pulseIn(ECO, HIGH, 30000)); break;
    case 'm': {
      Wire.beginTransmission(0x68); Wire.write(0x6b); Wire.write(0); Wire.endTransmission();
      Wire.beginTransmission(0x68); Wire.write(0x3b); Wire.endTransmission(false); Wire.requestFrom(0x68, 6);
      int16_t v[3]; for (int i = 0; i < 3; i++) { v[i] = Wire.read() << 8; v[i] |= Wire.read(); }
      Serial.printf("imu %d %d %d\n", v[2], v[0], v[1]);
      break;
    }
    case 's': { uint32_t t = millis(), k = 0; while (millis() - t < 300) while (lidar.available()) { lidar.read(); k++; } Serial.printf("lidar %lu\n", k); break; }
    case 't': lcd.limpiar(); lcd.print("STM32"); break;
    case 'e': Serial.printf("habia %d\n", EEPROM.read(5)); EEPROM.write(5, n); break;
    case 'g': {
      HardwareTimer reloj(TIM3);
      reloj.setOverflow(1000, HERTZ_FORMAT); reloj.attachInterrupt([]() { avisos++; });
      avisos = 0; uint32_t t = micros(); reloj.resume(); delay(100); reloj.pause();
      Serial.printf("avisos %lu en %lu\n", avisos, micros() - t);
      break;
    }
    case 'R': Serial.println("adios"); Serial.flush(); NVIC_SystemReset();
  }
}
