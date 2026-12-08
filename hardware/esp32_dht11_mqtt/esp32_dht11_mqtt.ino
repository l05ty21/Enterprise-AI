/**
 * 第二步：ESP32-S3 + DHT11 通过 Wi‑Fi / MQTT 上报温湿度
 *
 * 接线同串口示例：
 *   DHT11 VCC -> ESP32 3V3
 *   DHT11 DAT -> ESP32 GPIO4
 *   DHT11 GND -> ESP32 GND
 *
 * 库（Arduino IDE → 库管理器）：
 *   - DHT sensor library（Adafruit）
 *   - Adafruit Unified Sensor
 *   - PubSubClient（Nick O'Leary）
 *
 * 使用前：
 *   1. 复制 secrets.h.example 为 secrets.h，填 Wi‑Fi 与电脑 IP
 *   2. 电脑也连同一 Wi‑Fi / 热点，并启动 EMQX（1883）
 */

#include <WiFi.h>
#include <PubSubClient.h>
#include <DHT.h>
#include "secrets.h"

#define DHTPIN 4
#define DHTTYPE DHT11
#define DEVICE_ID "esp32-s3-01"
#define MQTT_TOPIC "enterprise/sensors/dht11"
#define REPORT_INTERVAL_MS 5000

DHT dht(DHTPIN, DHTTYPE);
WiFiClient wifiClient;
PubSubClient mqtt(wifiClient);

unsigned long lastReportAt = 0;

void connectWifi() {
  if (WiFi.status() == WL_CONNECTED) {
    return;
  }

  Serial.printf("连接 Wi‑Fi: %s\n", WIFI_SSID);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

  unsigned long start = millis();
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
    if (millis() - start > 30000) {
      Serial.println("\nWi‑Fi 超时，重启重试");
      ESP.restart();
    }
  }
  Serial.println();
  Serial.print("Wi‑Fi 已连接，本机 IP: ");
  Serial.println(WiFi.localIP());
}

bool connectMqtt() {
  if (mqtt.connected()) {
    return true;
  }

  Serial.printf("连接 MQTT %s:%u ...\n", MQTT_BROKER, MQTT_PORT);
  String clientId = String("esp32-") + String((uint32_t)ESP.getEfuseMac(), HEX);
  if (mqtt.connect(clientId.c_str())) {
    Serial.println("MQTT 已连接");
    return true;
  }

  Serial.printf("MQTT 失败，state=%d\n", mqtt.state());
  return false;
}

void publishReading(float temperature, float humidity) {
  // 后端订阅同主题，JSON 字段名需一致
  char payload[160];
  snprintf(
      payload,
      sizeof(payload),
      "{\"device_id\":\"%s\",\"temperature\":%.2f,\"humidity\":%.2f}",
      DEVICE_ID,
      temperature,
      humidity);

  bool ok = mqtt.publish(MQTT_TOPIC, payload);
  Serial.print(ok ? "已上报: " : "上报失败: ");
  Serial.println(payload);
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  dht.begin();

  mqtt.setServer(MQTT_BROKER, MQTT_PORT);
  mqtt.setKeepAlive(30);

  Serial.println();
  Serial.println("ESP32-S3 + DHT11 MQTT 上报");
  connectWifi();
}

void loop() {
  connectWifi();

  if (!connectMqtt()) {
    delay(3000);
    return;
  }
  mqtt.loop();

  unsigned long now = millis();
  if (now - lastReportAt < REPORT_INTERVAL_MS) {
    return;
  }
  lastReportAt = now;

  float humidity = dht.readHumidity();
  float temperature = dht.readTemperature();
  if (isnan(humidity) || isnan(temperature)) {
    Serial.println("读取失败：检查接线 / 供电 / DAT 是否接在 GPIO4");
    return;
  }

  Serial.printf("温度: %.2f °C  |  湿度: %.2f %%\n", temperature, humidity);
  publishReading(temperature, humidity);
}
