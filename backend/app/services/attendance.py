from __future__ import annotations

from app.core.exceptions import BadRequestError, NotFoundError
from app.models.attendance import AttendanceRecord, UserFaceProfile
from app.repositories.attendance import AttendanceRepository
from app.schemas.attendance import (
    AttendanceCheckRequest,
    AttendanceRecordRead,
    FaceRegisterRequest,
    FaceStatusRead,
)
from app.schemas.common import Page, PageParams
from app.utils.datetime import now_naive
from sqlalchemy.ext.asyncio import AsyncSession


class AttendanceService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = AttendanceRepository(session)

    async def face_status(self, user_id: int) -> FaceStatusRead:
        profile = await self.repo.get_face(user_id)
        if profile is None:
            return FaceStatusRead(registered=False, registered_at=None)
        return FaceStatusRead(registered=True, registered_at=profile.updated_at or profile.created_at)

    async def is_face_registered(self, user_id: int) -> bool:
        return await self.repo.get_face(user_id) is not None

    async def register_face(
        self,
        *,
        organization_id: int,
        user_id: int,
        payload: FaceRegisterRequest,
    ) -> FaceStatusRead:
        if not payload.liveness_passed:
            raise BadRequestError("活体检测未通过")
        existing = await self.repo.get_face(user_id)
        actions = ",".join(payload.liveness_actions)
        if existing is None:
            existing = UserFaceProfile(
                organization_id=organization_id,
                user_id=user_id,
                face_image_base64=payload.face_image_base64,
                liveness_passed=1,
                liveness_actions=actions,
            )
            await self.repo.upsert_face(existing)
        else:
            existing.face_image_base64 = payload.face_image_base64
            existing.liveness_passed = 1
            existing.liveness_actions = actions
        await self.session.commit()
        await self.session.refresh(existing)
        return FaceStatusRead(
            registered=True,
            registered_at=existing.updated_at or existing.created_at,
        )

    async def check(
        self,
        *,
        organization_id: int,
        user_id: int,
        payload: AttendanceCheckRequest,
    ) -> AttendanceRecordRead:
        if not payload.liveness_passed:
            raise BadRequestError("活体检测未通过，无法打卡")
        profile = await self.repo.get_face(user_id)
        if profile is None:
            raise BadRequestError("尚未注册人脸，请先完成人脸注册")

        row = AttendanceRecord(
            organization_id=organization_id,
            user_id=user_id,
            check_type=payload.check_type,
            checked_at=now_naive(),
            face_image_base64=payload.face_image_base64,
            liveness_passed=1,
            liveness_actions=",".join(payload.liveness_actions),
            status="ok",
            remark=payload.remark,
        )
        await self.repo.add_record(row)
        await self.session.commit()
        await self.session.refresh(row)
        return AttendanceRecordRead(
            id=row.id,
            organization_id=row.organization_id,
            user_id=row.user_id,
            check_type=row.check_type,
            checked_at=row.checked_at,
            liveness_passed=row.liveness_passed,
            liveness_actions=row.liveness_actions,
            status=row.status,
            remark=row.remark,
            has_face_image=True,
        )

    async def list_records(
        self,
        *,
        organization_id: int,
        user_id: int,
        page: PageParams,
        mine_only: bool = True,
    ) -> Page[AttendanceRecordRead]:
        rows, total = await self.repo.list_records(
            organization_id=organization_id,
            user_id=user_id if mine_only else None,
            offset=page.offset,
            limit=page.limit,
        )
        items = [
            AttendanceRecordRead(
                id=rec.id,
                organization_id=rec.organization_id,
                user_id=rec.user_id,
                username=user.username,
                real_name=user.real_name,
                check_type=rec.check_type,
                checked_at=rec.checked_at,
                liveness_passed=rec.liveness_passed,
                liveness_actions=rec.liveness_actions,
                status=rec.status,
                remark=rec.remark,
                has_face_image=bool(rec.face_image_base64),
            )
            for rec, user in rows
        ]
        return Page[AttendanceRecordRead](
            items=items, total=total, page=page.page, page_size=page.page_size
        )

    async def get_record_image(
        self, *, organization_id: int, user_id: int, record_id: int, is_superuser: bool
    ) -> str:
        row = await self.session.get(AttendanceRecord, record_id)
        if row is None or row.organization_id != organization_id:
            raise NotFoundError("打卡记录不存在")
        if not is_superuser and row.user_id != user_id:
            raise BadRequestError("无权查看该打卡照片")
        return row.face_image_base64
