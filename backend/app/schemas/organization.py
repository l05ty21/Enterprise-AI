from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class OrganizationCreate(BaseModel):
    """平台超管开通新企业。"""

    name: str = Field(min_length=2, max_length=128, description="企业名称")
    code: str = Field(min_length=2, max_length=64, description="企业编码（登录用）")
    admin_username: str = Field(min_length=3, max_length=64, description="初始企业管理员用户名")
    admin_password: str = Field(min_length=8, max_length=72, description="初始密码")
    admin_real_name: str | None = Field(default=None, max_length=64)
    admin_email: str | None = Field(default=None, max_length=128)
    with_sample_departments: bool = Field(
        default=True, description="是否创建总公司/技术部/产品部/市场部示例部门"
    )

    @field_validator("code")
    @classmethod
    def _normalize_code(cls, value: str) -> str:
        code = value.strip().lower()
        if not code.replace("-", "").replace("_", "").isalnum():
            raise ValueError("企业编码仅允许字母、数字、下划线和短横线")
        return code

    @field_validator("admin_username")
    @classmethod
    def _normalize_username(cls, value: str) -> str:
        return value.strip()


class OrganizationRead(BaseModel):
    id: int
    name: str
    code: str
    status: int
    created_at: datetime | None = None
    user_count: int = 0
    admin_username: str | None = None

    model_config = {"from_attributes": True}


class OrganizationProvisionResult(BaseModel):
    organization: OrganizationRead
    admin_username: str
    message: str
