# 【登录权限 · 路由薄层】路径前缀 /api/v1/auth
# 这里几乎不写业务：收参数 → 调 AuthService → 返回结果

from __future__ import annotations  # 延迟解析类型注解

from fastapi import APIRouter, Request  # 路由分组、读取客户端 IP/UA

from app.api.deps import DBDep, CurrentUserDep  # 注入数据库会话、当前登录用户
from app.schemas.auth import (  # 请求/响应的 Pydantic 模型
    CurrentUserOut,  # /me 返回的当前用户信息
    ForgotPasswordResetRequest,
    ForgotPasswordSendRequest,
    ForgotPasswordSendResponse,
    LoginRequest,  # 登录入参：企业编码、用户名、密码
    LogoutRequest,  # 退出时可带 refresh_token
    PasswordChangeRequest,  # 改密入参
    ProfileUpdateRequest,  # 改资料入参
    RefreshRequest,  # 刷新令牌入参
    TokenResponse,  # 登录/刷新返回的双令牌
)
from app.schemas.common import MessageResponse  # 简单消息响应 {message: ...}
from app.services.auth import AuthService  # 认证业务逻辑

router = APIRouter(prefix="/auth", tags=["认证"])  # 挂到 /auth，Swagger 分组名「认证」


def _client_ip(request: Request) -> str | None:
    # 优先取反向代理转发的真实 IP
    forwarded = request.headers.get("x-forwarded-for")  # 可能是 "客户端, 代理1, 代理2"
    if forwarded:
        return forwarded.split(",")[0].strip()  # 取第一个（最原始客户端）
    return request.client.host if request.client else None  # 直连时用 socket 对端地址


@router.post("/login", response_model=TokenResponse, summary="用户登录")
async def login(payload: LoginRequest, request: Request, db: DBDep) -> TokenResponse:
    # POST /auth/login：企业编码+用户名+密码 → access + refresh
    service = AuthService(db)  # 用本请求的 Session 创建服务
    return await service.login(  # 交给业务层处理验密、发令牌
        payload,  # 登录表单
        ip_address=_client_ip(request),  # 记入登录日志
        user_agent=request.headers.get("user-agent"),  # 记入登录日志
    )


@router.post("/refresh", response_model=TokenResponse, summary="刷新访问令牌")
async def refresh(payload: RefreshRequest, db: DBDep) -> TokenResponse:
    # POST /auth/refresh：access 过期后用 refresh 换新双令牌（旧 refresh 会吊销）
    return await AuthService(db).refresh(payload.refresh_token)


@router.post("/logout", response_model=MessageResponse, summary="退出登录")
async def logout(
    payload: LogoutRequest, current: CurrentUserDep, db: DBDep
) -> MessageResponse:
    # POST /auth/logout：把当前 access（及可选 refresh）的 jti 写入吊销名单
    await AuthService(db).logout(current.payload, payload.refresh_token)
    return MessageResponse(message="已退出登录")  # 前端清本地 token 即可


@router.get("/me", response_model=CurrentUserOut, summary="当前登录用户")
async def me(current: CurrentUserDep, db: DBDep) -> CurrentUserOut:
    # GET /auth/me：返回角色、权限列表、是否强制改密等（前端菜单鉴权用）
    return await AuthService(db).build_current_user(current.user)


@router.put("/me", response_model=CurrentUserOut, summary="修改个人资料")
async def update_me(
    payload: ProfileUpdateRequest, current: CurrentUserDep, db: DBDep
) -> CurrentUserOut:
    # PUT /auth/me：改姓名/邮箱/手机等
    return await AuthService(db).update_profile(current.user, payload)


@router.put("/me/password", response_model=MessageResponse, summary="修改密码")
async def change_password(
    payload: PasswordChangeRequest, current: CurrentUserDep, db: DBDep
) -> MessageResponse:
    # PUT /auth/me/password：校验旧密码后写入新哈希，并清除「必须改密」标记
    await AuthService(db).change_password(current.user, payload)
    return MessageResponse(message="密码修改成功，请重新登录")


@router.post(
    "/forgot-password/send-code",
    response_model=ForgotPasswordSendResponse,
    summary="忘记密码：发送邮箱/手机验证码",
)
async def forgot_password_send_code(
    payload: ForgotPasswordSendRequest, db: DBDep
) -> ForgotPasswordSendResponse:
    return await AuthService(db).send_password_reset_code(payload)


@router.post(
    "/forgot-password/reset",
    response_model=MessageResponse,
    summary="忘记密码：验证码重置密码",
)
async def forgot_password_reset(
    payload: ForgotPasswordResetRequest, db: DBDep
) -> MessageResponse:
    await AuthService(db).reset_password_with_code(payload)
    return MessageResponse(message="密码已重置，请使用新密码登录")
