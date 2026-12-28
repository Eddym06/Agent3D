// La OLED con la librería de Adafruit: un cuadrado en la esquina y un texto.
#include <Wire.h>
#include <Adafruit_SSD1306.h>

Adafruit_SSD1306 screen(128, 64, &Wire, -1);

void setup() {
  Serial.begin(115200);
}

void loop() {
  if (!Serial.available()) return;
  if (Serial.read() != 'o') return;
  if (!screen.begin(SSD1306_SWITCHCAPVCC, 0x3C)) { Serial.println(F("falta")); return; }
  screen.clearDisplay();
  screen.fillRect(0, 0, 8, 8, SSD1306_WHITE);
  screen.setTextColor(SSD1306_WHITE);
  screen.setCursor(0, 16);
  screen.print(F("Agent3D"));
  screen.display();
  Serial.println(F("pintado"));
}
