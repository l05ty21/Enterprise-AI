"""企业套餐下单、支付生效、席位与到期。"""

from __future__ import annotations

import logging
import uuid
from datetime import timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.billing.alipay import (
    build_page_pay_form,
    query_trade,
    sync_return_looks_paid,
    verify_notify,
    yuan_from_cent,
)
from app.core.config import settings
from app.core.exceptions import BadRequestError, NotFoundError, PermissionDenied
from app.models.billing import BillingOrder, BillingPlan
from app.models.organization import Organization
from app.models.user import User
from app.schemas.billing import (
    BillingOrderRead,
    BillingPlanRead,
    CreateOrderRequest,
    SubscriptionRead,
)
from app.schemas.common import Page, PageParams
from app.utils.datetime import now_naive

logger = logging.getLogger("app.billing")


class BillingService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_plans(self) -> list[BillingPlanRead]:
        rows = list(
            await self.session.scalars(
                select(BillingPlan)
                .where(BillingPlan.is_enabled == 1)
                .order_by(BillingPlan.code.asc(), BillingPlan.billing_period.asc())
            )
        )
        return [BillingPlanRead.model_validate(row) for row in rows]

    async def list_orders_admin(
        self,
        *,
        page: PageParams,
        status: str | None = None,
        pay_status: str | None = None,
        keyword: str | None = None,
    ) -> Page[BillingOrderRead]:
        """平台超管：跨企业订单列表。

        pay_status:
        - unpaid：未支付（pending 且无支付宝流水）
        - awaiting_confirm：已付款待确认（pending 且有支付宝流水）
        - activated：已开通（paid）
        """
        stmt = (
            select(BillingOrder, BillingPlan, Organization)
            .join(BillingPlan, BillingPlan.id == BillingOrder.plan_id)
            .join(Organization, Organization.id == BillingOrder.organization_id)
        )
        count_stmt = (
            select(func.count())
            .select_from(BillingOrder)
            .join(Organization, Organization.id == BillingOrder.organization_id)
        )

        ps = (pay_status or "").strip()
        if ps == "unpaid":
            unpaid_filter = (BillingOrder.status == "pending") & (
                BillingOrder.alipay_trade_no.is_(None)
            )
            stmt = stmt.where(unpaid_filter)
            count_stmt = count_stmt.where(unpaid_filter)
        elif ps == "awaiting_confirm":
            await_filter = (BillingOrder.status == "pending") & (
                BillingOrder.alipay_trade_no.is_not(None)
            )
            stmt = stmt.where(await_filter)
            count_stmt = count_stmt.where(await_filter)
        elif ps == "activated":
            stmt = stmt.where(BillingOrder.status == "paid")
            count_stmt = count_stmt.where(BillingOrder.status == "paid")
        elif ps == "closed":
            stmt = stmt.where(BillingOrder.status == "closed")
            count_stmt = count_stmt.where(BillingOrder.status == "closed")
        elif status:
            stmt = stmt.where(BillingOrder.status == status)
            count_stmt = count_stmt.where(BillingOrder.status == status)

        kw = (keyword or "").strip()
        if kw:
            like = f"%{kw}%"
            filter_kw = or_(
                BillingOrder.order_no.like(like),
                Organization.name.like(like),
                Organization.code.like(like),
                BillingOrder.subject.like(like),
            )
            stmt = stmt.where(filter_kw)
            count_stmt = count_stmt.where(filter_kw)

        total = int(await self.session.scalar(count_stmt) or 0)
        rows = list(
            await self.session.execute(
                stmt.order_by(BillingOrder.id.desc())
                .offset(page.offset)
                .limit(page.limit)
            )
        )
        items = [
            self._to_order_read(order, plan=plan, organization=org)
            for order, plan, org in rows
        ]
        return Page[BillingOrderRead](
            items=items, total=total, page=page.page, page_size=page.page_size
        )

    async def _seat_used(self, organization_id: int) -> int:
        return int(
            await self.session.scalar(
                select(func.count())
                .select_from(User)
                .where(User.organization_id == organization_id, User.status == 1)
            )
            or 0
        )

    @staticmethod
    def _plan_display_name(code: str | None, plan: BillingPlan | None = None) -> str:
        if plan is not None:
            # 「基础版（月付）」→「基础版」
            name = plan.name.replace("（月付）", "").replace("（年付）", "").strip()
            if name:
                return name
        labels = {"basic": "基础版", "pro": "专业版"}
        if code and code in labels:
            return labels[code]
        return "试用"

    async def _resolve_plan_by_code(self, code: str | None) -> BillingPlan | None:
        if not code:
            return None
        return await self.session.scalar(
            select(BillingPlan)
            .where(BillingPlan.code == code, BillingPlan.is_enabled == 1)
            .order_by(BillingPlan.billing_period.asc())
            .limit(1)
        )

    async def _record_alipay_trade_no(
        self, order: BillingOrder, trade_no: str | None
    ) -> None:
        """仅记录支付宝流水，不改订单状态、不开通套餐（须后台手动确认）。"""
        if not trade_no or order.status != "pending":
            return
        if order.alipay_trade_no == trade_no[:64]:
            return
        order.alipay_trade_no = trade_no[:64]
        if not order.payment_channel:
            order.payment_channel = "alipay"
        await self.session.commit()
        await self.session.refresh(order)

    async def get_subscription(self, organization_id: int) -> SubscriptionRead:
        org = await self.session.get(Organization, organization_id)
        if org is None:
            raise NotFoundError("企业不存在")
        # 套餐开通仅由平台「订单确认」完成，此处只读当前订阅状态
        await self.refresh_billing_status(org)
        expires = org.expires_at
        now = now_naive()
        is_expired = bool(expires and expires <= now) or org.billing_status == "expired"
        days_left = None
        if expires and not is_expired:
            days_left = max(0, (expires.date() - now.date()).days)
        plan = await self._resolve_plan_by_code(org.plan_code)
        return SubscriptionRead(
            organization_id=org.id,
            organization_name=org.name,
            organization_code=org.code,
            plan_code=org.plan_code,
            plan_name=self._plan_display_name(org.plan_code, plan),
            seat_limit=org.seat_limit or settings.BILLING_TRIAL_SEAT_LIMIT,
            seat_used=await self._seat_used(org.id),
            expires_at=org.expires_at,
            billing_status=org.billing_status,
            is_expired=is_expired,
            days_left=days_left,
        )

    async def refresh_billing_status(self, org: Organization) -> None:
        if org.code == settings.BILLING_PLATFORM_ORG_CODE:
            return
        if org.expires_at and org.expires_at <= now_naive() and org.billing_status != "expired":
            org.billing_status = "expired"
            await self.session.commit()

    def _to_order_read(
        self,
        order: BillingOrder,
        *,
        plan: BillingPlan | None = None,
        organization: Organization | None = None,
        pay_url: str | None = None,
        pay_html: str | None = None,
    ) -> BillingOrderRead:
        return BillingOrderRead(
            id=order.id,
            order_no=order.order_no,
            organization_id=order.organization_id,
            organization_name=organization.name if organization else None,
            organization_code=organization.code if organization else None,
            plan_id=order.plan_id,
            plan_name=plan.name if plan else None,
            plan_code=plan.code if plan else None,
            billing_period=plan.billing_period if plan else None,
            amount_cent=order.amount_cent,
            status=order.status,
            alipay_trade_no=order.alipay_trade_no,
            paid_at=order.paid_at,
            subject=order.subject,
            created_at=order.created_at,
            payment_channel=order.payment_channel,
            confirm_note=order.confirm_note,
            confirmed_by=order.confirmed_by,
            pay_url=pay_url,
            pay_html=pay_html,
            mock_pay_available=(
                settings.APP_ENV == "dev" and not settings.ALIPAY_ENABLED
            ),
            pay_status=self._pay_status(order),
        )

    @staticmethod
    def _pay_status(order: BillingOrder) -> str:
        if order.status == "paid":
            return "activated"
        # 有支付宝流水 = 渠道侧已付款，待平台确认开通
        if order.alipay_trade_no:
            return "awaiting_confirm"
        return "unpaid"

    async def create_order(
        self,
        *,
        organization_id: int,
        user_id: int,
        payload: CreateOrderRequest,
    ) -> BillingOrderRead:
        plan = await self.session.get(BillingPlan, payload.plan_id)
        if plan is None or plan.is_enabled != 1:
            raise NotFoundError("套餐不存在或已下架")
        org = await self.session.get(Organization, organization_id)
        if org is None:
            raise NotFoundError("企业不存在")

        order_no = f"B{now_naive():%Y%m%d%H%M%S}{uuid.uuid4().hex[:8].upper()}"
        subject = f"{settings.APP_NAME}-{plan.name}"
        order = BillingOrder(
            order_no=order_no,
            organization_id=organization_id,
            plan_id=plan.id,
            amount_cent=plan.price_cent,
            status="pending",
            created_by=user_id,
            subject=subject[:128],
        )
        self.session.add(order)
        await self.session.commit()
        await self.session.refresh(order)

        pay_url = None
        pay_html = None
        if settings.ALIPAY_ENABLED:
            try:
                pay_url, pay_html = build_page_pay_form(
                    order_no=order.order_no,
                    amount_yuan=yuan_from_cent(order.amount_cent),
                    subject=order.subject,
                )
            except Exception as exc:  # noqa: BLE001
                logger.exception("创建支付宝支付失败")
                raise BadRequestError(f"创建支付宝支付失败：{exc}") from exc

        return self._to_order_read(order, plan=plan, pay_url=pay_url, pay_html=pay_html)

    async def get_order(
        self, organization_id: int, order_no: str, *, is_superuser: bool = False
    ) -> BillingOrderRead:
        order = await self.session.scalar(
            select(BillingOrder).where(BillingOrder.order_no == order_no)
        )
        if order is None:
            raise NotFoundError("订单不存在")
        if not is_superuser and order.organization_id != organization_id:
            raise PermissionDenied("无权查看该订单")
        plan = await self.session.get(BillingPlan, order.plan_id)
        return self._to_order_read(order, plan=plan)

    async def apply_paid(
        self,
        order: BillingOrder,
        *,
        alipay_trade_no: str | None = None,
        payment_channel: str | None = None,
        confirm_note: str | None = None,
        confirmed_by: int | None = None,
    ) -> BillingOrder:
        if order.status == "paid":
            return order
        if order.status != "pending":
            raise BadRequestError(f"订单状态不可支付：{order.status}")

        plan = await self.session.get(BillingPlan, order.plan_id)
        if plan is None:
            raise NotFoundError("套餐不存在")
        org = await self.session.get(Organization, order.organization_id)
        if org is None:
            raise NotFoundError("企业不存在")

        now = now_naive()
        delta = (
            timedelta(days=365)
            if plan.billing_period == "year"
            else timedelta(days=30)
        )
        base = org.expires_at if org.expires_at and org.expires_at > now else now
        org.expires_at = base + delta
        org.plan_code = plan.code
        org.seat_limit = plan.seat_limit
        org.billing_status = "active"

        order.status = "paid"
        order.paid_at = now
        if alipay_trade_no:
            order.alipay_trade_no = alipay_trade_no[:64]
        if payment_channel:
            order.payment_channel = payment_channel[:16]
        elif alipay_trade_no and str(alipay_trade_no).startswith("MOCK"):
            order.payment_channel = "mock"
        elif alipay_trade_no and not order.payment_channel:
            order.payment_channel = "alipay"
        if confirm_note is not None:
            note = confirm_note.strip()
            order.confirm_note = note[:255] if note else None
        if confirmed_by is not None:
            order.confirmed_by = confirmed_by
        await self.session.commit()
        await self.session.refresh(order)
        return order

    async def manual_confirm_order(
        self,
        *,
        order_no: str,
        admin_user_id: int,
        note: str | None = None,
    ) -> BillingOrderRead:
        """平台超管手动确认到账，开通企业套餐。"""
        order = await self.session.scalar(
            select(BillingOrder).where(BillingOrder.order_no == order_no)
        )
        if order is None:
            raise NotFoundError("订单不存在")
        if order.status == "paid":
            plan = await self.session.get(BillingPlan, order.plan_id)
            org = await self.session.get(Organization, order.organization_id)
            return self._to_order_read(order, plan=plan, organization=org)

        order = await self.apply_paid(
            order,
            alipay_trade_no=f"MANUAL{order.order_no}"[:64],
            payment_channel="manual",
            confirm_note=note,
            confirmed_by=admin_user_id,
        )
        plan = await self.session.get(BillingPlan, order.plan_id)
        org = await self.session.get(Organization, order.organization_id)
        return self._to_order_read(order, plan=plan, organization=org)

    async def mock_pay(self, organization_id: int, order_no: str) -> BillingOrderRead:
        """开发环境：仅确认订单已提交，不开通套餐（须后台手动确认）。"""
        if settings.APP_ENV != "dev":
            raise PermissionDenied("仅开发环境支持模拟支付")
        if settings.ALIPAY_ENABLED:
            raise BadRequestError("已启用真实支付宝，请走沙箱收银台")
        order = await self.session.scalar(
            select(BillingOrder).where(
                BillingOrder.order_no == order_no,
                BillingOrder.organization_id == organization_id,
            )
        )
        if order is None:
            raise NotFoundError("订单不存在")
        if order.status == "paid":
            plan = await self.session.get(BillingPlan, order.plan_id)
            return self._to_order_read(order, plan=plan)
        if order.status != "pending":
            raise BadRequestError(f"订单状态不可操作：{order.status}")
        # 不调用 apply_paid：套餐只在平台「订单确认」后生效
        if not order.payment_channel:
            order.payment_channel = "mock"
            await self.session.commit()
            await self.session.refresh(order)
        plan = await self.session.get(BillingPlan, order.plan_id)
        return self._to_order_read(order, plan=plan)

    async def handle_alipay_notify(self, params: dict[str, str]) -> str:
        """支付宝异步通知：只记账流水，不开通套餐。"""
        if not verify_notify(params):
            return "fail"
        trade_status = params.get("trade_status", "")
        if trade_status not in {"TRADE_SUCCESS", "TRADE_FINISHED"}:
            return "success"
        order_no = params.get("out_trade_no")
        if not order_no:
            return "fail"
        order = await self.session.scalar(
            select(BillingOrder).where(BillingOrder.order_no == order_no)
        )
        if order is None:
            logger.warning("支付宝回调订单不存在: %s", order_no)
            return "fail"
        total_amount = params.get("total_amount")
        if total_amount is not None:
            expected = yuan_from_cent(order.amount_cent)
            if total_amount != expected:
                logger.error(
                    "支付宝金额不一致 order=%s expect=%s got=%s",
                    order_no,
                    expected,
                    total_amount,
                )
                return "fail"
        await self._record_alipay_trade_no(order, params.get("trade_no"))
        return "success"

    async def confirm_alipay_order(
        self,
        *,
        organization_id: int,
        order_no: str,
        is_superuser: bool = False,
    ) -> BillingOrderRead:
        """查单仅用于核对/记录流水，不开通套餐（须后台手动确认）。"""
        order = await self.session.scalar(
            select(BillingOrder).where(BillingOrder.order_no == order_no)
        )
        if order is None:
            raise NotFoundError("订单不存在")
        if not is_superuser and order.organization_id != organization_id:
            raise PermissionDenied("无权确认该订单")
        plan = await self.session.get(BillingPlan, order.plan_id)
        if order.status == "paid":
            return self._to_order_read(order, plan=plan)

        if settings.ALIPAY_ENABLED:
            trade = await query_trade(order_no)
            if trade and trade.get("trade_status") in {
                "TRADE_SUCCESS",
                "TRADE_FINISHED",
            }:
                total_amount = trade.get("total_amount")
                amount_ok = True
                if total_amount is not None:
                    amount_ok = str(total_amount) == yuan_from_cent(order.amount_cent)
                if amount_ok:
                    await self._record_alipay_trade_no(order, trade.get("trade_no"))

        return self._to_order_read(order, plan=plan)

    async def handle_alipay_return(self, params: dict[str, str]) -> str:
        """同步回跳：查是否真的付过款；不开通套餐。"""
        order_no = (params.get("out_trade_no") or "").strip()
        front = settings.ALIPAY_FRONT_RETURN_URL.strip().rstrip("/")
        alipay_paid = False

        if order_no and verify_notify(params) and sync_return_looks_paid(params):
            order = await self.session.scalar(
                select(BillingOrder).where(BillingOrder.order_no == order_no)
            )
            if order is not None and order.status == "pending":
                total_amount = params.get("total_amount")
                amount_ok = True
                if total_amount is not None:
                    amount_ok = total_amount == yuan_from_cent(order.amount_cent)
                if amount_ok:
                    await self._record_alipay_trade_no(order, params.get("trade_no"))
                    alipay_paid = True

        if order_no and not alipay_paid:
            trade = await query_trade(order_no)
            if trade and trade.get("trade_status") in {"TRADE_SUCCESS", "TRADE_FINISHED"}:
                order = await self.session.scalar(
                    select(BillingOrder).where(BillingOrder.order_no == order_no)
                )
                if order is not None and order.status == "pending":
                    total_amount = trade.get("total_amount")
                    amount_ok = True
                    if total_amount is not None:
                        amount_ok = str(total_amount) == yuan_from_cent(order.amount_cent)
                    if amount_ok:
                        await self._record_alipay_trade_no(order, trade.get("trade_no"))
                        alipay_paid = True

        if order_no:
            flag = "1" if alipay_paid else "0"
            return f"{front}?alipay_paid={flag}&order_no={order_no}"
        return f"{front}?alipay_paid=0"

    async def assert_can_add_user(self, organization_id: int) -> None:
        org = await self.session.get(Organization, organization_id)
        if org is None:
            raise NotFoundError("企业不存在")
        await self.refresh_billing_status(org)
        if org.code == settings.BILLING_PLATFORM_ORG_CODE:
            return
        limit = org.seat_limit or settings.BILLING_TRIAL_SEAT_LIMIT
        used = await self._seat_used(organization_id)
        if used >= limit:
            raise BadRequestError(
                f"席位已满（{used}/{limit}），请升级套餐后再添加用户"
            )

    @staticmethod
    def org_login_blocked(org: Organization, *, is_platform_super_login: bool) -> str | None:
        if is_platform_super_login:
            return None
        if org.code == settings.BILLING_PLATFORM_ORG_CODE:
            return None
        if org.expires_at and org.expires_at <= now_naive():
            return "企业订阅已到期，请联系管理员在「订阅计费」续费后再登录"
        if org.billing_status == "expired":
            return "企业订阅已到期，请联系管理员在「订阅计费」续费后再登录"
        return None
