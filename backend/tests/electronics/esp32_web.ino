// Una página que mueve un servo (GPIO18) y enciende un LED (GPIO2). Red y clave inventadas: solo existen en el emulador.
#include <WiFi.h>
#include <WebServer.h>

const char* RED = "Agent3D";
const char* CLAVE = "agent3d-taller";
const int SERVO = 18, LUZ = 2;
WebServer web(80);
int angulo = 90;

void mover(int grados) {
  angulo = constrain(grados, 0, 180);
  ledcWrite(SERVO, (500 + angulo * 2000 / 180) * 16383L / 20000);
}

void pagina() {
  String s = "<!doctype html><html lang=es><meta charset=utf-8><meta name=viewport content='width=device-width'><title>Servo</title>"
             "<body style='font:18px sans-serif;margin:2em'><h1>Servo a " + String(angulo) + " grados</h1>"
             "<p><a href='/servo?a=0'>0</a> &nbsp; <a href='/servo?a=90'>90</a> &nbsp; <a href='/servo?a=180'>180</a></p>"
             "<p><a href='/luz?on=1'>Encender</a> &nbsp; <a href='/luz?on=0'>Apagar</a></p></body></html>";
  web.send(200, "text/html", s);
}

void volver() { web.sendHeader("Location", "/"); web.send(303); }

void setup() {
  Serial.begin(115200);
  pinMode(LUZ, OUTPUT);
  ledcAttach(SERVO, 50, 14);
  mover(90);
  WiFi.begin(RED, CLAVE);
  while (WiFi.status() != WL_CONNECTED) delay(100);
  Serial.print("Conectada: ");
  Serial.println(WiFi.localIP());
  web.on("/", pagina);
  web.on("/servo", [] { mover(web.arg("a").toInt()); volver(); });
  web.on("/luz", [] { digitalWrite(LUZ, web.arg("on") == "1"); volver(); });
  web.on("/fuera", [] {  // 192.0.2.1 es una dirección reservada para ejemplos: no es de nadie
    WiFiClient c;
    web.send(200, "text/plain", c.connect("192.0.2.1", 80, 3000) && c.print("hola") && (delay(500), c.connected()) ? "sale" : "no sale");
  });
  web.begin();
}

void loop() { web.handleClient(); delay(2); }
