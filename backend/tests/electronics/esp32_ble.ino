// Se anuncia por Bluetooth y deja leer y escribir un ángulo (un byte) que mueve un servo (GPIO18). Identificadores inventados.
#include <BLEDevice.h>
#include <BLEServer.h>
#include <BLEUtils.h>

const char* SERVICIO = "a3d00001-0000-4000-8000-000000000001";
const char* ANGULO = "a3d00002-0000-4000-8000-000000000001";
const int SERVO = 18;

void mover(int grados) { ledcWrite(SERVO, (500 + constrain(grados, 0, 180) * 2000 / 180) * 16383L / 20000); }

class Escucha : public BLECharacteristicCallbacks {
  void onWrite(BLECharacteristic* c) override {
    String v = c->getValue();
    if (v.length() == 0) return;
    int g = (uint8_t)v[0];
    mover(g);
    Serial.printf("Angulo %d\n", g);
  }
};

void setup() {
  Serial.begin(115200);
  ledcAttach(SERVO, 50, 14);
  mover(90);
  BLEDevice::init("Agent3D-servo");
  BLEServer* s = BLEDevice::createServer();
  BLEService* v = s->createService(SERVICIO);
  BLECharacteristic* c = v->createCharacteristic(ANGULO, BLECharacteristic::PROPERTY_READ | BLECharacteristic::PROPERTY_WRITE);
  uint8_t inicio = 90;
  c->setValue(&inicio, 1);
  c->setCallbacks(new Escucha());
  v->start();
  BLEDevice::getAdvertising()->addServiceUUID(SERVICIO);
  BLEDevice::startAdvertising();
  Serial.println("Anunciando");
}

void loop() { delay(20); }
