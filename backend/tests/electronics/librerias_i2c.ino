// Los chips I2C con sus librerías de verdad. Una letra por chip: b BMP280, h SHT31, i INA219, c TCS34725, r reloj, v VL53L0X.
#include <Wire.h>
#include <Adafruit_BMP280.h>
#include <Adafruit_SHT31.h>
#include <Adafruit_INA219.h>
#include <Adafruit_TCS34725.h>
#include <RTClib.h>
#include <VL53L0X.h>

Adafruit_BMP280 bmp;
Adafruit_SHT31 sht;
Adafruit_INA219 ina;
Adafruit_TCS34725 tcs(TCS34725_INTEGRATIONTIME_50MS, TCS34725_GAIN_4X);
RTC_DS3231 rtc;
VL53L0X range;

void setup() {
  Serial.begin(115200);
  Wire.begin();
}

void loop() {
  if (!Serial.available()) return;
  char c = Serial.read();
  if (c == 'b') {
    if (!bmp.begin(0x76)) { Serial.println(F("falta")); return; }
    delay(50);
    Serial.print(bmp.readTemperature()); Serial.print(' '); Serial.println(bmp.readPressure() / 100);
  } else if (c == 'h') {
    if (!sht.begin(0x44)) { Serial.println(F("falta")); return; }
    float t, h;
    if (!sht.readBoth(&t, &h)) { Serial.println(F("crc")); return; }
    Serial.print(t); Serial.print(' '); Serial.println(h);
  } else if (c == 'i') {
    if (!ina.begin()) { Serial.println(F("falta")); return; }
    delay(20);
    Serial.print(ina.getBusVoltage_V()); Serial.print(' '); Serial.println(ina.getCurrent_mA());
  } else if (c == 'c') {
    if (!tcs.begin()) { Serial.println(F("falta")); return; }
    uint16_t r, g, b, all;
    tcs.getRawData(&r, &g, &b, &all);
    Serial.print(all); Serial.print(' '); Serial.print(r); Serial.print(' '); Serial.print(g); Serial.print(' '); Serial.println(b);
  } else if (c == 'r') {
    if (!rtc.begin()) { Serial.println(F("falta")); return; }
    rtc.adjust(DateTime(2027, 3, 15, 8, 30, 0));
    delay(1100);
    DateTime now = rtc.now();
    Serial.print(now.year()); Serial.print(' '); Serial.print(now.month()); Serial.print(' '); Serial.print(now.day()); Serial.print(' ');
    Serial.print(now.minute()); Serial.print(' '); Serial.println(rtc.getTemperature());
  } else if (c == 'v') {
    range.setTimeout(500);
    if (!range.init()) { Serial.println(F("falta")); return; }
    uint16_t mm = range.readRangeSingleMillimeters();
    Serial.print(range.timeoutOccurred() ? F("tarde ") : F("ok ")); Serial.println(mm);
  }
}
