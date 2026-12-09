from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from sqlalchemy import select

from app.api.deps import (
    CurrentUser,
    CurrentUserDep,
    DBDep,
    SuperuserDep,
    require_permissions,
)
from app.billing.alipay import build_page_pay_form, yuan_from_cent
from app.core.config import settings
from app.core.exceptions import BadRequestError, NotFoundError, PermissionDenied
from app.models.billing import BillingOrder
from app.schemas.billing import (
    BillingOrderRead,
    BillingPlanRead,
    CreateOrderRequest,
    ManualConfirmRequest,
    SubscriptionRead,
)
from app.schemas.common import Page, PageParams, page_params
from app.services.billing import BillingService

router = APIRouter(prefix="/billing", tags=["订阅计费"])

ManageBilling = Annotated[CurrentUser, Depends(require_permissions("system:config"))]


@router.get("/plans", response_model=list[BillingPlanRead], summary="可购套餐")
async def list_plans(_current: CurrentUserDep, db: DBDep) -> list[BillingPlanRead]:
    return await BillingService(db).list_plans()


@router.get("/subscription", response_model=SubscriptionRead, summary="当前企业订阅")
async def get_subscription(current: ManageBilling, db: DBDep) -> SubscriptionRead:
    return await BillingService(db).get_subscription(current.organization_id)


@router.post(
    "/orders",
    response_model=BillingOrderRead,
    status_code=status.HTTP_201_CREATED,
    summary="创建套餐订单",
)
async def create_order(
    payload: CreateOrderRequest, current: ManageBilling, db: DBDep
) -> BillingOrderRead:
    return await BillingService(db).create_order(
        organization_id=current.organization_id,
        user_id=current.id,
        payload=payload,
    )


@router.get(
    "/orders/{order_no}",
    response_model=BillingOrderRead,
    summary="查询订单",
)
async def get_order(
    order_no: str, current: ManageBilling, db: DBDep
) -> BillingOrderRead:
    return await BillingService(db).get_order(
        current.organization_id, order_no, is_superuser=current.is_superuser
    )


@router.post(
    "/orders/{order_no}/mock-pay",
    response_model=BillingOrderRead,
    summary="开发环境标记已下单（不开通套餐）",
)
async def mock_pay(
    order_no: str, current: ManageBilling, db: DBDep
) -> BillingOrderRead:
    return await BillingService(db).mock_pay(current.organization_id, order_no)


@router.get(
    "/orders/{order_no}/pay-page",
    response_class=HTMLResponse,
    summary="支付宝跳转页",
)
async def pay_page(
    order_no: str, current: ManageBilling, db: DBDep
) -> HTMLResponse:
    row = await db.scalar(select(BillingOrder).where(BillingOrder.order_no == order_no))
    if row is None:
        raise NotFoundError("订单不存在")
    if not current.is_superuser and row.organization_id != current.organization_id:
        raise PermissionDenied("无权支付该订单")
    if row.status != "pending":
        raise BadRequestError("订单已处理")
    if not settings.ALIPAY_ENABLED:
        raise BadRequestError("未启用支付宝，请使用模拟支付")
    _, html = build_page_pay_form(
        order_no=row.order_no,
        amount_yuan=yuan_from_cent(row.amount_cent),
        subject=row.subject,
    )
    return HTMLResponse(html)


@router.post(
    "/orders/{order_no}/confirm-pay",
    response_model=BillingOrderRead,
    summary="查单核对（不开通，须后台确认）",
)
async def confirm_pay(
    order_no: str, current: ManageBilling, db: DBDep
) -> BillingOrderRead:
    return await BillingService(db).confirm_alipay_order(
        organization_id=current.organization_id,
        order_no=order_no,
        is_superuser=current.is_superuser,
    )


@router.get(
    "/admin/orders",
    response_model=Page[BillingOrderRead],
    summary="平台订单列表（待确认到账）",
)
async def admin_list_orders(
    _current: SuperuserDep,
    db: DBDep,
    page: Annotated[PageParams, Depends(page_params)],
    status_filter: Annotated[
        str | None,
        Query(alias="status", description="pending / paid / closed，空=全部"),
    ] = None,
    pay_status: Annotated[
        str | None,
        Query(
            description="unpaid / awaiting_confirm / activated；优先于 status"
        ),
    ] = None,
    keyword: Annotated[
        str | None, Query(description="订单号 / 企业名 / 企业编码")
    ] = None,
) -> Page[BillingOrderRead]:
    return await BillingService(db).list_orders_admin(
        page=page,
        status=status_filter,
        pay_status=pay_status,
        keyword=keyword,
    )


@router.post(
    "/admin/orders/{order_no}/confirm",
    response_model=BillingOrderRead,
    summary="平台手动确认到账并开通套餐",
)
async def admin_confirm_order(
    order_no: str,
    current: SuperuserDep,
    db: DBDep,
    payload: ManualConfirmRequest | None = None,
) -> BillingOrderRead:
    body = payload or ManualConfirmRequest()
    return await BillingService(db).manual_confirm_order(
        order_no=order_no,
        admin_user_id=current.id,
        note=body.note,
    )


@router.post("/alipay/notify", summary="支付宝异步通知")
async def alipay_notify(request: Request, db: DBDep) -> PlainTextResponse:
    form = await request.form()
    params = {str(k): str(v) for k, v in form.items()}
    result = await BillingService(db).handle_alipay_notify(params)
    return PlainTextResponse(result)


@router.get("/alipay/return", summary="支付宝同步回跳")
async def alipay_return(request: Request, db: DBDep) -> RedirectResponse:
    # 同步回跳在浏览器侧可达本机；本地异步 notify 通常收不到，这里负责落库再跳前端
    params = {str(k): str(v) for k, v in request.query_params.items()}
    redirect_to = await BillingService(db).handle_alipay_return(params)
    return RedirectResponse(url=redirect_to)
