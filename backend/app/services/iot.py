"""IoT 温湿度入库与超温自动建工单。"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.iot import SensorReading
from app.models.organization import Organization
from app.models.ticket import Ticket, TicketHistory
from app.models.user import User
from app.repositories.iot import SensorReadingRepository
from app.repositories.ticket import TicketRepository
from app.schemas.iot import SensorHistoryPoint, SensorReadingIngest, SensorReadingRead
from app.utils.datetime import now_naive

logger = logging.getLogger("app.iot")

OVERTEMP_TITLE_PREFIX = "[超温告警]"


class IoTService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.readings = SensorReadingRepository(session)
        self.tickets = TicketRepository(session)

    def _is_online(self, reading: SensorReading) -> bool:
        stale_after = max(1, settings.IOT_READING_STALE_SECONDS)
        return reading.created_at >= now_naive() - timedelta(seconds=stale_after)

    def _to_read(self, reading: SensorReading) -> SensorReadingRead:
        threshold = settings.IOT_TEMP_THRESHOLD_CELSIUS
        online = self._is_online(reading)
        return SensorReadingRead(
            id=reading.id,
            device_id=reading.device_id,
            temperature=reading.temperature,
            humidity=reading.humidity,
            source=reading.source,
            created_at=reading.created_at,
            over_threshold=reading.temperature >= threshold,
            threshold_celsius=threshold,
            online=online,
        )

    async def get_latest(self, organization_id: int) -> SensorReadingRead | None:
        reading = await self.readings.latest_for_org(organization_id)
        if reading is None:
            return None
        result = self._to_read(reading)
        # 工作台：离线时不展示陈旧读数；监测页可再拉 history
        if not result.online:
            return None
        return result

    async def get_status(self, organization_id: int) -> SensorReadingRead | None:
        """监测页用：即使离线也返回最近一次读数，并带 online 标记。"""
        reading = await self.readings.latest_for_org(organization_id)
        if reading is None:
            return None
        return self._to_read(reading)

    async def get_history(
        self,
        organization_id: int,
        *,
        hours: int = 6,
        limit: int = 500,
        device_id: str | None = None,
    ) -> list[SensorHistoryPoint]:
        hours = max(1, min(hours, 168))
        limit = max(10, min(limit, 2000))
        since = now_naive() - timedelta(hours=hours)
        rows = await self.readings.history_for_org(
            organization_id,
            since=since,
            limit=limit,
            device_id=device_id,
        )
        threshold = settings.IOT_TEMP_THRESHOLD_CELSIUS
        return [
            SensorHistoryPoint(
                temperature=row.temperature,
                humidity=row.humidity,
                created_at=row.created_at,
                over_threshold=row.temperature >= threshold,
            )
            for row in rows
        ]

    async def _resolve_org_and_admin(self) -> tuple[Organization, User] | None:
        org = await self.session.scalar(
            select(Organization)
            .where(Organization.code == settings.FIRST_ORG_CODE)
            .limit(1)
        )
        if org is None:
            org = await self.session.scalar(select(Organization).order_by(Organization.id).limit(1))
        if org is None:
            logger.warning("无企业数据，跳过 IoT 入库")
            return None

        admin = await self.session.scalar(
            select(User)
            .where(
                User.organization_id == org.id,
                User.username == settings.FIRST_SUPERUSER_USERNAME,
            )
            .limit(1)
        )
        if admin is None:
            admin = await self.session.scalar(
                select(User)
                .where(User.organization_id == org.id, User.status == 1)
                .order_by(User.id.asc())
                .limit(1)
            )
        if admin is None:
            logger.warning("企业 %s 无可用用户，跳过 IoT 入库", org.id)
            return None
        return org, admin

    async def _has_open_overtemp(self, organization_id: int, device_id: str) -> bool:
        marker = f"device_id={device_id}"
        stmt = (
            select(Ticket.id)
            .where(
                Ticket.organization_id == organization_id,
                Ticket.status.in_(("pending", "processing")),
                Ticket.title.like(f"{OVERTEMP_TITLE_PREFIX}%"),
                Ticket.description.like(f"%{marker}%"),
            )
            .limit(1)
        )
        return await self.session.scalar(stmt) is not None

    async def _create_overtemp_ticket(
        self,
        *,
        organization_id: int,
        creator_id: int,
        device_id: str,
        temperature: float,
        humidity: float,
    ) -> Ticket | None:
        if await self._has_open_overtemp(organization_id, device_id):
            logger.info("设备 %s 已有未关闭超温工单，跳过创建", device_id)
            return None

        threshold = settings.IOT_TEMP_THRESHOLD_CELSIUS
        ticket = Ticket(
            organization_id=organization_id,
            ticket_no=f"T{datetime.now():%Y%m%d}-{uuid4().hex[:5].upper()}",
            title=f"{OVERTEMP_TITLE_PREFIX} {device_id} 当前 {temperature:.1f}°C",
            description=(
                f"设备自动告警\n"
                f"device_id={device_id}\n"
                f"温度={temperature:.2f}°C（阈值 {threshold:.1f}°C）\n"
                f"湿度={humidity:.2f}%\n"
                f"时间={datetime.now():%Y-%m-%d %H:%M:%S}"
            ),
            creator_id=creator_id,
            assignee_id=creator_id,
            priority="high",
            status="pending",
        )
        await self.tickets.add(ticket)
        await self.session.flush()
        self.session.add(
            TicketHistory(
                ticket_id=ticket.id,
                operator_id=creator_id,
                old_status=None,
                new_status="pending",
                remark="IoT 超温自动建单",
            )
        )
        logger.warning(
            "超温建单: device=%s temp=%.2f ticket_no=%s",
            device_id,
            temperature,
            ticket.ticket_no,
        )
        return ticket

    async def ingest(
        self, payload: SensorReadingIngest, *, source: str = "mqtt"
    ) -> SensorReadingRead | None:
        resolved = await self._resolve_org_and_admin()
        if resolved is None:
            return None
        org, admin = resolved

        reading = SensorReading(
            organization_id=org.id,
            device_id=payload.device_id.strip(),
            temperature=payload.temperature,
            humidity=payload.humidity,
            source=source,
        )
        await self.readings.add(reading)

        if payload.temperature >= settings.IOT_TEMP_THRESHOLD_CELSIUS:
            await self._create_overtemp_ticket(
                organization_id=org.id,
                creator_id=admin.id,
                device_id=reading.device_id,
                temperature=payload.temperature,
                humidity=payload.humidity,
            )

        await self.session.commit()
        await self.session.refresh(reading)
        return self._to_read(reading)
