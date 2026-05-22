/*
 ================================================================
  Smart Solid Waste Management System
  Arduino Firmware — Smart Bin Sensor Unit v1.0
 ================================================================
  Hardware:
    • Arduino Uno R3
    • HC-SR04 Ultrasonic Sensor  (Trig=9, Echo=10)
    • ESP8266 WiFi Module        (RX=2, TX=3  SoftwareSerial)
    • LED Green  (Pin 4) — fill 0–50%
    • LED Yellow (Pin 5) — fill 50–80%
    • LED Red    (Pin 6) — fill ≥80% (alert)

  Wiring:
    HC-SR04 VCC  → 5V       HC-SR04 GND → GND
    HC-SR04 TRIG → Pin 9    HC-SR04 ECHO → Pin 10
    ESP8266 RX   → Pin 3    ESP8266 TX   → Pin 2
    ESP8266 VCC  → 3.3V     ESP8266 GND  → GND
    LED Green  (220Ω) → Pin 4
    LED Yellow (220Ω) → Pin 5
    LED Red    (220Ω) → Pin 6
 ================================================================
*/

#include <SoftwareSerial.h>

// ── Configuration — EDIT THESE ──────────────
const char* WIFI_SSID     = "YOUR_WIFI_SSID";
const char* WIFI_PASS     = "YOUR_WIFI_PASSWORD";
const char* SERVER_IP     = "192.168.1.100";   // Flask server IP
const int   SERVER_PORT   = 5000;
const char* BIN_ID        = "BIN_001";
const float BIN_LAT       = 18.5204;
const float BIN_LON       = 73.8567;
const int   BIN_HEIGHT_CM = 50;    // Total bin height in cm
const int   SENSOR_OFFSET = 5;     // Sensor mounted 5cm from top
const int   THRESHOLD_PCT = 80;    // Alert threshold %
const long  INTERVAL_MS   = 300000; // Send every 5 minutes

// ── Pins ─────────────────────────────────────
#define TRIG_PIN   9
#define ECHO_PIN   10
#define LED_GREEN  4
#define LED_YELLOW 5
#define LED_RED    6

SoftwareSerial espSerial(2, 3); // RX, TX

long lastSendTime  = 0;
bool wifiReady     = false;

// ════════════════════════════════════════════
void setup() {
  Serial.begin(9600);
  espSerial.begin(115200);

  pinMode(TRIG_PIN,   OUTPUT);
  pinMode(ECHO_PIN,   INPUT);
  pinMode(LED_GREEN,  OUTPUT);
  pinMode(LED_YELLOW, OUTPUT);
  pinMode(LED_RED,    OUTPUT);

  Serial.println(F("[ Smart Waste Bin Booting... ]"));
  blinkAll(3);
  wifiReady = connectWiFi();

  if (wifiReady) {
    Serial.println(F("[OK] WiFi Connected"));
    setLEDs(0);
  } else {
    Serial.println(F("[WARN] WiFi failed - offline mode"));
    digitalWrite(LED_RED, HIGH);
  }
}

// ════════════════════════════════════════════
void loop() {
  long now = millis();
  if (now - lastSendTime >= INTERVAL_MS || lastSendTime == 0) {
    lastSendTime = now;

    float distCm = avgDistance(5);
    if (distCm < 0) { Serial.println(F("[ERR] Sensor error")); return; }

    // fill% = (usable depth filled) / usable depth * 100
    int usable  = BIN_HEIGHT_CM - SENSOR_OFFSET;
    float depth = usable - (distCm - SENSOR_OFFSET);
    if (depth < 0) depth = 0;
    int fill = constrain((int)((depth / usable) * 100.0), 0, 100);

    Serial.print(F("[DATA] Distance=")); Serial.print(distCm);
    Serial.print(F("cm  Fill=")); Serial.print(fill); Serial.println(F("%"));

    setLEDs(fill);

    if (wifiReady) sendToServer(fill, distCm);
  }
  delay(100);
}

// ════════════════════════════════════════════
// SENSOR
// ════════════════════════════════════════════
float measureOnce() {
  digitalWrite(TRIG_PIN, LOW);  delayMicroseconds(2);
  digitalWrite(TRIG_PIN, HIGH); delayMicroseconds(10);
  digitalWrite(TRIG_PIN, LOW);
  long dur = pulseIn(ECHO_PIN, HIGH, 30000);
  if (dur == 0) return -1;
  return (dur * 0.034) / 2.0;
}

float avgDistance(int n) {
  float sum = 0; int ok = 0;
  for (int i = 0; i < n; i++) {
    float d = measureOnce();
    if (d > 1 && d < 400) { sum += d; ok++; }
    delay(60);
  }
  return ok ? sum / ok : -1;
}

// ════════════════════════════════════════════
// LEDs
// ════════════════════════════════════════════
void setLEDs(int fill) {
  digitalWrite(LED_GREEN,  LOW);
  digitalWrite(LED_YELLOW, LOW);
  digitalWrite(LED_RED,    LOW);
  if      (fill < 50)           digitalWrite(LED_GREEN,  HIGH);
  else if (fill < THRESHOLD_PCT)digitalWrite(LED_YELLOW, HIGH);
  else {
    for (int i=0;i<4;i++){
      digitalWrite(LED_RED, HIGH); delay(200);
      digitalWrite(LED_RED, LOW);  delay(200);
    }
    digitalWrite(LED_RED, HIGH);
  }
}

void blinkAll(int n) {
  for (int i=0;i<n;i++){
    digitalWrite(LED_GREEN,HIGH);digitalWrite(LED_YELLOW,HIGH);digitalWrite(LED_RED,HIGH);
    delay(250);
    digitalWrite(LED_GREEN,LOW); digitalWrite(LED_YELLOW,LOW); digitalWrite(LED_RED,LOW);
    delay(250);
  }
}

// ════════════════════════════════════════════
// WiFi / HTTP
// ════════════════════════════════════════════
bool connectWiFi() {
  espAt("AT");          delay(800);
  espAt("AT+CWMODE=1"); delay(800);
  String cmd = "AT+CWJAP=\""; cmd+=WIFI_SSID; cmd+="\",\""; cmd+=WIFI_PASS; cmd+="\"";
  espAt(cmd); delay(8000);
  String r = espSerial.readString();
  return r.indexOf("OK")>=0 || r.indexOf("ALREADY")>=0;
}

void sendToServer(int fill, float dist) {
  // Build JSON
  String json = "{\"bin_id\":\""; json+=BIN_ID;
  json+="\",\"fill_pct\":"; json+=fill;
  json+=",\"distance_cm\":"; json+=dist;
  json+=",\"lat\":"; json+=String(BIN_LAT,6);
  json+=",\"lon\":"; json+=String(BIN_LON,6); json+="}";

  String tcp = "AT+CIPSTART=\"TCP\",\""; tcp+=SERVER_IP; tcp+="\","; tcp+=SERVER_PORT;
  espAt(tcp); delay(2000);

  String req  = "POST /api/bin/update HTTP/1.1\r\n";
  req += "Host: "; req+=SERVER_IP; req+="\r\n";
  req += "Content-Type: application/json\r\n";
  req += "Content-Length: "; req+=json.length(); req+="\r\n";
  req += "Connection: close\r\n\r\n";
  req += json;

  String send = "AT+CIPSEND="; send+=req.length();
  espAt(send); delay(800);
  espSerial.print(req); delay(3000);

  Serial.print(F("[HTTP] ")); Serial.println(espSerial.readString().substring(0,80));
  espAt("AT+CIPCLOSE");
}

void espAt(String cmd) {
  espSerial.println(cmd); delay(400);
  while(espSerial.available()) Serial.write(espSerial.read());
}
