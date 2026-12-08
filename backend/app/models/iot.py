from __future__ import annotations

from sqlalchemy import Float, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin
from app.db.types import bigint_unsigned


class SensorReading(Base, CreatedAtMixin):
    """IoT 温湿度上报记录。"""

    __tablename__ = "sensor_readings"

    id: Mapped[int] = mapped_column(bigint_unsigned(), primary_key=True, autoincrement=True)
    organization_id: Mapped[int] = mapped_column(
        bigint_unsigned(), ForeignKey("organizations.id"), nullable=False
    )
    device_id: Mapped[str] = mapped_column(String(64), nullable=False)
    temperature: Mapped[float] = mapped_column(Float, nullable=False)
    humidity: Mapped[float] = mapped_column(Float, nullable=False)
    source: Mapped[str] = mapped_column(String(32), nullable=False, server_default="mqtt")

    __table_args__ = (
        Index("idx_sensor_device_created", "organization_id", "device_id", "created_at"),
        Index("idx_sensor_created", "organization_id", "created_at"),
    )
