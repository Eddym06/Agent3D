// Pantalla LCD de 16x2 con adaptador I2C (HD44780 + PCF8574). Escrita para Agent3D: no necesita ninguna biblioteca aparte.
// Si ya usas LiquidCrystal_I2C en tu montaje, también funciona en el simulador.
#pragma once
#include <Arduino.h>
#include <Wire.h>

class Pantalla : public Print {
 public:
  explicit Pantalla(uint8_t direccion = 0x27) : direccion(direccion) {}

  void iniciar() {
    Wire.begin();
    delay(50);  // El chip tarda en despertar.
    for (uint8_t i = 0; i < 3; i++) {
      mandar(0x30);
      delay(5);
    }
    mandar(0x20);  // Desde aquí, de cuatro en cuatro bits.
    orden(0x28);   // Dos líneas, letra de 5x8.
    orden(0x0C);   // Encendida y sin cursor.
    orden(0x06);   // Escribe hacia la derecha.
    limpiar();
  }

  void limpiar() {
    orden(0x01);
    delay(2);
  }

  void cursor(uint8_t columna, uint8_t linea) { orden(0x80 | (columna + (linea ? 0x40 : 0))); }

  void luz(bool encendida) {
    fondo = encendida ? 0x08 : 0;
    cable(0);
  }

  // Dibuja un carácter propio (0 a 7): ocho filas de cinco puntos.
  void crear(uint8_t numero, const uint8_t filas[8]) {
    orden(0x40 | ((numero & 7) << 3));
    for (uint8_t i = 0; i < 8; i++) write(filas[i]);
    orden(0x80);
  }

  size_t write(uint8_t letra) override {
    mandar((letra & 0xF0) | 1);
    mandar((letra << 4) | 1);
    return 1;
  }
  using Print::write;

 private:
  uint8_t direccion, fondo = 0x08;

  void cable(uint8_t valor) {
    Wire.beginTransmission(direccion);
    Wire.write(valor | fondo);
    Wire.endTransmission();
  }
  void mandar(uint8_t valor) {  // El chip lee cuando baja el pulso de «enable».
    cable(valor | 0x04);
    cable(valor);
  }
  void orden(uint8_t valor) {
    mandar(valor & 0xF0);
    mandar(valor << 4);
  }
};
