
#include <WiFi.h>
#include <HTTPClient.h>
#include <Wire.h>
#include <Adafruit_HTU21DF.h>

// CONFIGURACION WIFI
const char* ssid = "StayGuard";
const char* password = "TU_CONTRASEÑA";

// DIRECCION DE FIWARE
const char* url = "http://192.168.137.1:1026/v2/entities/StayGuard01/attrs";

// PINES DEL ESP32
const int PIN_PUERTA = 32;
const int PIN_AGUA = 34;

// CONFIGURACION
const int UMBRAL_AGUA = 200;
const unsigned long INTERVALO_ENVIO = 5000;

unsigned long ultimoEnvio = 0;

// SENSOR DE TEMPERATURA Y HUMEDAD
Adafruit_HTU21DF sensor;
bool sensorAmbientalOK = false;

void setup() {
  Serial.begin(115200);

  // Configurar los pines
  pinMode(PIN_PUERTA, INPUT_PULLUP);
  pinMode(PIN_AGUA, INPUT);

  analogReadResolution(12);

  // Inicializar sensor ambiental
  Wire.begin(21, 22);

  sensorAmbientalOK = sensor.begin();

  if (sensorAmbientalOK) {
    Serial.println("HTU21D-F conectado correctamente");
  } else {
    Serial.println("ERROR: Sensor ambiental no detectado");
  }

  // Conectar al WiFi
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(ssid, password);

  Serial.println("Iniciando StayGuard...");
}

void loop() {

  // 1. LEER PUERTA
  int puertaAbierta = digitalRead(PIN_PUERTA) == HIGH;

  // 2. LEER SENSOR DE AGUA
  int nivelAgua = analogRead(PIN_AGUA);
  int fugaAgua = nivelAgua >= UMBRAL_AGUA;

  // 4. ENVIAR DATOS CADA 5 SEGUNDOS
  if (millis() - ultimoEnvio >= INTERVALO_ENVIO) {

    ultimoEnvio = millis();

    float temperatura = NAN;
    float humedad = NAN;

    if (sensorAmbientalOK) {
      temperatura = sensor.readTemperature();
      humedad = sensor.readHumidity();
    }

    // Mostrar datos en el Monitor Serie
    Serial.println("-----------------------");

    Serial.print("Puerta: ");
    Serial.println(puertaAbierta ? "ABIERTA" : "CERRADA");

    Serial.print("Nivel de agua: ");
    Serial.println(nivelAgua);

    Serial.print("Fuga: ");
    Serial.println(fugaAgua ? "DETECTADA" : "SIN FUGA");

    Serial.print("Temperatura: ");
    Serial.println(temperatura);

    Serial.print("Humedad: ");
    Serial.println(humedad);

    // 5. CONSTRUIR JSON
    String json = "{";

    json += "\"doorOpen\":{\"type\":\"Number\",\"value\":"
            + String(puertaAbierta) + "},";

    json += "\"waterLeak\":{\"type\":\"Number\",\"value\":"
            + String(fugaAgua) + "},";

    json += "\"waterLevel\":{\"type\":\"Number\",\"value\":"
            + String(nivelAgua) + "}";

    if (!isnan(temperatura)) {
      json += ",\"temperature\":{\"type\":\"Number\",\"value\":"
              + String(temperatura, 2) + "}";
    }

    if (!isnan(humedad)) {
      json += ",\"relativeHumidity\":{\"type\":\"Number\",\"value\":"
              + String(humedad, 2) + "}";
    }

    json += "}";

    // 6. ENVIAR A FIWARE
    if (WiFi.status() == WL_CONNECTED) {

      HTTPClient http;

      http.begin(url);
      http.setConnectTimeout(1500);
      http.setTimeout(2000);
      http.addHeader("Content-Type", "application/json");

      int respuesta = http.PATCH(json);

      Serial.print("Codigo HTTP: ");
      Serial.println(respuesta);

      if (respuesta == 204) {
        Serial.println("Datos enviados correctamente a FIWARE");
      } else {
        Serial.println("Error al enviar los datos");
      }

      http.end();

    } else {
      Serial.println("WiFi desconectado");
    }
  }

  delay(100);
}
