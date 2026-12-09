"""短信真实发送：支持互亿无线（推荐测试）与阿里云 Dysms。"""

from __future__ import annotations

import hashlib
import hmac
import logging
import uuid
from datetime import datetime, timezone
from urllib.parse import quote

import httpx

from app.core.config import settings
from app.core.exceptions import BadRequestError

logger = logging.getLogger("app.notify.sms")


def ihuyi_configured() -> bool:
    return bool(settings.SMS_IHUYI_API_ID.strip() and settings.SMS_IHUYI_API_KEY.strip())


def aliyun_sms_configured() -> bool:
    return bool(
        settings.SMS_ACCESS_KEY_ID.strip()
        and settings.SMS_ACCESS_KEY_SECRET.strip()
        and settings.SMS_SIGN_NAME.strip()
        and settings.SMS_TEMPLATE_CODE.strip()
    )


def sms_configured() -> bool:
    provider = (settings.SMS_PROVIDER or "auto").strip().lower()
    if provider == "ihuyi":
        return ihuyi_configured()
    if provider == "aliyun":
        return aliyun_sms_configured()
    # auto：优先互亿，其次阿里云
    return ihuyi_configured() or aliyun_sms_configured()


def _resolve_provider() -> str:
    provider = (settings.SMS_PROVIDER or "auto").strip().lower()
    if provider == "ihuyi":
        if not ihuyi_configured():
            raise BadRequestError(
                "未配置互亿无线：请在 backend/.env 填写 SMS_IHUYI_API_ID / SMS_IHUYI_API_KEY"
            )
        return "ihuyi"
    if provider == "aliyun":
        if not aliyun_sms_configured():
            raise BadRequestError(
                "未配置阿里云短信：请填写 SMS_ACCESS_KEY_ID / SECRET / SIGN_NAME / TEMPLATE_CODE"
            )
        return "aliyun"
    if ihuyi_configured():
        return "ihuyi"
    if aliyun_sms_configured():
        return "aliyun"
    raise BadRequestError(
        "未配置短信通道：请填写互亿无线 SMS_IHUYI_API_ID/API_KEY，或阿里云短信参数"
    )


async def send_sms_code(*, phone: str, code: str) -> None:
    phone = phone.strip()
    provider = _resolve_provider()
    if provider == "ihuyi":
        await _send_ihuyi(phone=phone, code=code)
    else:
        await _send_aliyun(phone=phone, code=code)


async def _send_ihuyi(*, phone: str, code: str) -> None:
    """互亿无线验证码短信。调试可用默认模板 templateid=1。"""
    api_id = settings.SMS_IHUYI_API_ID.strip()
    api_key = settings.SMS_IHUYI_API_KEY.strip()
    template_id = (settings.SMS_IHUYI_TEMPLATE_ID or "1").strip() or "1"
    # 模板变量方式：content 只传验证码；默认模板文案为
    # 「您的验证码是：【变量】。请不要把验证码泄露给其他人。」
    payload = {
        "account": api_id,
        "password": api_key,
        "mobile": phone,
        "content": code,
        "templateid": template_id,
        "format": "json",
    }
    url = "https://api.ihuyi.com/sms/Submit.json"
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                url,
                data=payload,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            data = resp.json()
    except Exception as exc:  # noqa: BLE001
        logger.exception("互亿短信请求失败 phone=%s", phone)
        raise BadRequestError(f"短信发送失败：{exc}") from exc

    # 互亿成功码为 2
    code_resp = data.get("code")
    if str(code_resp) != "2":
        msg = data.get("msg") or data.get("message") or str(data)
        logger.error("互亿短信被拒 phone=%s resp=%s", phone, data)
        raise BadRequestError(f"短信发送失败：{msg}")

    logger.info("互亿短信已发送 phone=%s smsid=%s", phone, data.get("smsid"))


def _percent_encode(value: str) -> str:
    return quote(value, safe="~")


def _sign(params: dict[str, str], secret: str) -> str:
    sorted_items = sorted(params.items())
    canonical = "&".join(
        f"{_percent_encode(k)}={_percent_encode(v)}" for k, v in sorted_items
    )
    string_to_sign = f"GET&{_percent_encode('/')}&{_percent_encode(canonical)}"
    key = (secret + "&").encode("utf-8")
    digest = hmac.new(key, string_to_sign.encode("utf-8"), hashlib.sha1).digest()
    import base64

    return base64.b64encode(digest).decode("utf-8")


async def _send_aliyun(*, phone: str, code: str) -> None:
    template_param = settings.SMS_TEMPLATE_PARAM.strip()
    if not template_param:
        template_param = f'{{"code":"{code}"}}'
    else:
        template_param = template_param.replace("{code}", code)

    access_key_id = settings.SMS_ACCESS_KEY_ID.strip()
    access_key_secret = settings.SMS_ACCESS_KEY_SECRET.strip()
    params: dict[str, str] = {
        "AccessKeyId": access_key_id,
        "Action": "SendSms",
        "Format": "JSON",
        "PhoneNumbers": phone,
        "RegionId": settings.SMS_REGION_ID.strip() or "cn-hangzhou",
        "SignName": settings.SMS_SIGN_NAME.strip(),
        "SignatureMethod": "HMAC-SHA1",
        "SignatureNonce": uuid.uuid4().hex,
        "SignatureVersion": "1.0",
        "TemplateCode": settings.SMS_TEMPLATE_CODE.strip(),
        "TemplateParam": template_param,
        "Timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "Version": "2017-05-25",
    }
    params["Signature"] = _sign(params, access_key_secret)

    url = "https://dysmsapi.aliyuncs.com/"
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(url, params=params)
            data = resp.json()
    except Exception as exc:  # noqa: BLE001
        logger.exception("阿里云短信请求失败 phone=%s", phone)
        raise BadRequestError(f"短信发送失败：{exc}") from exc

    code_resp = str(data.get("Code", "")).upper()
    if code_resp != "OK":
        message = data.get("Message") or data.get("Code") or "未知错误"
        logger.error("阿里云短信被拒 phone=%s resp=%s", phone, data)
        hint = _hint_for_aliyun_code(code_resp, str(message))
        raise BadRequestError(f"短信发送失败：{message}{hint}")

    logger.info("阿里云短信已发送 phone=%s biz=%s", phone, data.get("BizId"))


def _hint_for_aliyun_code(code: str, message: str) -> str:
    text = f"{code} {message}".lower()
    if "invalidaccesskey" in text or "signaturedoesnotmatch" in text:
        return "（AccessKey 不对：检查 SMS_ACCESS_KEY_ID / SMS_ACCESS_KEY_SECRET）"
    if "invalidsignname" in text or ("sms.invalid" in text and "sign" in text):
        return "（签名未通过或名称不一致：SMS_SIGN_NAME 必须与控制台审核通过的签名完全一致）"
    if "invalidtemplate" in text or "template" in text:
        return "（模板未通过或 Code 不对：检查 SMS_TEMPLATE_CODE，变量名默认 code）"
    if "mobile_number_illegal" in text or "invalidphone" in text:
        return "（手机号格式不对）"
    if "business_limit" in text or "dayu.limit" in text or "frequency" in text:
        return "（触发流控：请稍后再试）"
    if "isv.amount" in text or "balance" in text or "insufficient" in text:
        return "（账户余额不足：请到短信服务控制台充值）"
    if "product_un_subscriptions" in text or "未开通" in message:
        return "（未开通短信服务：请先开通阿里云短信服务）"
    if "nopermission" in text or "not authorized" in text:
        return "（RAM 未授权：给 AccessKey 对应用户添加 AliyunDysmsFullAccess）"
    return ""
