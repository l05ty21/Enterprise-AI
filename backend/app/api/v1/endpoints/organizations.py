from __future__ import annotations

from fastapi import APIRouter, status

from app.api.deps import DBDep, SuperuserDep
from app.schemas.organization import (
    OrganizationCreate,
    OrganizationProvisionResult,
    OrganizationRead,
)
from app.services.organization import OrganizationService

router = APIRouter(prefix="/organizations", tags=["企业管理"])


@router.get(
    "",
    response_model=list[OrganizationRead],
    summary="企业列表（平台超管）",
)
async def list_organizations(
    _current: SuperuserDep, db: DBDep
) -> list[OrganizationRead]:
    return await OrganizationService(db).list_organizations()


@router.post(
    "",
    response_model=OrganizationProvisionResult,
    status_code=status.HTTP_201_CREATED,
    summary="开通企业（平台超管）",
)
async def provision_organization(
    payload: OrganizationCreate, _current: SuperuserDep, db: DBDep
) -> OrganizationProvisionResult:
    """创建租户 + 内置角色权限 + 总公司部门 + 企业管理员账号。"""
    return await OrganizationService(db).provision(payload)
