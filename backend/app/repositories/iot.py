from __future__ import annotations

from sqlalchemy import select

from app.models.iot import SensorReading
from app.repositories.base import BaseRepository


class SensorReadingRepository(BaseRepository[SensorReading]):
    model = SensorReading

    async def latest_for_org(self, organization_id: int) -> SensorReading | None:
        stmt = (
            select(SensorReading)
            .where(SensorReading.organization_id == organization_id)
            .order_by(SensorReading.id.desc())
            .limit(1)
        )
        return await self.session.scalar(stmt)

    async def latest_for_device(
        self, organization_id: int, device_id: str
    ) -> SensorReading | None:
        stmt = (
            select(SensorReading)
            .where(
                SensorReading.organization_id == organization_id,
                SensorReading.device_id == device_id,
            )
            .order_by(SensorReading.id.desc())
            .limit(1)
        )
        return await self.session.scalar(stmt)
