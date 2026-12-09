from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.attendance import AttendanceRecord, UserFaceProfile
from app.models.user import User


class AttendanceRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_face(self, user_id: int) -> UserFaceProfile | None:
        return await self.session.scalar(
            select(UserFaceProfile).where(UserFaceProfile.user_id == user_id)
        )

    async def upsert_face(self, profile: UserFaceProfile) -> UserFaceProfile:
        self.session.add(profile)
        await self.session.flush()
        return profile

    async def add_record(self, row: AttendanceRecord) -> AttendanceRecord:
        self.session.add(row)
        await self.session.flush()
        return row

    async def list_records(
        self,
        *,
        organization_id: int,
        user_id: int | None,
        offset: int,
        limit: int,
    ) -> tuple[list[tuple[AttendanceRecord, User]], int]:
        stmt = (
            select(AttendanceRecord, User)
            .join(User, User.id == AttendanceRecord.user_id)
            .where(AttendanceRecord.organization_id == organization_id)
        )
        count_stmt = (
            select(func.count())
            .select_from(AttendanceRecord)
            .where(AttendanceRecord.organization_id == organization_id)
        )
        if user_id is not None:
            stmt = stmt.where(AttendanceRecord.user_id == user_id)
            count_stmt = count_stmt.where(AttendanceRecord.user_id == user_id)

        total = int(await self.session.scalar(count_stmt) or 0)
        rows = list(
            await self.session.execute(
                stmt.order_by(AttendanceRecord.checked_at.desc())
                .offset(offset)
                .limit(limit)
            )
        )
        return [(rec, user) for rec, user in rows], total
