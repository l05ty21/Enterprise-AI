from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import CurrentUser, CurrentUserDep, DBDep
from app.core.exceptions import PermissionDenied
from app.schemas.attendance import (
    AttendanceCheckRequest,
    AttendanceFaceImageRead,
    AttendanceRecordRead,
    FaceRegisterRequest,
    FaceStatusRead,
)
from app.schemas.common import Page, PageParams, page_params
from app.services.attendance import AttendanceService

router = APIRouter(prefix="/attendance", tags=["人脸打卡"])


def _require_enterprise_user(current: CurrentUser) -> None:
    """人脸录入/打卡面向企业账号；平台超管免检。"""
    if current.is_superuser:
        raise PermissionDenied("平台超级管理员无需人脸识别打卡")


@router.get("/face/status", response_model=FaceStatusRead, summary="是否已注册人脸")
async def face_status(current: CurrentUserDep, db: DBDep) -> FaceStatusRead:
    _require_enterprise_user(current)
    return await AttendanceService(db).face_status(current.id)


@router.post("/face/register", response_model=FaceStatusRead, summary="注册/更新人脸")
async def register_face(
    payload: FaceRegisterRequest, current: CurrentUserDep, db: DBDep
) -> FaceStatusRead:
    _require_enterprise_user(current)
    return await AttendanceService(db).register_face(
        organization_id=current.organization_id,
        user_id=current.id,
        payload=payload,
    )


@router.post("/checkin", response_model=AttendanceRecordRead, summary="人脸打卡")
async def checkin(
    payload: AttendanceCheckRequest, current: CurrentUserDep, db: DBDep
) -> AttendanceRecordRead:
    _require_enterprise_user(current)
    return await AttendanceService(db).check(
        organization_id=current.organization_id,
        user_id=current.id,
        payload=payload,
    )


@router.get(
    "/records",
    response_model=Page[AttendanceRecordRead],
    summary="我的打卡记录",
)
async def list_my_records(
    current: CurrentUserDep,
    db: DBDep,
    page: Annotated[PageParams, Depends(page_params)],
) -> Page[AttendanceRecordRead]:
    _require_enterprise_user(current)
    return await AttendanceService(db).list_records(
        organization_id=current.organization_id,
        user_id=current.id,
        page=page,
        mine_only=True,
    )


@router.get(
    "/records/{record_id}/face",
    response_model=AttendanceFaceImageRead,
    summary="查看打卡人脸图（base64）",
)
async def record_face(
    record_id: int, current: CurrentUserDep, db: DBDep
) -> AttendanceFaceImageRead:
    _require_enterprise_user(current)
    image = await AttendanceService(db).get_record_image(
        organization_id=current.organization_id,
        user_id=current.id,
        record_id=record_id,
        is_superuser=current.is_superuser,
    )
    return AttendanceFaceImageRead(face_image_base64=image)
