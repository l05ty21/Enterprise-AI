"""后台 MQTT 订阅：收到 DHT11 上报后入库，超温自动建工单。"""

from __future__ import annotations

import asyncio
import json
import logging

from app.core.config import settings
from app.db.session import get_session_factory
from app.schemas.iot import SensorReadingIngest
from app.services.iot import IoTService

logger = logging.getLogger("app.iot.mqtt")


async def _handle_payload(raw: bytes | bytearray) -> None:
    try:
        data = json.loads(raw.decode("utf-8"))
        payload = SensorReadingIngest.model_validate(data)
    except Exception:
        logger.exception("MQTT 报文解析失败: %r", raw[:200])
        return

    factory = get_session_factory()
    async with factory() as session:
        try:
            await IoTService(session).ingest(payload, source="mqtt")
        except Exception:
            await session.rollback()
            logger.exception("MQTT 入库失败 device=%s", payload.device_id)


async def run_mqtt_listener(stop_event: asyncio.Event) -> None:
    """持续连接 EMQX；断线后自动重试。"""
    try:
        import aiomqtt
    except ImportError:
        logger.error("未安装 aiomqtt，无法启动 MQTT 订阅（pip install aiomqtt）")
        return

    host = settings.MQTT_HOST
    port = settings.MQTT_PORT
    topic = settings.MQTT_TOPIC
    logger.info("MQTT 订阅启动 host=%s:%s topic=%s", host, port, topic)

    while not stop_event.is_set():
        try:
            async with aiomqtt.Client(
                hostname=host,
                port=port,
                username=settings.MQTT_USERNAME or None,
                password=settings.MQTT_PASSWORD or None,
            ) as client:
                await client.subscribe(topic)
                logger.info("已订阅 %s", topic)
                async for message in client.messages:
                    if stop_event.is_set():
                        break
                    await _handle_payload(message.payload)
        except asyncio.CancelledError:
            raise
        except Exception:
            if stop_event.is_set():
                break
            logger.exception("MQTT 连接异常，%ss 后重试", settings.MQTT_RECONNECT_SECONDS)
            try:
                await asyncio.wait_for(
                    stop_event.wait(), timeout=settings.MQTT_RECONNECT_SECONDS
                )
            except asyncio.TimeoutError:
                pass

    logger.info("MQTT 订阅已停止")
