"""SMTP 真实发信（支持阿里云邮件推送 / QQ 等）。"""

from __future__ import annotations

import logging
from email.message import EmailMessage
from email.utils import formataddr

import aiosmtplib

from app.core.config import settings
from app.core.exceptions import BadRequestError

logger = logging.getLogger("app.notify.email")


def smtp_configured() -> bool:
    return bool(
        settings.SMTP_HOST.strip()
        and settings.SMTP_USER.strip()
        and settings.SMTP_PASSWORD.strip()
        and settings.SMTP_FROM.strip()
    )


def _smtp_kwargs() -> dict:
    """按端口选择加密方式：465=隐式 SSL；80/25/587=可 STARTTLS。"""
    port = int(settings.SMTP_PORT)
    use_ssl = bool(settings.SMTP_USE_SSL) or port == 465
    use_starttls = bool(settings.SMTP_USE_TLS) and not use_ssl
    # 阿里云常用 80/25 + STARTTLS；587 默认 STARTTLS
    if port in {25, 80, 587} and not settings.SMTP_USE_SSL:
        use_ssl = False
        use_starttls = True if port in {80, 587} or settings.SMTP_USE_TLS else use_starttls
    return {
        "hostname": settings.SMTP_HOST.strip(),
        "port": port,
        "username": settings.SMTP_USER.strip(),
        "password": settings.SMTP_PASSWORD.strip(),
        "start_tls": use_starttls,
        "use_tls": use_ssl,
        "timeout": 30,
    }


def _fallback_attempts(primary: dict) -> list[dict]:
    """主端口失败时按服务商常见备选再试。"""
    attempts = [primary]
    host = primary["hostname"].lower()
    port = int(primary["port"])
    if "aliyun" in host or "smtpdm" in host:
        # 阿里云：465 SSL ↔ 80 STARTTLS
        if port == 465:
            attempts.append(
                {**primary, "port": 80, "start_tls": True, "use_tls": False}
            )
        elif port in {80, 25}:
            attempts.append(
                {**primary, "port": 465, "start_tls": False, "use_tls": True}
            )
        return attempts
    if port == 465:
        attempts.append({**primary, "port": 587, "start_tls": True, "use_tls": False})
    elif port == 587:
        attempts.append({**primary, "port": 465, "start_tls": False, "use_tls": True})
    return attempts


async def send_email(
    *, to: str, subject: str, text_body: str, html_body: str | None = None
) -> None:
    if not smtp_configured():
        raise BadRequestError(
            "未配置邮件通道：请在 backend/.env 填写 SMTP_HOST / SMTP_USER / SMTP_PASSWORD / SMTP_FROM"
        )

    smtp_user = settings.SMTP_USER.strip()
    smtp_from = settings.SMTP_FROM.strip()
    # 阿里云：SMTP_USER/SMTP_FROM 须为「SMTP设置」里的发信地址（常为 *.directmailcustomer.com），
    # 不一定等于控制台列表里展示的业务邮箱。
    if "aliyun" in settings.SMTP_HOST.lower() or "smtpdm" in settings.SMTP_HOST.lower():
        if smtp_user.lower() != smtp_from.lower():
            raise BadRequestError(
                "阿里云邮件推送要求 SMTP_USER 与 SMTP_FROM 一致，"
                "请填写「SMTP设置」弹窗中的 SMTP 发信地址（不是列表里的展示邮箱）"
            )

    message = EmailMessage()
    display = (settings.SMTP_FROM_NAME or "").strip() or settings.APP_NAME.strip()
    message["From"] = formataddr((display, smtp_from))
    message["To"] = to.strip()
    message["Subject"] = subject
    message.set_content(text_body)
    if html_body:
        message.add_alternative(html_body, subtype="html")

    attempts = _fallback_attempts(_smtp_kwargs())
    errors: list[str] = []
    last_exc: Exception | None = None
    for attempt in attempts:
        try:
            await aiosmtplib.send(message, **attempt)
            logger.info(
                "SMTP 已发送 to=%s subject=%s via %s:%s",
                to,
                subject,
                attempt["hostname"],
                attempt["port"],
            )
            return
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            errors.append(f"{attempt['port']}: {exc}")
            logger.warning("SMTP 尝试失败 port=%s err=%s", attempt["port"], exc)

    logger.exception("SMTP 发送失败 to=%s", to)
    joined = " | ".join(errors) if errors else str(last_exc)
    hint = ""
    if "535" in joined or "Authentication" in joined:
        hint = (
            "（535=SMTP 账号或密码错误：请到阿里云邮件推送→发信地址→设置SMTP密码，"
            "把新密码原样写入 .env 的 SMTP_PASSWORD，等待 2～10 分钟后重启后端。"
            "SMTP_USER/SMTP_FROM 必须与控制台发信地址完全一致）"
        )
    raise BadRequestError("邮件发送失败：" + joined + hint) from last_exc


async def send_password_reset_email(*, to: str, code: str, minutes: int = 10) -> None:
    # 主题用短中文名，避免部分邮箱对超长/乱码 APP_NAME 展示异常
    app = "智企协同"
    subject = f"【{app}】密码重置验证码"
    text_body = (
        f"您正在重置「{app}」的登录密码。\n\n"
        f"验证码：{code}\n"
        f"有效期：{minutes} 分钟\n\n"
        "如非本人操作，请忽略本邮件。"
    )
    html_body = (
        f"<p>您正在重置「{app}」的登录密码。</p>"
        f"<p style='font-size:22px;font-weight:700;letter-spacing:4px'>{code}</p>"
        f"<p>有效期 {minutes} 分钟。如非本人操作，请忽略本邮件。</p>"
    )
    await send_email(to=to, subject=subject, text_body=text_body, html_body=html_body)
