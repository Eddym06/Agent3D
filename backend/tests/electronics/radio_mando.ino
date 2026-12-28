// nRF24L01+ con la librería RF24 (CE en 9, CSN en 10) y receptor infrarrojo con IRremote en D2.
//   s: envía "hola" y dice si llegó; lo que reciba por radio o por infrarrojo, lo cuenta solo
#include <SPI.h>
#include <RF24.h>
#define DECODE_NEC
#include <IRremote.hpp>

RF24 radio(9, 10);
const byte direccion[6] = "00001";

void setup() {
  Serial.begin(115200);
  IrReceiver.begin(2);
  Serial.println(radio.begin() ? "radio" : "sinradio");
  radio.openWritingPipe(direccion);
  radio.openReadingPipe(1, direccion);
  radio.startListening();
}

void loop() {
  if (IrReceiver.decode()) {
    Serial.print("ir:");
    Serial.print(IrReceiver.decodedIRData.address);
    Serial.print(':');
    Serial.println(IrReceiver.decodedIRData.command);
    IrReceiver.resume();
  }
  if (radio.available()) {
    char texto[33] = {0};
    radio.read(texto, 32);
    Serial.print("rx:");
    Serial.println(texto);
  }
  if (Serial.available() && Serial.read() == 's') {
    radio.stopListening();
    const char hola[] = "hola";
    Serial.println(radio.write(&hola, sizeof hola) ? "enviado" : "perdido");
    radio.startListening();
  }
}
