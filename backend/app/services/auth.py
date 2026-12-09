# 【登录权限 · 认证业务】
# login：企业编码定租户 → 企业内查用户 → Argon2 验密 → 记日志 → 签发双令牌

from __future__ import annotations  # 延迟解析类型注解

from jwt import PyJWTError  # refresh/logout 解码失败时捕获
from sqlalchemy.ext.asyncio import AsyncSession  # 异步会话，由路由注入

from app.core.config import settings  # 读 access 过期秒数等
from app.core.constants import ALL_PERMISSION_CODES, SUPER_ADMIN_ROLE_CODE  # 全权限、超管码
from app.core.exceptions import AuthError, BadRequestError  # 401 / 400 业务异常
from app.core.security import (  # 密码与 JWT 工具
    TokenPayload,  # 解码后的令牌结构
    create_access_token,  # 签 access
    create_refresh_token,  # 签 refresh
    decode_token,  # 解 JWT
    hash_password,  # 明文→哈希
    verify_password,  # 验密
)
from app.core.token_store import get_token_store  # 吊销名单
from app.models.organization import Organization  # 企业模型
from app.models.rbac import Role  # 角色模型
from app.models.system import LoginLog  # 登录日志表
from app.models.user import User  # 用户模型
from app.repositories.department import DepartmentRepository  # 查部门名
from app.repositories.organization import OrganizationRepository  # 查企业
from app.repositories.user import UserRepository  # 查用户/角色/权限
from app.schemas.auth import (  # 出入参 schema
    CurrentUserOut,
    ForgotPasswordResetRequest,
    ForgotPasswordSendRequest,
    ForgotPasswordSendResponse,
    LoginRequest,
    PasswordChangeRequest,
    ProfileUpdateRequest,
    RoleBrief,
    TokenResponse,
)
from app.utils.datetime import now_naive  # 本地朴素时间（写 last_login_at）


class AuthService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session  # 保存会话，供 commit/flush
        self.users = UserRepository(session)  # 用户仓储
        self.orgs = OrganizationRepository(session)  # 企业仓储
        self.depts = DepartmentRepository(session)  # 部门仓储
        self.tokens = get_token_store()  # 令牌黑名单（Redis 或内存）

    # ------------------------------------------------------------------ 登录
    async def _resolve_org(self, organization_code: str | None) -> Organization:
        # 多租户第一步：用企业编码锁定 organization
        if organization_code:  # 前端传了企业编码（正式多租户场景）
            org = await self.orgs.get_by_code(organization_code.strip())  # 按 code 查
            if org is None:  # 编码不存在
                raise AuthError("企业编码不存在")
            if org.status != 1:  # 企业被停用
                raise AuthError("该企业已停用")
            return org  # 锁定到该租户

        # 未传编码：仅当系统里只有一个启用企业时才允许（方便本地演示）
        active = [org for org in await self.orgs.list_all() if org.status == 1]
        if not active:  # 一个企业都没有
            raise BadRequestError("系统尚未初始化，请先执行种子脚本")
        if len(active) > 1:  # 多个企业必须显式传编码，避免登错租户
            raise BadRequestError("存在多个企业，请提供 organization_code")
        return active[0]  # 唯一企业，直接用

    async def login(
        self,
        payload: LoginRequest,  # 企业编码 + 用户名 + 密码
        *,
        ip_address: str | None = None,  # 客户端 IP（写日志）
        user_agent: str | None = None,  # 浏览器 UA（写日志）
    ) -> TokenResponse:
        # ① 定企业
        org = await self._resolve_org(payload.organization_code)
        # ② 在该企业下按用户名查用户（不同企业可有同名用户）
        user = await self.users.get_by_username(org.id, payload.username)

        # ③ 用户不存在或密码不对：统一提示，避免泄露「用户是否存在」
        if user is None or not verify_password(payload.password, user.password_hash):
            await self._record_login(org.id, user.id if user else None, "failed", ip_address, user_agent)
            raise AuthError("用户名或密码错误")

        # ④ 账号被禁用
        if user.status != 1:
            await self._record_login(org.id, user.id, "disabled", ip_address, user_agent)
            raise AuthError("账号已被禁用，请联系管理员")

        # ④.5 企业订阅到期：非超管不可登录（平台租户 demo 豁免）
        from app.services.billing import BillingService

        roles = await self.users.roles_of(user.id)
        is_super = any(role.code == SUPER_ADMIN_ROLE_CODE for role in roles)
        billing = BillingService(self.session)
        await billing.refresh_billing_status(org)
        blocked = billing.org_login_blocked(org, is_platform_super_login=is_super)
        if blocked:
            await self._record_login(org.id, user.id, "failed", ip_address, user_agent)
            raise AuthError(blocked)

        user.last_login_at = now_naive()  # 更新最后登录时间
        await self._record_login(org.id, user.id, "success", ip_address, user_agent)  # 成功日志
        await self.session.commit()  # 持久化日志与 last_login_at
        return self._issue_tokens(user)  # ⑤ 签发 access + refresh

    # ------------------------------------------------------------------ 登录日志
    async def _record_login(
        self,
        organization_id: int,  # 哪个企业
        user_id: int | None,  # 哪个用户（失败时可能还没对上用户）
        status: str,  # success / failed / disabled
        ip_address: str | None,
        user_agent: str | None,
    ) -> None:
        self.session.add(  # 插入一条登录日志（尚未 commit）
            LoginLog(
                organization_id=organization_id,
                user_id=user_id,
                ip_address=ip_address,
                user_agent=(user_agent or "")[:2000] or None,  # 截断过长 UA
                status=status,
            )
        )
        await self.session.flush()  # 先刷到 DB，拿到自增 ID（如需要）

    # ------------------------------------------------------------------ 令牌
    def _issue_tokens(self, user: User) -> TokenResponse:
        # 双令牌都带上 user_id 与 organization_id
        access_token, _ = create_access_token(user.id, user.organization_id)  # 短令牌
        refresh_token, _ = create_refresh_token(user.id, user.organization_id)  # 长令牌
        return TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,  # 前端可读的秒数
        )

    async def refresh(self, refresh_token: str) -> TokenResponse:
        # 用 refresh 换新双令牌
        try:
            payload = decode_token(refresh_token, expected_type="refresh")  # 必须是 refresh
        except PyJWTError as exc:
            raise AuthError("刷新令牌无效或已过期") from exc

        if await self.tokens.is_revoked(payload.jti):  # 已退出或已轮换过
            raise AuthError("刷新令牌已失效，请重新登录")

        user = await self.users.get(int(payload.sub))  # 按令牌里的用户 ID 查人
        if user is None or user.status != 1:
            raise AuthError("账号不存在或已被禁用")

        await self.tokens.revoke(payload.jti, payload.exp)  # 旧 refresh 立刻作废（轮换）
        return self._issue_tokens(user)  # 发一对新的

    async def logout(self, access_payload: TokenPayload, refresh_token: str | None = None) -> None:
        # 退出：吊销 access；若前端把 refresh 也传来，一并吊销
        await self.tokens.revoke(access_payload.jti, access_payload.exp)
        if refresh_token:
            try:
                refresh_payload = decode_token(refresh_token, expected_type="refresh")
            except PyJWTError:
                return  # refresh 已坏就忽略，access 已吊销足够
            await self.tokens.revoke(refresh_payload.jti, refresh_payload.exp)

    # ------------------------------------------------------------------ 资料
    async def build_current_user(self, user: User) -> CurrentUserOut:
        # 组装前端 /me 需要的完整资料 + 权限列表
        org = await self.orgs.get(user.organization_id)  # 企业名
        dept = await self.depts.get(user.department_id) if user.department_id else None  # 部门名
        roles: list[Role] = await self.users.roles_of(user.id)  # 角色列表
        is_superuser = any(role.code == SUPER_ADMIN_ROLE_CODE for role in roles)  # 是否超管
        permissions = (
            list(ALL_PERMISSION_CODES)  # 超管：全权限
            if is_superuser
            else await self.users.permission_codes_of(user.id)  # 普通：角色汇总
        )
        # 平台超管不做企业人脸打卡，固定视为免检
        face_registered = True if is_superuser else False
        if not is_superuser:
            try:
                from app.services.attendance import AttendanceService

                face_registered = await AttendanceService(
                    self.session
                ).is_face_registered(user.id)
            except Exception:  # 人脸表未迁移或查询异常时，不阻断登录 /me
                face_registered = False
        return CurrentUserOut(
            id=user.id,
            username=user.username,
            real_name=user.real_name,
            email=user.email,
            phone=user.phone,
            avatar=user.avatar,
            organization_id=user.organization_id,
            organization_name=org.name if org else None,
            department_id=user.department_id,
            department_name=dept.name if dept else None,
            is_superuser=is_superuser,
            must_change_password=bool(getattr(user, "must_change_password", 0)),  # 首次强制改密
            face_registered=face_registered,
            roles=[RoleBrief.model_validate(role) for role in roles],  # 角色简要信息
            permissions=permissions,  # 前端菜单/按钮 has(code) 用
        )

    async def change_password(self, user: User, payload: PasswordChangeRequest) -> None:
        # 改密码：先验旧密码
        if not verify_password(payload.old_password, user.password_hash):
            raise AuthError("原密码不正确")
        if payload.old_password == payload.new_password:  # 防止「改」成一样
            raise BadRequestError("新密码不能与原密码相同")
        user.password_hash = hash_password(payload.new_password)  # 存新哈希
        user.must_change_password = 0  # 清除强制改密标记
        await self.session.commit()  # 落库

    async def update_profile(
        self, user: User, payload: ProfileUpdateRequest
    ) -> CurrentUserOut:
        data = payload.model_dump(exclude_unset=True)
        email = str(data.get("email") or payload.email)
        phone = str(data.get("phone") or payload.phone)
        if await self.users.email_exists(user.organization_id, email, user.id):
            raise BadRequestError("该邮箱已被其他用户使用")
        if await self.users.phone_exists(user.organization_id, phone, user.id):
            raise BadRequestError("该手机号已被其他用户使用")
        data["email"] = email
        data["phone"] = phone
        for field, value in data.items():
            setattr(user, field, value)
        await self.session.commit()
        return await self.build_current_user(user)

    @staticmethod
    def _mask_target(channel: str, target: str) -> str:
        if channel == "email":
            name, _, domain = target.partition("@")
            if not domain:
                return "***"
            keep = name[:2] if len(name) > 2 else name[:1]
            return f"{keep}***@{domain}"
        if len(target) >= 7:
            return f"{target[:3]}****{target[-4:]}"
        return "***"

    async def send_password_reset_code(
        self, payload: ForgotPasswordSendRequest
    ) -> ForgotPasswordSendResponse:
        import logging
        import random
        from datetime import timedelta

        from app.models.attendance import PasswordResetCode

        org = await self._resolve_org(payload.organization_code)
        account = payload.account.strip()
        if payload.channel == "email":
            user = await self.users.get_by_email(org.id, account.lower())
            if user is None:
                user = await self.users.get_by_email(org.id, account)
            target = (user.email if user else None) or account
        else:
            user = await self.users.get_by_phone(org.id, account)
            target = (user.phone if user else None) or account

        # 账号不存在时也先检查通道是否可用，避免「假成功」掩盖未配置/授权码错误
        from app.notify import sms_configured, smtp_configured

        if payload.channel == "email" and not smtp_configured():
            raise BadRequestError(
                "未配置邮件通道：请在 backend/.env 填写 SMTP 并重启后端"
            )
        if payload.channel == "phone" and not sms_configured():
            raise BadRequestError(
                "未配置短信通道：请在 backend/.env 填写互亿无线 "
                "SMS_IHUYI_API_ID / SMS_IHUYI_API_KEY 并重启后端"
            )

        # 统一提示，避免枚举账号是否存在（不回传验证码、不真正发送）
        if user is None or user.status != 1:
            return ForgotPasswordSendResponse(
                message="若该邮箱/手机号已绑定账号，验证码会发送到对应渠道，请查收",
                channel=payload.channel,
                masked_target=self._mask_target(payload.channel, account),
                expires_in=600,
                dev_code=None,
            )

        code = f"{random.randint(0, 999999):06d}"
        row = PasswordResetCode(
            organization_id=org.id,
            user_id=user.id,
            channel=payload.channel,
            target=target,
            code=code,
            expires_at=now_naive() + timedelta(minutes=10),
            used=0,
        )
        self.session.add(row)
        await self.session.commit()

        from app.notify import send_password_reset_email, send_sms_code

        # 真实发送：邮件走 SMTP，手机走阿里云短信；失败则报错，不假装已发送
        if payload.channel == "email":
            await send_password_reset_email(to=str(target), code=code, minutes=10)
            from app.core.config import settings as _settings

            sender = _settings.SMTP_FROM.strip()
            message = (
                f"验证码已发送到邮箱，请查收（含垃圾箱）。"
                f"发件邮箱：{sender}；若长时间未收到，多为邮箱拦截，可把账号邮箱改成与发件邮箱相同后再试"
            )
        else:
            await send_sms_code(phone=str(target), code=code)
            message = "验证码已发送到手机，请查收短信"

        logging.getLogger("app.auth").info(
            "密码重置验证码已发送 org=%s user=%s channel=%s target=%s",
            org.code,
            user.username,
            payload.channel,
            self._mask_target(payload.channel, str(target)),
        )
        return ForgotPasswordSendResponse(
            message=message,
            channel=payload.channel,
            masked_target=self._mask_target(payload.channel, str(target)),
            expires_in=600,
            # 真实通道下不回传验证码，避免接口泄露
            dev_code=None,
        )

    async def reset_password_with_code(self, payload: ForgotPasswordResetRequest) -> None:
        from sqlalchemy import select

        from app.models.attendance import PasswordResetCode

        org = await self._resolve_org(payload.organization_code)
        account = payload.account.strip()
        if payload.channel == "email":
            user = await self.users.get_by_email(org.id, account.lower())
            if user is None:
                user = await self.users.get_by_email(org.id, account)
        else:
            user = await self.users.get_by_phone(org.id, account)
        if user is None or user.status != 1:
            raise AuthError("验证码无效或已过期")

        row = await self.session.scalar(
            select(PasswordResetCode)
            .where(
                PasswordResetCode.user_id == user.id,
                PasswordResetCode.channel == payload.channel,
                PasswordResetCode.code == payload.code.strip(),
                PasswordResetCode.used == 0,
            )
            .order_by(PasswordResetCode.id.desc())
            .limit(1)
        )
        if row is None or row.expires_at <= now_naive():
            raise AuthError("验证码无效或已过期")

        row.used = 1
        user.password_hash = hash_password(payload.new_password)
        user.must_change_password = 0
        await self.session.commit()
