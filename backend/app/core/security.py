# 【登录权限 · 密码与 JWT】
# 密码用 Argon2id；令牌分 access(短) / refresh(长)；载荷含 sub/org/jti/typ

from __future__ import annotations  # 延迟解析类型注解

import uuid  # 生成令牌唯一 ID（jti）
from dataclasses import dataclass  # 解码后的载荷结构
from datetime import datetime, timedelta, timezone  # 签发时间、过期时间
from typing import Literal  # 限制令牌类型只能是 access 或 refresh

import jwt  # PyJWT：签发/校验 JSON Web Token
from pwdlib import PasswordHash  # 密码哈希库（推荐 Argon2id）

from app.core.config import settings  # 读 SECRET_KEY、过期分钟数等配置

TokenType = Literal["access", "refresh"]  # 令牌类型字面量

# 使用 pwdlib 推荐参数创建哈希器（内部为 argon2id）
password_hasher = PasswordHash.recommended()


@dataclass(slots=True)
class TokenPayload:
    # 解码后的 JWT 内容，给 deps / AuthService 用

    sub: str  # 用户 ID（字符串形式）
    organization_id: int  # 租户/企业 ID（多租户关键）
    token_type: TokenType  # access=调业务；refresh=只能换新令牌
    jti: str  # 本枚令牌唯一 ID，用于退出/轮换时吊销
    exp: datetime  # 过期时间（UTC）


def hash_password(raw_password: str) -> str:
    # 把明文密码变成不可逆哈希，入库只存哈希
    return password_hasher.hash(raw_password)


def verify_password(raw_password: str, password_hash: str) -> bool:
    # 登录时：明文 vs 库里的哈希
    try:
        return password_hasher.verify(raw_password, password_hash)  # 匹配返回 True
    except Exception:  # 哈希损坏或算法不匹配
        return False  # 一律当校验失败，避免抛出内部错误细节


def _encode(
    user_id: int,  # 用户主键
    organization_id: int,  # 企业主键
    token_type: TokenType,  # access 或 refresh
    expires_delta: timedelta,  # 多久后过期
) -> tuple[str, TokenPayload]:
    # 统一签发：组装 JWT 载荷并签名
    now = datetime.now(timezone.utc)  # 当前 UTC 时间
    expire = now + expires_delta  # 计算过期点
    jti = uuid.uuid4().hex  # 随机唯一令牌 ID
    payload = {  # JWT 标准/自定义字段
        "sub": str(user_id),  # subject：用户 ID
        "org": organization_id,  # 自定义：企业 ID 进令牌
        "typ": token_type,  # 自定义：令牌类型
        "jti": jti,  # JWT ID：用于吊销
        "iat": int(now.timestamp()),  # issued at：签发时间戳
        "exp": int(expire.timestamp()),  # expire：过期时间戳
    }
    # 用密钥和算法签名，得到 token 字符串
    token = jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    return token, TokenPayload(  # 同时返回字符串和结构化载荷
        sub=str(user_id),
        organization_id=organization_id,
        token_type=token_type,
        jti=jti,
        exp=expire,
    )


def create_access_token(user_id: int, organization_id: int) -> tuple[str, TokenPayload]:
    # 签发短命访问令牌（默认约 60 分钟，见配置）
    return _encode(
        user_id,
        organization_id,
        "access",
        timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),  # 从配置读分钟数
    )


def create_refresh_token(user_id: int, organization_id: int) -> tuple[str, TokenPayload]:
    # 签发长命刷新令牌（默认约 7 天）；刷新时会吊销旧 jti
    return _encode(
        user_id,
        organization_id,
        "refresh",
        timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),  # 从配置读天数
    )


def decode_token(token: str, *, expected_type: TokenType | None = None) -> TokenPayload:
    # 解码并校验 JWT；无效/过期/类型不符时抛 jwt 异常，上层转 401
    payload = jwt.decode(
        token,  # 前端传来的 token 字符串
        settings.SECRET_KEY,  # 必须与签发时同一密钥
        algorithms=[settings.ALGORITHM],  # 允许的算法列表
        options={"require": ["exp", "sub", "typ", "jti"]},  # 这些字段缺一不可
    )
    token_type = payload.get("typ")  # 取出令牌类型
    # 若调用方要求特定类型（如只要 access），则严格校验，防止 refresh 冒充 access
    if expected_type and token_type != expected_type:
        raise jwt.InvalidTokenError(
            f"token type mismatch: expected {expected_type}, got {token_type}"
        )
    return TokenPayload(  # 转成内部使用的数据类
        sub=str(payload["sub"]),  # 用户 ID
        organization_id=int(payload["org"]),  # 企业 ID
        token_type=token_type,  # access / refresh
        jti=str(payload["jti"]),  # 令牌唯一 ID
        exp=datetime.fromtimestamp(int(payload["exp"]), tz=timezone.utc),  # 过期时间
    )
