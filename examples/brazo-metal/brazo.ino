// Brazo de metal: coge un objeto, lo levanta, gira, lo deja y vuelve. ESP32 DevKit V1, C++ de Arduino (núcleo 3.x).
// Las señales salen por los GPIO 13, 14, 27, 26, 25 y 33; los servos se alimentan del reductor de 6 V, no de la placa.
#include <math.h>

const int N = 6;
const int PINS[N] = {13, 14, 27, 26, 25, 33};  // base, hombro, codo, muñeca, giro, garra
const float TRAVEL = 180.0f;
const int US_MIN = 500, US_MAX = 2500;

struct Pose { const char *name; float deg[N]; uint32_t ms; };
const Pose ROUTINE[] = {
  {"casa", {90, 60, 80, 90, 90, 56}, 1500},
  {"encima", {90, 95.6, 21.7, 112.8, 90, 56}, 1500},
  {"abajo", {90, 90.2, 45.3, 94.5, 90, 56}, 1500},
  {"coge", {90, 90.2, 45.3, 94.5, 90, 98}, 800},
  {"sube", {90, 95.6, 21.7, 112.8, 90, 98}, 1500},
  {"gira", {170, 95.6, 21.7, 112.8, 150, 98}, 1500},
  {"baja", {170, 90.2, 45.3, 94.5, 150, 98}, 1500},
  {"suelta", {170, 90.2, 45.3, 94.5, 150, 56}, 800},
  {"retira", {170, 91.6, 21.4, 117, 150, 56}, 1500},
  {"vuelve", {90, 91.6, 21.4, 117, 90, 56}, 1500},
  {"casa", {90, 60, 80, 90, 90, 56}, 1500},
};
const int STEPS = sizeof(ROUTINE) / sizeof(ROUTINE[0]);

float from[N], now_[N];
int step_ = 1;
uint32_t started = 0;

void writeServo(int i, float deg) {
  now_[i] = constrain(deg, 0.0f, TRAVEL);
  uint32_t us = US_MIN + (uint32_t)((US_MAX - US_MIN) * now_[i] / TRAVEL);
  ledcWrite(PINS[i], us * 16384UL / 20000UL);  // 50 Hz con 14 bits
}

void setup() {
  Serial.begin(115200);
  for (int i = 0; i < N; i++) {
    ledcAttach(PINS[i], 50, 14);
    writeServo(i, ROUTINE[0].deg[i]);
    from[i] = now_[i];
    delay(150);  // arranque escalonado: no tiran todos a la vez
  }
  started = millis();
  Serial.println("listo");
}

void loop() {
  if (step_ >= STEPS) return;
  const Pose &to = ROUTINE[step_];
  float t = min(1.0f, (millis() - started) / (float)to.ms);
  float k = 0.5f - 0.5f * cosf(PI * t);  // arranque y frenada suaves
  for (int i = 0; i < N; i++) writeServo(i, from[i] + (to.deg[i] - from[i]) * k);
  if (t >= 1.0f) {
    Serial.printf("paso %s\n", to.name);
    for (int i = 0; i < N; i++) from[i] = to.deg[i];
    step_++;
    delay(200);
    started = millis();
    if (step_ >= STEPS) Serial.println("fin");
  }
  delay(20);
}
