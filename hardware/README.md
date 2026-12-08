# ESP32-S3 + DHT11 上手步骤

硬件已接线后，按顺序做：**串口读数 → Wi‑Fi/MQTT 上报 → 工作台展示**。

## 0. 接线再确认

| DHT11 | ESP32-S3 |
| --- | --- |
| VCC | 3V3 |
| DAT | 标了数字 `4` 的脚（GPIO4） |
| GND | GND |

插上 Type-C：**优先插标了 COM / UART 的口**（你板子双 Type-C 时，另一个 USB 口有时只做原生 USB）。

---

## 1. 安装 Arduino IDE

1. 打开 https://www.arduino.cc/en/software 下载 **Arduino IDE 2.x**（Windows）
2. 安装并打开

---

## 2. 添加 ESP32 开发板支持

1. 菜单 **文件 → 首选项**
2. 「附加开发板管理器网址」填入（一行即可）：

```text
https://espressif.github.io/arduino-esp32/package_esp32_index.json
```

3. **工具 → 开发板 → 开发板管理器**，搜索 `esp32`，安装 **esp32 by Espressif Systems**（装最新稳定版）

---

## 3. 选对板子和端口

菜单 **工具** 里建议这样选：

| 项 | 建议 |
| --- | --- |
| 开发板 | **ESP32S3 Dev Module** |
| USB CDC On Boot | **Enabled**（串口没输出时再改试 Disabled） |
| Upload Speed | 921600（失败可改 115200） |
| Port | 设备管理器里新出现的 `COMx`（插上板子才有） |

Windows 若找不到端口：装 CH340 / CP210x 驱动（看板子上 USB 转串口芯片型号）。

---

## 4. 安装传感器库

1. **项目 → 加载库 → 管理库**
2. 搜索并安装：
   - `DHT sensor library`（作者 Adafruit）
   - 若提示依赖，一并安装 `Adafruit Unified Sensor`
   - 做 MQTT 上报时再装 `PubSubClient`（Nick O'Leary）

---

## 5. 第一步：串口读温湿度

1. **文件 → 打开**：

```text
hardware/esp32_dht11_serial/esp32_dht11_serial.ino
```

2. 点 **✓ 验证**，再点 **→ 上传**
3. **工具 → 串口监视器**，波特率 **115200**，应看到：

```text
温度: 25.00 °C  |  湿度: 48.00 %
```

---

## 6. 第二步：MQTT 上报到项目

串口稳定后，用 MQTT 把数据送进后端，工作台才会显示。

### 6.1 电脑也连同一个热点

本项目示例热点：`Mate 50 Pro`。

- 手机开热点，**电脑用 Wi‑Fi 连上同一热点**
- ESP32 也会连这个热点
- 三者在同一局域网，板子才能访问电脑上的 EMQX

### 6.2 启动 EMQX

在项目 `deploy` 目录：

```bash
docker compose -f docker-compose.infra.yml up -d emqx
```

- MQTT 端口：`1883`
- 控制台：http://127.0.0.1:18083 （默认账号密码多为 `admin` / `public`）

### 6.3 填固件配置

1. 复制：

```text
hardware/esp32_dht11_mqtt/secrets.h.example
→ hardware/esp32_dht11_mqtt/secrets.h
```

2. 改 `MQTT_BROKER`：填**电脑连上热点后的 IPv4**（不要用 `127.0.0.1`）

Windows：`Win+R` → `cmd` → `ipconfig`，看「无线局域网适配器 WLAN」的 **IPv4 地址**，例如 `192.168.43.12`。

Wi‑Fi 名/密码已按你的热点写在 example 里；若热点改名，同步改 `secrets.h`。

### 6.4 烧录 MQTT 固件

打开并上传：

```text
hardware/esp32_dht11_mqtt/esp32_dht11_mqtt.ino
```

串口应出现 `Wi‑Fi 已连接`、`MQTT 已连接`、`已上报: {...}`。

上报主题：`enterprise/sensors/dht11`  
报文示例：

```json
{"device_id":"esp32-s3-01","temperature":25.50,"humidity":48.00}
```

### 6.5 后端与库表

```bash
cd backend
pip install -r requirements.txt
alembic upgrade head
```

`.env` 可参考 `.env.example`，关键项：

| 配置 | 含义 | 当前默认 |
| --- | --- | --- |
| `MQTT_ENABLED` | 是否订阅 MQTT | `true` |
| `MQTT_HOST` | EMQX 地址（后端本机） | `127.0.0.1` |
| `MQTT_TOPIC` | 订阅主题 | `enterprise/sensors/dht11` |
| `IOT_TEMP_THRESHOLD_CELSIUS` | 超温阈值 | `33` |
| `IOT_DEVICE_TOKEN` | HTTP 调试上报令牌 | `iot-dev-token` |

启动后端后，登录前端 **工作台**，左上角「现场温度」每 5 秒刷新。  
温度 ≥ 33°C 时自动建高优先级工单（标题以 `[超温告警]` 开头）；同设备未关闭告警不会重复建单。

### 6.6 没有板子时先测接口

```bash
curl -X POST http://127.0.0.1:8000/api/v1/iot/readings ^
  -H "Content-Type: application/json" ^
  -H "X-IoT-Token: iot-dev-token" ^
  -d "{\"device_id\":\"demo\",\"temperature\":34.2,\"humidity\":55}"
```

然后刷新工作台，应看到温度与超温标签；工单列表会出现告警单。

---

## 7. 常见问题

| 现象 | 排查 |
| --- | --- |
| 串口一直「读取失败」 | 接线、供电、DAT 是否真在 GPIO4 |
| Wi‑Fi 连不上 | 是否 2.4GHz；热点名/密码是否与 `secrets.h` 一致 |
| MQTT 失败 | 电脑是否也连同一热点；`MQTT_BROKER` 是否为电脑局域网 IP；EMQX 是否已起 |
| 工作台一直「等待上报」 | 后端是否开着且 `MQTT_ENABLED=true`；主题是否一致；库表是否 `alembic upgrade head` |

---

## 8. 数据流

```text
DHT11 → ESP32 → Wi‑Fi → EMQX(MQTT) → FastAPI 订阅入库 → 工作台展示
                              └─ 温度≥33°C → 自动创建工单
```
