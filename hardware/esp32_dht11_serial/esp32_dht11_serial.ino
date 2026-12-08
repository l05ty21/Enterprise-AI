/**
 * 第一步：串口读 DHT11 温湿度（先不连 Wi‑Fi / MQTT）
 *
 * 接线：
 *   DHT11 VCC -> ESP32 3V3
 *   DHT11 DAT -> ESP32 GPIO4
 *   DHT11 GND -> ESP32 GND
 *
 * 库：在 Arduino IDE「库管理器」搜索安装
 *   - DHT sensor library（Adafruit）
 *   - Adafruit Unified Sensor（上一个库的依赖，一般会提示一起装）
 */

#include <DHT.h>

#define DHTPIN 4
#define DHTTYPE DHT11

DHT dht(DHTPIN, DHTTYPE);

void setup() {
  Serial.begin(115200);
  delay(1500);
  dht.begin();
  Serial.println();
  Serial.println("ESP32-S3 + DHT11 串口测试");
  Serial.println("每 2 秒读取一次温湿度...");
}

void loop() {
  float humidity = dht.readHumidity();
  float temperature = dht.readTemperature();  // 摄氏度

  if (isnan(humidity) || isnan(temperature)) {
    Serial.println("读取失败：检查接线 / 供电 / DAT 是否接在 GPIO4");
  } else {
    Serial.print("温度: ");
    Serial.print(temperature);
    Serial.print(" °C  |  湿度: ");
    Serial.print(humidity);
    Serial.println(" %");
  }

  delay(2000);
}
