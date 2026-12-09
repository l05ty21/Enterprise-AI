from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, SmallInteger, String, Text, UniqueConstraint
from sqlalchemy.dialects.mysql import MEDIUMTEXT
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin
from app.db.types import bigint_unsigned

FaceImageType = MEDIUMTEXT().with_variant(Text(), "sqlite")


class UserFaceProfile(Base, TimestampMixin):
    """用户人脸档案（base64 存储）。"""

    __tablename__ = "user_face_profiles"

    id: Mapped[int] = mapped_column(bigint_unsigned(), primary_key=True, autoincrement=True)
    organization_id: Mapped[int] = mapped_column(
        bigint_unsigned(), ForeignKey("organizations.id"), nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        bigint_unsigned(), ForeignKey("users.id"), nullable=False
    )
    face_image_base64: Mapped[str] = mapped_column(FaceImageType, nullable=False)
    liveness_passed: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="1")
    liveness_actions: Mapped[str | None] = mapped_column(String(255))

    __table_args__ = (
        UniqueConstraint("user_id", name="uk_user_face_user"),
        Index("idx_user_face_org", "organization_id"),
    )


class AttendanceRecord(Base, TimestampMixin):
    """打卡记录（含活体通过后的人脸快照 base64）。"""

    __tablename__ = "attendance_records"

    id: Mapped[int] = mapped_column(bigint_unsigned(), primary_key=True, autoincrement=True)
    organization_id: Mapped[int] = mapped_column(
        bigint_unsigned(), ForeignKey("organizations.id"), nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        bigint_unsigned(), ForeignKey("users.id"), nullable=False
    )
    check_type: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default="check_in", comment="check_in / check_out"
    )
    checked_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    face_image_base64: Mapped[str] = mapped_column(FaceImageType, nullable=False)
    liveness_passed: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="1")
    liveness_actions: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="ok")
    remark: Mapped[str | None] = mapped_column(String(255))

    __table_args__ = (
        Index("idx_attendance_org_user_time", "organization_id", "user_id", "checked_at"),
    )


class PasswordResetCode(Base, TimestampMixin):
    """忘记密码：邮箱 / 手机验证码。"""

    __tablename__ = "password_reset_codes"

    id: Mapped[int] = mapped_column(bigint_unsigned(), primary_key=True, autoincrement=True)
    organization_id: Mapped[int] = mapped_column(
        bigint_unsigned(), ForeignKey("organizations.id"), nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        bigint_unsigned(), ForeignKey("users.id"), nullable=False
    )
    channel: Mapped[str] = mapped_column(String(16), nullable=False, comment="email / phone")
    target: Mapped[str] = mapped_column(String(128), nullable=False)
    code: Mapped[str] = mapped_column(String(16), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    used: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")

    __table_args__ = (Index("idx_pwd_reset_user_channel", "user_id", "channel", "used"),)
