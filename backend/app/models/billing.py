from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, SmallInteger, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin
from app.db.types import bigint_unsigned


class BillingPlan(Base, TimestampMixin):
    """可售卖的企业套餐（月/年）。"""

    __tablename__ = "billing_plans"

    id: Mapped[int] = mapped_column(bigint_unsigned(), primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(32), nullable=False, comment="套餐编码 basic/pro")
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    billing_period: Mapped[str] = mapped_column(
        String(16), nullable=False, comment="month / year"
    )
    price_cent: Mapped[int] = mapped_column(Integer, nullable=False, comment="价格（分）")
    seat_limit: Mapped[int] = mapped_column(Integer, nullable=False, server_default="20")
    description: Mapped[str | None] = mapped_column(String(255))
    is_enabled: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="1")

    __table_args__ = (
        UniqueConstraint("code", "billing_period", name="uk_billing_plan_code_period"),
        Index("idx_billing_plan_enabled", "is_enabled"),
    )


class BillingOrder(Base, TimestampMixin):
    """套餐支付订单。"""

    __tablename__ = "billing_orders"

    id: Mapped[int] = mapped_column(bigint_unsigned(), primary_key=True, autoincrement=True)
    order_no: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    organization_id: Mapped[int] = mapped_column(
        bigint_unsigned(), ForeignKey("organizations.id"), nullable=False
    )
    plan_id: Mapped[int] = mapped_column(
        bigint_unsigned(), ForeignKey("billing_plans.id"), nullable=False
    )
    amount_cent: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default="pending", comment="pending/paid/closed"
    )
    alipay_trade_no: Mapped[str | None] = mapped_column(String(64))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_by: Mapped[int | None] = mapped_column(bigint_unsigned())
    subject: Mapped[str] = mapped_column(String(128), nullable=False, server_default="")
    payment_channel: Mapped[str | None] = mapped_column(
        String(16), comment="alipay / manual / mock"
    )
    confirm_note: Mapped[str | None] = mapped_column(String(255), comment="后台确认备注")
    confirmed_by: Mapped[int | None] = mapped_column(
        bigint_unsigned(), comment="确认人用户 ID"
    )

    __table_args__ = (
        Index("idx_billing_order_org", "organization_id", "created_at"),
        Index("idx_billing_order_status", "status"),
    )
