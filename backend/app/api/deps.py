# 【登录权限 · 安全心脏】每个需登录接口都会经过这里
# 面试打开顺序：auth 路由 → auth 服务 → security.py → 本文件

from __future__ import annotations  # 允许类型注解里用尚未定义的类名（如 CurrentUser）

from dataclasses import dataclass  # 用数据类承载「当前登录用户」上下文
from typing import Annotated  # FastAPI 依赖注入常用写法：Annotated[类型, Depends(...)]

import jwt  # 捕获 JWT 解码异常（过期/伪造）
from fastapi import Depends  # 声明接口依赖（自动注入 db、当前用户等）
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer  # 从 Header 取 Bearer Token
from sqlalchemy.ext.asyncio import AsyncSession  # 异步数据库会话类型

from app.core.constants import ALL_PERMISSION_CODES, SUPER_ADMIN_ROLE_CODE  # 全权限码列表、超管角色码
from app.core.exceptions import AuthError, PermissionDenied  # 401 未登录 / 403 无权限
from app.core.security import TokenPayload, decode_token  # JWT 载荷结构、解码函数
from app.core.token_store import get_token_store  # 令牌吊销名单（退出后立刻失效）
from app.db.session import get_db  # 每个请求一个异步 Session
from app.models.user import User  # 用户 ORM 模型
from app.repositories.user import UserRepository  # 用户查库封装

# 从请求头读 Authorization: Bearer xxx；auto_error=False 表示缺 token 时不自动 403，我们自己抛统一错误
bearer_scheme = HTTPBearer(auto_error=False, description="Bearer <access_token>")


@dataclass(slots=True)  # slots=True：更省内存、属性固定
class CurrentUser:
    # 当前请求的登录上下文；权限在进接口前就算好，业务里不用反复查库

    user: User  # 数据库里的用户对象
    payload: TokenPayload  # 解码后的 JWT 内容（含 jti、org 等）
    permissions: set[str]  # 当前用户拥有的权限码集合，如 {"ticket:create"}
    is_superuser: bool  # 是否超级管理员（超管直通所有权限）

    @property
    def organization_id(self) -> int:
        # 租户 ID：只从登录用户取，业务层不要信前端传的 org
        return self.user.organization_id

    @property
    def id(self) -> int:
        # 当前用户主键 ID 的快捷属性
        return self.user.id

    def has(self, *codes: str) -> bool:
        # 是否同时拥有传入的所有权限码；超管恒为 True
        return self.is_superuser or all(code in self.permissions for code in codes)


async def get_current_user(
    # FastAPI 自动注入：解析出来的 Bearer 凭证（可能为 None）
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    # FastAPI 自动注入：当前请求的数据库会话
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CurrentUser:
    # ---------- 步骤1：有没有带 Token ----------
    if credentials is None:  # 请求头没有 Authorization
        raise AuthError("缺少访问令牌")  # 返回 401
    try:
        # ---------- 步骤2：解码 JWT，且必须是 access 类型 ----------
        payload = decode_token(credentials.credentials, expected_type="access")
    except jwt.PyJWTError as exc:  # 签名错、过期、缺字段等
        raise AuthError("访问令牌无效或已过期") from exc  # 转成业务 401

    # ---------- 步骤3：是否已退出（jti 在黑名单） ----------
    if await get_token_store().is_revoked(payload.jti):  # 退出登录会写入吊销名单
        raise AuthError("令牌已失效，请重新登录")

    repo = UserRepository(db)  # 用当前会话创建用户仓储
    user = await repo.get(int(payload.sub))  # sub 里是用户 ID 字符串 → 查库
    # ---------- 步骤4：用户存在且启用 ----------
    if user is None or user.status != 1:  # 1=启用
        raise AuthError("账号不存在或已被禁用")
    # ---------- 步骤5：防串租户（令牌 org 必须等于用户所属企业） ----------
    if user.organization_id != payload.organization_id:
        raise AuthError("令牌与账号所属企业不匹配")

    roles = await repo.roles_of(user.id)  # 查出用户所有角色
    # ---------- 步骤6：算权限集 ----------
    is_superuser = any(role.code == SUPER_ADMIN_ROLE_CODE for role in roles)  # 是否超管
    permissions = (
        set(ALL_PERMISSION_CODES)  # 超管：直接给全部权限码
        if is_superuser
        else set(await repo.permission_codes_of(user.id))  # 普通用户：按角色汇总权限
    )
    return CurrentUser(  # 打包成请求上下文，供后续接口使用
        user=user, payload=payload, permissions=permissions, is_superuser=is_superuser
    )


def require_permissions(*codes: str):
    # 接口级权限工厂。用法：Depends(require_permissions("ticket:create"))
    # 前端隐藏菜单不算安全；真正卡口在这里

    async def _checker(
        # 先拿到已通过身份校验的 CurrentUser
        current: Annotated[CurrentUser, Depends(get_current_user)]
    ) -> CurrentUser:
        if current.is_superuser:  # 超管：不检查具体权限码，直接放行
            return current
        # 找出请求声明的权限里，用户缺哪些
        missing = [code for code in codes if code not in current.permissions]
        if missing:  # 缺任一权限 → 403
            raise PermissionDenied(f"缺少权限: {', '.join(missing)}")
        return current  # 权限足够，把 CurrentUser 继续传给路由函数

    return _checker  # 返回依赖函数，供 Depends(...) 使用


def require_superuser():
    """平台级操作（如开通企业）仅超级管理员可调用。"""

    async def _checker(
        current: Annotated[CurrentUser, Depends(get_current_user)],
    ) -> CurrentUser:
        if not current.is_superuser:
            raise PermissionDenied("仅平台超级管理员可操作")
        return current

    return _checker


# 路由里常用的类型别名，少写重复 Depends
DBDep = Annotated[AsyncSession, Depends(get_db)]  # 只要数据库会话
CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]  # 只要登录用户（不额外要业务权限码）
SuperuserDep = Annotated[CurrentUser, Depends(require_superuser())]
