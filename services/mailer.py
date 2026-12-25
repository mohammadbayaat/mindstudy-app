"""Outbound mail for the password-reset flow.

Two modes:
* SMTP configured  -> the reset link is emailed to the user.
* SMTP missing     -> the link is logged instead, so the app keeps working on a
  host without mail credentials and the owner can still help a locked-out user.

Nothing here ever raises: a failed mail must not turn "forgot password" into a
500 page, because that would also leak whether the address exists.
"""

import logging
import smtplib
from email.message import EmailMessage

from config import settings

logger = logging.getLogger("mindstudy")


def email_configured() -> bool:
    return bool(settings.smtp_host and (settings.smtp_from or settings.smtp_user))


def build_reset_link(base_url: str, token: str) -> str:
    base = (settings.public_base_url or base_url).strip().rstrip("/")
    return f"{base}/reset-password?token={token}"


def reset_message(link: str, minutes: int) -> str:
    return (
        "سلام،\n\n"
        "برای تعیین رمز جدید روی MindStudy این لینک را باز کنید:\n\n"
        f"{link}\n\n"
        f"این لینک {minutes} دقیقه اعتبار دارد و فقط یک بار کار می‌کند.\n"
        "اگر شما این درخواست را نداده‌اید، این ایمیل را نادیده بگیرید؛ رمز فعلی شما تغییر نمی‌کند.\n"
    )


def send_email(to_address: str, subject: str, body: str) -> bool:
    if not email_configured():
        return False

    sender = settings.smtp_from or settings.smtp_user
    message = EmailMessage()
    message["From"] = sender
    message["To"] = to_address
    message["Subject"] = subject
    message.set_content(body)

    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
            if settings.smtp_starttls:
                smtp.starttls()
            if settings.smtp_user:
                smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(message)
        logger.info("password reset email sent to %s", to_address)
        return True
    except Exception as exc:  # noqa: BLE001 - mail must never break the request
        logger.error("sending mail to %s failed: %s", to_address, exc.__class__.__name__)
        return False
