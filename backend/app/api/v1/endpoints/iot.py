from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, status

from app.api.deps import CurrentUser, DBDep, require_permissions
from app.core.config import settings
from app.core.exceptions import AuthError, NotFoundError
from app.schemas.iot import SensorHistoryPoint, SensorReadingIngest, SensorReadingRead
from app.services.iot import IoTService

router = APIRouter(prefix="/iot", tags=["物联网"])

ReadIoT = Annotated[CurrentUser, Depends(require_permissions("iot:read"))]


@router.get(
    "/readings/latest",
    response_model=SensorReadingRead | None,
    summary="最新温湿度（在线才返回）",
)
async def latest_reading(current: ReadIoT, db: DBDep) -> SensorReadingRead | None:
    # 尚无上报时返回 null，避免工作台轮询时刷 404 提示
    return await IoTService(db).get_latest(current.organization_id)


@router.get(
    "/readings/status",
    response_model=SensorReadingRead | None,
    summary="设备状态（离线仍返回最近读数）",
)
async def reading_status(current: ReadIoT, db: DBDep) -> SensorReadingRead | None:
    return await IoTService(db).get_status(current.organization_id)


@router.get(
    "/readings/history",
    response_model=list[SensorHistoryPoint],
    summary="温湿度历史（图表）",
)
async def reading_history(
    current: ReadIoT,
    db: DBDep,
    hours: int = Query(default=6, ge=1, le=168),
    limit: int = Query(default=500, ge=10, le=2000),
    device_id: str | None = Query(default=None, max_length=64),
) -> list[SensorHistoryPoint]:
    return await IoTService(db).get_history(
        current.organization_id,
        hours=hours,
        limit=limit,
        device_id=device_id,
    )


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
