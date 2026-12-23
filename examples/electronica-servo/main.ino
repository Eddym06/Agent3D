// Barrera de aparcamiento: un servo mueve el brazo y la pantalla dice qué está haciendo.
// Por el monitor serie se le puede escribir «abrir», «cerrar» o «auto».
#include <Servo.h>
#include "pantalla.h"

const int PIN_SERVO = 9;
const int CERRADA = 0, ABIERTA = 90;         // grados
const unsigned long ESPERA = 2500;           // ms entre maniobras en automático
const unsigned long PASO = 15;               // ms por grado

Servo servo;
Pantalla pantalla(0x27);

int angulo = CERRADA, meta = CERRADA;
bool automatico = true;
unsigned long ultimoPaso = 0, quietaDesde = 0;

void decir(const char* texto) {
  char linea[17];
  snprintf(linea, sizeof linea, "%-16s", texto);
  pantalla.cursor(0, 0);
  pantalla.print(linea);
  Serial.println(texto);
}

void mostrarAngulo() {
  char linea[17];
  snprintf(linea, sizeof linea, "Angulo: %3d", angulo);
  pantalla.cursor(0, 1);
  pantalla.print(linea);
  pantalla.write(0xDF);  // El signo de grados, en la letra del chip
}

void mover(int nueva) {
  if (nueva == meta) return;
  meta = nueva;
  decir(meta == ABIERTA ? "Abriendo" : "Cerrando");
}

void setup() {
  Serial.begin(9600);
  Serial.setTimeout(20);
  servo.attach(PIN_SERVO, 500, 2500);
  servo.write(angulo);
  pantalla.iniciar();
  decir("Barrera cerrada");
  mostrarAngulo();
}

void loop() {
  if (Serial.available()) {
    String orden = Serial.readStringUntil('\n');
    orden.trim();
    automatico = orden == "auto";
    if (orden == "abrir") mover(ABIERTA);
    if (orden == "cerrar") mover(CERRADA);
  }

  unsigned long ahora = millis();
  if (angulo != meta) {
    if (ahora - ultimoPaso >= PASO) {
      ultimoPaso = ahora;
      angulo += angulo < meta ? 1 : -1;
      servo.write(angulo);
      if (angulo % 5 == 0) mostrarAngulo();
      if (angulo == meta) {
        decir(meta == ABIERTA ? "Barrera abierta" : "Barrera cerrada");
        quietaDesde = ahora;
      }
    }
  } else if (automatico && ahora - quietaDesde >= ESPERA) {
    mover(meta == ABIERTA ? CERRADA : ABIERTA);
  }
}
