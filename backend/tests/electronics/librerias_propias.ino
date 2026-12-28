// Protocolos propios con sus librerías: d DS18B20 (D2), h HX711 (D3, D4), t TM1637 (D5, D6), n NeoPixel (D7).
#include <OneWire.h>
#include <DallasTemperature.h>
#include <HX711.h>
#include <TM1637Display.h>
#include <Adafruit_NeoPixel.h>

OneWire wire(2);
DallasTemperature probes(&wire);
HX711 scale;
TM1637Display display(5, 6);
Adafruit_NeoPixel ring(16, 7, NEO_GRB + NEO_KHZ800);

void setup() {
  Serial.begin(115200);
}

void loop() {
  if (!Serial.available()) return;
  char c = Serial.read();
  if (c == 'd') {
    probes.begin();
    probes.requestTemperatures();
    Serial.print(probes.getDeviceCount()); Serial.print(' '); Serial.println(probes.getTempCByIndex(0), 3);
  } else if (c == 'h') {
    scale.begin(3, 4);
    Serial.println(scale.read());
  } else if (c == 't') {
    display.setBrightness(7);
    display.showNumberDecEx(1234, 0x40, true);
    Serial.println(F("ok"));
  } else if (c == 'n') {
    ring.begin();
    ring.setPixelColor(0, ring.Color(255, 0, 0));
    ring.setPixelColor(1, ring.Color(0, 255, 0));
    ring.show();
    Serial.println(F("ok"));
  }
}
