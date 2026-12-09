from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator


def _strip_data_url(value: str) -> str:
    raw = (value or "").strip()
    if not raw:
        raise ValueError("人脸图片不能为空")
    if raw.startswith("data:image"):
        parts = raw.split(",", 1)
        if len(parts) != 2 or not parts[1].strip():
            raise ValueError("人脸图片格式不正确")
        raw = parts[1].strip()
    if len(raw) < 100:
        raise ValueError("人脸图片过短，请重新拍摄")
    # 限制约 2MB base64
    if len(raw) > 2_800_000:
        raise ValueError("人脸图片过大，请降低摄像头分辨率后重试")
    return raw


class FaceStatusRead(BaseModel):
    registered: bool
    registered_at: datetime | None = None


class FaceRegisterRequest(BaseModel):
    face_image_base64: str = Field(description="人脸 JPEG/PNG 的 base64（可带 data URL 前缀）")
    liveness_passed: bool = True
    liveness_actions: list[str] = Field(
        default_factory=list,
        description="已完成的活体动作，如 turn_left / turn_right / blink",
    )

    @field_validator("face_image_base64")
    @classmethod
    def _face(cls, value: str) -> str:
        return _strip_data_url(value)

    @field_validator("liveness_actions")
    @classmethod
    def _actions(cls, value: list[str]) -> list[str]:
        required = {"turn_left", "turn_right", "blink"}
        got = {str(x).strip() for x in value if str(x).strip()}
        if not required.issubset(got):
            raise ValueError("活体检测未完成：需要左右转头并眨眼")
        return sorted(got)


class AttendanceCheckRequest(BaseModel):
    check_type: str = Field(default="check_in", pattern="^(check_in|check_out)$")
    face_image_base64: str
    liveness_passed: bool = True
    liveness_actions: list[str] = Field(default_factory=list)
    remark: str | None = Field(default=None, max_length=255)

    @field_validator("face_image_base64")
    @classmethod
    def _face(cls, value: str) -> str:
        return _strip_data_url(value)

    @field_validator("liveness_actions")
    @classmethod
    def _actions(cls, value: list[str]) -> list[str]:
        required = {"turn_left", "turn_right", "blink"}
        got = {str(x).strip() for x in value if str(x).strip()}
        if not required.issubset(got):
            raise ValueError("活体检测未完成：需要左右转头并眨眼")
        return sorted(got)


class AttendanceRecordRead(BaseModel):
    id: int
    organization_id: int
    user_id: int
    username: str | None = None
    real_name: str | None = None
    check_type: str
    checked_at: datetime
    liveness_passed: int
    liveness_actions: str | None = None
    status: str
    remark: str | None = None
    # 列表默认不返回大图；详情可选
    has_face_image: bool = True

    model_config = {"from_attributes": True}


class AttendanceFaceImageRead(BaseModel):
    face_image_base64: str
