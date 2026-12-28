// Carrito que anda solo y esquiva. Arduino Mega + L298N + 3 HC-SR04 + servo.
#include <Servo.h>

const int ENA = 8, IN1 = 4, IN2 = 5;   // motor izquierdo
const int ENB = 9, IN3 = 6, IN4 = 7;   // motor derecho (cableado cruzado)
const int PIN_SERVO = 10;
const int TRIG_D = 30, ECHO_D = 31;    // delante (sobre el servo)
const int TRIG_I = 32, ECHO_I = 33;    // izquierda
const int TRIG_R = 34, ECHO_R = 35;    // derecha

const int TOPE = 150;                  // PWM maximo: deja el motor por debajo de 6 V
const int CRUCERO = 105;
const int DESPACIO = 85;
const int GIRO = 150;
const long FRENAR_CM = 32;             // frena si hay algo mas cerca
const long AVISO_CM = 60;              // empieza a ir despacio
const long LIBRE_CM = 45;              // deja de girar
const long ESPACIO_CM = 60;            // con la pared delante, despacio

enum Estado { AVANZA, FRENA, MIRA_IZQ, MIRA_DER, GIRA, RETROCEDE };
Estado estado = AVANZA;
unsigned long desde = 0, tServo = 0, tInfo = 0, tMedida = 0;
Servo cuello;
int angulo = 90, paso = 5;
long dFrente = 400;                    // ultima lectura con el cuello mirando al frente
int intentos = 0;
unsigned long tRetro = 150;            // ms de marcha atras (unos 5 cm)
long dD = 400, dI = 400, dR = 400;
long vistoIzq = 400, vistoDer = 400;
bool turnoIzq = true, giraIzq = true;
int despejado = 0;

long medir(int trig, int echo) {
  digitalWrite(trig, LOW);
  delayMicroseconds(2);
  digitalWrite(trig, HIGH);
  delayMicroseconds(10);
  digitalWrite(trig, LOW);
  unsigned long t = pulseIn(echo, HIGH, 15000UL);
  return t == 0 ? 400 : (long)(t / 58);
}

// Velocidad de cada rueda: positiva adelante, negativa atras, 0 frenada
void rueda(int en, int a, int b, int v) {
  digitalWrite(a, v > 0 ? HIGH : LOW);
  digitalWrite(b, v < 0 ? HIGH : LOW);
  analogWrite(en, v == 0 ? TOPE : min(abs(v), TOPE));   // con a = b y habilitado, frena
}

void mover(int izq, int der) {
  rueda(ENA, IN1, IN2, izq);
  rueda(ENB, IN3, IN4, der);
}

void cambiar(Estado e) {
  estado = e;
  desde = millis();
}

void setup() {
  for (int p = 4; p <= 9; p++) pinMode(p, OUTPUT);
  pinMode(TRIG_D, OUTPUT); pinMode(ECHO_D, INPUT);
  pinMode(TRIG_I, OUTPUT); pinMode(ECHO_I, INPUT);
  pinMode(TRIG_R, OUTPUT); pinMode(ECHO_R, INPUT);
  cuello.attach(PIN_SERVO, 500, 2500);
  cuello.write(angulo);
  Serial.begin(115200);
  mover(0, 0);
  desde = millis();
}

void loop() {
  unsigned long ahora = millis();

  // medidas: la de delante siempre, las de los lados por turnos, cada 30 ms
  if (ahora - tMedida >= 30) {
    tMedida = ahora;
    dD = medir(TRIG_D, ECHO_D);
    if (turnoIzq) dI = medir(TRIG_I, ECHO_I);
    else dR = medir(TRIG_R, ECHO_R);
    turnoIzq = !turnoIzq;
    // solo cuenta como "frente" cuando el cuello mira casi recto: de lado, una pared plana no devuelve eco
    if (angulo >= 75 && angulo <= 105) dFrente = dD;
    if (estado == GIRA) despejado = dD > LIBRE_CM ? despejado + 1 : 0;
  }

  switch (estado) {
    case AVANZA: {
      // andando mira casi recto (70 a 110); el barrido de 45 a 135 es al parar
      if (ahora - tServo >= 25) {
        tServo = ahora;
        angulo += paso;
        if (angulo >= 110 || angulo <= 70) paso = -paso;
        cuello.write(angulo);
      }
      if (ahora < 600) { mover(0, 0); break; }
      if (dD < FRENAR_CM && angulo >= 75 && angulo <= 105) dFrente = dD;
      if (dFrente < FRENAR_CM) { mover(0, 0); intentos = 0; tRetro = 150; cambiar(FRENA); break; }
      int v = (dD < AVISO_CM || dFrente < ESPACIO_CM) ? DESPACIO : CRUCERO;
      int izq = v, der = v;
      if (dI < 10) der = v - 30;        // pared cerca a la izquierda: abre a la derecha
      else if (dR < 10) izq = v - 30;   // pared cerca a la derecha: abre a la izquierda
      mover(izq, der);
      break;
    }
    case FRENA:
      // frenado activo: marcha atras muy breve y despues freno
      if (ahora - desde < 90) mover(-TOPE, -TOPE);
      else mover(0, 0);
      if (ahora - desde > 250) { angulo = 135; cuello.write(angulo); cambiar(MIRA_IZQ); }
      break;
    case MIRA_IZQ:
      mover(0, 0);
      if (ahora - desde > 350) {
        vistoIzq = dD + dI;
        angulo = 45; cuello.write(angulo); cambiar(MIRA_DER);
      }
      break;
    case MIRA_DER:
      mover(0, 0);
      if (ahora - desde > 350) {
        vistoDer = dD + dR;
        giraIzq = vistoIzq >= vistoDer;
        angulo = 90; cuello.write(angulo);
        despejado = 0;
        Serial.print("libre izq "); Serial.print(vistoIzq);
        Serial.print(" der "); Serial.print(vistoDer);
        Serial.println(giraIzq ? " -> giro izquierda" : " -> giro derecha");
        // si la pared esta cerca, primero se aparta unos 5 cm
        cambiar(dFrente < 40 ? RETROCEDE : GIRA);
      }
      break;
    case GIRA:
      // gira sobre si mismo hasta que el sensor de delante, mirando recto, deja de ver pared
      if (giraIzq) mover(-GIRO, GIRO);
      else mover(GIRO, -GIRO);
      if (ahora - desde < 260) despejado = 0;
      if (despejado >= 2) {
        dFrente = dD;
        mover(0, 0);
        cambiar(AVANZA);
      } else if (ahora - desde > 2500) {
        mover(0, 0);
        intentos++;
        tRetro = 300;
        Serial.println("sigue tapado: retrocedo");
        cambiar(RETROCEDE);
      }
      break;
    case RETROCEDE:
      mover(-DESPACIO, -DESPACIO);
      if (ahora - desde > tRetro) {
        mover(0, 0);
        if (intentos >= 2) giraIzq = !giraIzq;
        despejado = 0;
        angulo = 90; cuello.write(angulo);
        cambiar(GIRA);
      }
      break;
  }

  if (ahora - tInfo >= 200) {
    tInfo = ahora;
    Serial.print("estado "); Serial.print(estado);
    Serial.print(" cuello "); Serial.print(angulo);
    Serial.print(" D "); Serial.print(dD);
    Serial.print(" I "); Serial.print(dI);
    Serial.print(" R "); Serial.println(dR);
  }
}
