// Los cuatro puertos serie de la Mega: Serial (USB), Serial1, Serial2 y Serial3.
// Se compila para arduino:avr:mega y se corre en el emulador; lo que reciba por Serial1/2/3 lo saca por Serial.
void setup() {
  Serial.begin(115200);
  Serial1.begin(115200);
  Serial2.begin(115200);
  Serial3.begin(115200);
  Serial.println("serie0");
  Serial1.println("serie1");
  Serial2.println("serie2");
  Serial3.println("serie3");
  delay(20);
  Serial.println("listo");
}

void loop() {
  if (Serial1.available()) Serial.print((char)Serial1.read());
  if (Serial2.available()) Serial.print((char)Serial2.read());
  if (Serial3.available()) Serial.print((char)Serial3.read());
  delay(1);
}
