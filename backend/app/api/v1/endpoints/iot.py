from __future__ import annotations

from fastapi import APIRouter, Header, status

from app.api.deps import CurrentUserDep, DBDep
from app.core.config import settings
from app.core.exceptions import AuthError, NotFoundError
from app.schemas.iot import SensorReadingIngest, SensorReadingRead
from app.services.iot import IoTService

router = APIRouter(prefix="/iot", tags=["物联网"])


@router.get(
    "/readings/latest",
    response_model=SensorReadingRead | None,
    summary="最新温湿度",
)
async def latest_reading(
    current: CurrentUserDep, db: DBDep
) -> SensorReadingRead | None:
    # 尚无上报时返回 null，避免工作台轮询时刷 404 提示
    return await IoTService(db).get_latest(current.organization_id)


@router.post(
    "/readings",
    response_model=SensorReadingRead,
    status_code=status.HTTP_201_CREATED,
    summary="手动上报温湿度（调试用）",
)
async def ingest_reading(
    payload: SensorReadingIngest,
    db: DBDep,
    x_iot_token: str | None = Header(default=None, alias="X-IoT-Token"),
) -> SensorReadingRead:
    """不经过 MQTT 时可用 curl/Postman 模拟板子上报。"""
    expected = settings.IOT_DEVICE_TOKEN
    if not expected or x_iot_token != expected:
        raise AuthError("无效的设备令牌")
    reading = await IoTService(db).ingest(payload, source="http")
    if reading is None:
        raise NotFoundError("企业或管理员未初始化，无法入库")
    return reading
