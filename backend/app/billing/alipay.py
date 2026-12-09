"""支付宝电脑网站支付（沙箱）—— RSA2 签名 / 验签。"""

from __future__ import annotations

import base64
import json
import logging
import re
from datetime import datetime
from typing import Any

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey, RSAPublicKey

from app.core.config import settings

logger = logging.getLogger("app.billing.alipay")


def _strip_quotes(text: str) -> str:
    text = text.strip()
    if (text.startswith('"') and text.endswith('"')) or (
        text.startswith("'") and text.endswith("'")
    ):
        return text[1:-1].strip()
    return text


def _normalize_key(raw: str, *, private: bool) -> bytes:
    text = _strip_quotes(raw or "")
    if not text:
        raise ValueError("支付宝密钥为空")
    text = text.replace("\\n", "\n").replace("\r", "").strip()
    if "BEGIN" in text:
        return text.encode("utf-8")

    body = re.sub(r"\s+", "", text)
    # PKCS#8 私钥常见以 MIIEv / MIIEuw 等开头；PKCS#1 多为 MIIEp / MIIEo
    if private:
        pkcs8 = body.startswith(("MIIEv", "MIIEu", "MIIEw", "MIIF"))
        header = (
            "-----BEGIN PRIVATE KEY-----\n"
            if pkcs8
            else "-----BEGIN RSA PRIVATE KEY-----\n"
        )
        footer = (
            "\n-----END PRIVATE KEY-----"
            if pkcs8
            else "\n-----END RSA PRIVATE KEY-----"
        )
    else:
        header = "-----BEGIN PUBLIC KEY-----\n"
        footer = "\n-----END PUBLIC KEY-----"
    lines = [body[i : i + 64] for i in range(0, len(body), 64)]
    return (header + "\n".join(lines) + footer).encode("utf-8")


def _load_private_key(raw: str) -> RSAPrivateKey:
    data = _normalize_key(raw, private=True)
    try:
        key = serialization.load_pem_private_key(data, password=None)
    except Exception as first_exc:
        # 头写错时互换 PKCS#8 / PKCS#1 再试一次
        body = re.sub(r"\s+", "", _strip_quotes(raw).replace("\\n", "\n"))
        lines = [body[i : i + 64] for i in range(0, len(body), 64)]
        wrapped = "\n".join(lines)
        candidates = [
            f"-----BEGIN PRIVATE KEY-----\n{wrapped}\n-----END PRIVATE KEY-----",
            f"-----BEGIN RSA PRIVATE KEY-----\n{wrapped}\n-----END RSA PRIVATE KEY-----",
        ]
        key = None
        last_exc: Exception = first_exc
        for pem in candidates:
            try:
                key = serialization.load_pem_private_key(pem.encode("utf-8"), password=None)
                break
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
        if key is None:
            raise ValueError("无法解析商户私钥，请确认是 RSA2 应用私钥") from last_exc
    if not isinstance(key, RSAPrivateKey):
        raise ValueError("商户私钥不是 RSA 私钥")
    return key


def _load_public_key(raw: str) -> RSAPublicKey:
    data = _normalize_key(raw, private=False)
    key = serialization.load_pem_public_key(data)
    if not isinstance(key, RSAPublicKey):
        raise ValueError("支付宝公钥不是 RSA 公钥")
    return key


def _sign(content: str, private_key_pem: str) -> str:
    private_key = _load_private_key(private_key_pem)
    signature = private_key.sign(
        content.encode("utf-8"),
        padding.PKCS1v15(),
        hashes.SHA256(),
    )
    return base64.b64encode(signature).decode("utf-8")


def _sign_content(params: dict[str, str]) -> str:
    """待签名字符串：按 key 排序，排除空值与 sign。请求签名需包含 sign_type。"""
    items = [
        (key, value)
        for key, value in params.items()
        if key != "sign" and value is not None and value != ""
    ]
    items.sort(key=lambda item: item[0])
    return "&".join(f"{key}={value}" for key, value in items)


def verify_notify(params: dict[str, str]) -> bool:
    """验签支付宝异步/同步通知（通知验签要排除 sign、sign_type）。"""
    if not settings.ALIPAY_PUBLIC_KEY:
        logger.warning("未配置 ALIPAY_PUBLIC_KEY，拒绝验签")
        return False
    sign = params.get("sign")
    sign_type = params.get("sign_type", "RSA2")
    if not sign or sign_type.upper() != "RSA2":
        return False
    unsigned = {
        key: value
        for key, value in params.items()
        if key not in {"sign", "sign_type"} and value is not None and value != ""
    }
    content = "&".join(f"{k}={unsigned[k]}" for k in sorted(unsigned.keys()))
    try:
        public_key = _load_public_key(settings.ALIPAY_PUBLIC_KEY)
        public_key.verify(
            base64.b64decode(sign),
            content.encode("utf-8"),
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
        return True
    except Exception:
        logger.exception("支付宝验签失败")
        return False


def build_page_pay_form(
    *,
    order_no: str,
    amount_yuan: str,
    subject: str,
) -> tuple[str, str]:
    """返回 (unused_pay_url, auto_submit_html)。只应使用 POST 表单跳转，勿用 GET。"""
    if not settings.ALIPAY_ENABLED:
        raise RuntimeError("支付宝未启用")
    if not settings.ALIPAY_APP_ID or not settings.ALIPAY_MERCHANT_PRIVATE_KEY:
        raise RuntimeError("缺少 ALIPAY_APP_ID 或商户私钥")

    # 预热加载私钥，配置错误时尽早失败
    _load_private_key(settings.ALIPAY_MERCHANT_PRIVATE_KEY)

    biz_content = {
        "out_trade_no": order_no,
        "product_code": "FAST_INSTANT_TRADE_PAY",
        "total_amount": amount_yuan,
        "subject": subject[:256],
    }
    params: dict[str, str] = {
        "app_id": settings.ALIPAY_APP_ID.strip(),
        "method": "alipay.trade.page.pay",
        "format": "JSON",
        "charset": "utf-8",
        "sign_type": "RSA2",
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "version": "1.0",
        "notify_url": settings.ALIPAY_NOTIFY_URL.strip(),
        "return_url": settings.ALIPAY_RETURN_URL.strip(),
        "biz_content": json.dumps(biz_content, ensure_ascii=False, separators=(",", ":")),
    }
    content = _sign_content(params)
    params["sign"] = _sign(content, settings.ALIPAY_MERCHANT_PRIVATE_KEY)
    logger.info("alipay page.pay unsigned_keys=%s", sorted(k for k in params if k != "sign"))

    # 支付宝 page 类接口要求 charset 必须出现在 form action 的查询串里，
    # 仅放在表单 body 会被忽略，并直接报 invalid-signature（你看到的那句提示）。
    gateway = settings.ALIPAY_GATEWAY.strip().rstrip("?")
    sep = "&" if "?" in gateway else "?"
    form_action = f"{gateway}{sep}charset=utf-8"
    inputs = "\n".join(
        f'<input type="hidden" name="{_html_escape(k)}" value="{_html_escape(v)}" />'
        for k, v in params.items()
    )
    html = (
        "<!DOCTYPE html><html><head><meta charset=\"utf-8\">"
        "<title>正在跳转支付宝</title></head><body>"
        f'<form id="alipaysubmit" name="alipaysubmit" action="{_html_escape(form_action)}" '
        'method="POST" accept-charset="UTF-8" '
        "onsubmit=\"document.charset='UTF-8';\">"
        f"{inputs}"
        "</form>"
        "<script>document.forms['alipaysubmit'].submit();</script>"
        "</body></html>"
    )
    # 不再提供 GET pay_url：GET 跳转极易触发 invalid-signature / charset 报错
    return "", html


def _html_escape(value: str) -> str:
    return (
        value.replace("&", "&amp;")
        .replace('"', "&quot;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def yuan_from_cent(cent: int) -> str:
    return f"{cent / 100:.2f}"


def _gateway_with_charset() -> str:
    gateway = settings.ALIPAY_GATEWAY.strip().rstrip("?")
    sep = "&" if "?" in gateway else "?"
    return f"{gateway}{sep}charset=utf-8"


def _common_params(method: str, biz_content: dict[str, Any]) -> dict[str, str]:
    return {
        "app_id": settings.ALIPAY_APP_ID.strip(),
        "method": method,
        "format": "JSON",
        "charset": "utf-8",
        "sign_type": "RSA2",
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "version": "1.0",
        "biz_content": json.dumps(biz_content, ensure_ascii=False, separators=(",", ":")),
    }


async def query_trade(out_trade_no: str) -> dict[str, Any] | None:
    """主动查单 alipay.trade.query；本地收不到异步通知时用来确认支付结果。"""
    if not settings.ALIPAY_ENABLED:
        return None
    if not settings.ALIPAY_APP_ID or not settings.ALIPAY_MERCHANT_PRIVATE_KEY:
        return None

    params = _common_params(
        "alipay.trade.query",
        {"out_trade_no": out_trade_no},
    )
    params["sign"] = _sign(_sign_content(params), settings.ALIPAY_MERCHANT_PRIVATE_KEY)
    url = _gateway_with_charset()
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(
                url,
                data=params,
                headers={"Content-Type": "application/x-www-form-urlencoded;charset=utf-8"},
            )
            response.raise_for_status()
            payload = response.json()
    except Exception:
        logger.exception("支付宝查单请求失败 order=%s", out_trade_no)
        return None

    result = payload.get("alipay_trade_query_response") or {}
    if result.get("code") != "10000":
        logger.warning(
            "支付宝查单未成功 order=%s code=%s sub=%s msg=%s",
            out_trade_no,
            result.get("code"),
            result.get("sub_code"),
            result.get("sub_msg") or result.get("msg"),
        )
        return None
    return result


def sync_return_looks_paid(params: dict[str, str]) -> bool:
    """同步回跳：有商户单号 + 支付宝交易号，通常表示收银台已支付成功。"""
    return bool(params.get("out_trade_no") and params.get("trade_no"))
