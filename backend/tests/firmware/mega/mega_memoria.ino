// Memoria de programa de 256 kB: RAMPZ, ELPM (pgm_read_byte), EIND y llamadas de tres bytes.
#include <avr/pgmspace.h>

const uint8_t DATOS[32] PROGMEM = {
  0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15,
  16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31
};

__attribute__((noinline)) uint16_t suma(uint16_t a, uint16_t b) { return a + b; }

void setup() {
  Serial.begin(115200);
  volatile uint8_t *rampz = (volatile uint8_t *)0x5B;
  volatile uint8_t *eind = (volatile uint8_t *)0x5C;
  *rampz = 2;
  uint8_t r = *rampz;
  *rampz = 0;
  *eind = 1;
  uint8_t e = *eind;
  *eind = 0;
  Serial.print("rampz ");
  Serial.println(r);
  Serial.print("eind ");
  Serial.println(e);

  uint16_t total = 0;
  for (uint8_t i = 0; i < 32; i++) total += pgm_read_byte(&DATOS[i]);
  Serial.print("pgm ");
  Serial.println(total);
  Serial.print("suma ");
  Serial.println(suma(1000, 234));
  Serial.println("listo");
}

void loop() { delay(100); }
