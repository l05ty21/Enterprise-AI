from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class BillingPlanRead(BaseModel):
    id: int
    code: str
    name: str
    billing_period: str
    price_cent: int
    seat_limit: int
    description: str | None = None
    is_enabled: int = 1

    model_config = {"from_attributes": True}


class SubscriptionRead(BaseModel):
    organization_id: int
    organization_name: str
    organization_code: str
    plan_code: str | None = None
    plan_name: str | None = None
    seat_limit: int
    seat_used: int
    expires_at: datetime | None = None
    billing_status: str
    is_expired: bool
    days_left: int | None = None


class CreateOrderRequest(BaseModel):
    plan_id: int = Field(ge=1)


class ManualConfirmRequest(BaseModel):
    note: str | None = Field(default=None, max_length=255, description="到账备注，可选")


class BillingOrderRead(BaseModel):
    id: int
    order_no: str
    organization_id: int
    organization_name: str | None = None
    organization_code: str | None = None
    plan_id: int
    plan_name: str | None = None
    plan_code: str | None = None
    billing_period: str | None = None
    amount_cent: int
    status: str
    alipay_trade_no: str | None = None
    paid_at: datetime | None = None
    subject: str
    created_at: datetime | None = None
    payment_channel: str | None = None
    confirm_note: str | None = None
    confirmed_by: int | None = None
    pay_url: str | None = None
    pay_html: str | None = None
    mock_pay_available: bool = False
    # unpaid=未支付 / awaiting_confirm=已付款待后台确认 / activated=已开通
    pay_status: str = "unpaid"

    model_config = {"from_attributes": True}
