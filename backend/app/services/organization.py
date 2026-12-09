"""平台级企业（租户）开通与列表。"""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.constants import SUPER_ADMIN_ROLE_CODE
from app.core.exceptions import BadRequestError, ConflictError
from app.core.security import hash_password
from app.db.seed import seed_billing_plans, seed_permissions, seed_roles
from app.models.organization import Department, Organization
from app.models.rbac import Role, UserRole
from app.models.user import User
from app.repositories.organization import OrganizationRepository
from app.schemas.organization import (
    OrganizationCreate,
    OrganizationProvisionResult,
    OrganizationRead,
)
from app.utils.datetime import now_naive


class OrganizationService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.orgs = OrganizationRepository(session)

    async def list_organizations(self) -> list[OrganizationRead]:
        rows = await self.orgs.list_all()
        if not rows:
            return []

        counts = dict(
            (
                await self.session.execute(
                    select(User.organization_id, func.count(User.id)).group_by(
                        User.organization_id
                    )
                )
            ).all()
        )

        # 取各企业 org_admin / super_admin 的一个代表账号，方便开通后对照
        admin_rows = (
            await self.session.execute(
                select(User.organization_id, User.username, Role.code)
                .join(UserRole, UserRole.user_id == User.id)
                .join(Role, Role.id == UserRole.role_id)
                .where(Role.code.in_([SUPER_ADMIN_ROLE_CODE, "org_admin"]))
                .order_by(User.id.asc())
            )
        ).all()
        admin_map: dict[int, str] = {}
        for organization_id, username, role_code in admin_rows:
            # 优先展示超管；否则保留最先遇到的企业管理员
            if organization_id not in admin_map or role_code == SUPER_ADMIN_ROLE_CODE:
                admin_map[organization_id] = username

        return [
            OrganizationRead(
                id=org.id,
                name=org.name,
                code=org.code,
                status=org.status,
                created_at=org.created_at,
                user_count=int(counts.get(org.id, 0)),
                admin_username=admin_map.get(org.id),
            )
            for org in rows
        ]

    async def provision(self, payload: OrganizationCreate) -> OrganizationProvisionResult:
        code = payload.code
        if await self.orgs.get_by_code(code) is not None:
            raise ConflictError(f"企业编码「{code}」已存在")

        trial_days = max(1, settings.BILLING_TRIAL_DAYS)
        organization = Organization(
            name=payload.name.strip(),
            code=code,
            status=1,
            plan_code=None,
            seat_limit=settings.BILLING_TRIAL_SEAT_LIMIT,
            expires_at=now_naive() + timedelta(days=trial_days),
            billing_status="trial",
        )
        self.session.add(organization)
        await self.session.flush()

        permission_ids = await seed_permissions(self.session)
        await seed_billing_plans(self.session)
        roles = await seed_roles(self.session, organization.id, permission_ids)

        root = Department(
            organization_id=organization.id, name="总公司", parent_id=None
        )
        self.session.add(root)
        await self.session.flush()

        if payload.with_sample_departments:
            self.session.add_all(
                [
                    Department(
                        organization_id=organization.id,
                        name=name,
                        parent_id=root.id,
                    )
                    for name in ("技术部", "产品部", "市场部")
                ]
            )
            await self.session.flush()

        org_admin = roles.get("org_admin")
        if org_admin is None:
            raise BadRequestError("内置角色 org_admin 缺失，无法开通企业")

        exists = await self.session.scalar(
            select(User.id).where(
                User.organization_id == organization.id,
                User.username == payload.admin_username,
            )
        )
        if exists is not None:
            raise ConflictError("该企业下管理员用户名已存在")

        admin = User(
            organization_id=organization.id,
            department_id=root.id,
            username=payload.admin_username,
            password_hash=hash_password(payload.admin_password),
            real_name=payload.admin_real_name or "企业管理员",
            email=payload.admin_email,
            status=1,
            must_change_password=1,
        )
        self.session.add(admin)
        await self.session.flush()
        self.session.add(UserRole(user_id=admin.id, role_id=org_admin.id))
        await self.session.commit()
        await self.session.refresh(organization)

        return OrganizationProvisionResult(
            organization=OrganizationRead(
                id=organization.id,
                name=organization.name,
                code=organization.code,
                status=organization.status,
                created_at=organization.created_at,
                user_count=1,
                admin_username=admin.username,
            ),
            admin_username=admin.username,
            message=(
                f"企业已开通。登录时企业编码填「{organization.code}」，"
                f"账号「{admin.username}」。默认试用 {trial_days} 天，"
                f"到期后请在「订阅计费」购买月/年套餐续费。"
            ),
        )
