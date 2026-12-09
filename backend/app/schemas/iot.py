from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class SensorReadingIngest(BaseModel):
    device_id: str = Field(min_length=1, max_length=64)
    temperature: float = Field(ge=-40, le=125)
    humidity: float = Field(ge=0, le=100)


class SensorReadingRead(BaseModel):
    id: int
    device_id: str
    temperature: float
    humidity: float
    source: str
    created_at: datetime
    over_threshold: bool = False
    threshold_celsius: float
    online: bool = True

    model_config = {"from_attributes": True}


class SensorHistoryPoint(BaseModel):
    temperature: float
    humidity: float
    created_at: datetime
    over_threshold: bool = False
