from email.message import EmailMessage
import aiosmtplib

from app.core.config import settings


def is_email_configured() -> bool:
    return bool(settings.SMTP_HOST and settings.SMTP_USER and settings.SMTP_PASSWORD)


def get_email_health() -> dict:
    if not is_email_configured():
        return {
            "status": "unconfigured",
            "detail": "SMTP_HOST, SMTP_USER, or SMTP_PASSWORD not set in .env",
        }
    return {
        "status": "configured",
        "host": settings.SMTP_HOST,
        "user": settings.SMTP_USER,
    }


async def send_email(to_email: str, subject: str, body: str) -> dict:
    if not is_email_configured():
        raise RuntimeError(
            "Email SMTP is not configured. Set SMTP_HOST, SMTP_USER, and SMTP_PASSWORD in .env."
        )

    msg = EmailMessage()
    msg["From"] = settings.SMTP_FROM_EMAIL or settings.SMTP_USER
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)

    await aiosmtplib.send(
        msg,
        hostname=settings.SMTP_HOST,
        port=settings.SMTP_PORT,
        username=settings.SMTP_USER,
        password=settings.SMTP_PASSWORD,
        start_tls=True,
    )
    return {"sent": True, "to": to_email, "subject": subject}
