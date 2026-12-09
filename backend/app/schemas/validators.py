"""共享字段校验，避免 auth/user schema 循环导入。"""

from __future__ import annotations

import re

PHONE_PATTERN = re.compile(r"^1[3-9]\d{9}$")


def validate_password(value: str) -> str:
    if len(value) < 8:
        raise ValueError("密码长度不能少于 8 位")
    if not any(ch.isalpha() for ch in value):
        raise ValueError("密码必须包含字母")
    if not any(ch.isdigit() for ch in value):
        raise ValueError("密码必须包含数字")
    return value


def validate_phone(value: str) -> str:
    phone = value.strip()
    if not PHONE_PATTERN.fullmatch(phone):
        raise ValueError("手机号须为 11 位中国大陆号码")
    return phone
