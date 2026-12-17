import logging
import re
import smtplib
import ssl
from datetime import datetime
from email.message import EmailMessage

from losshunter.config import settings

logger = logging.getLogger("losshunter.email")


def _outbox(message: EmailMessage) -> str:
    # Saves the email as a .eml file when no SMTP server is configured
    folder = settings.outbox_dir
    folder.mkdir(parents=True, exist_ok=True)
    safe_subject = re.sub(r"[^A-Za-z0-9]+", "-", message["Subject"] or "email")[:50].strip("-")
    path = folder / f"{datetime.now():%Y%m%d-%H%M%S-%f}-{safe_subject}.eml"
    path.write_bytes(bytes(message))
    return str(path)


def send_email(to: list[str] | str, subject: str, text: str, html: str | None = None) -> dict:
    # Sends one email by SMTP, or writes it to data/outbox when SMTP is not set up
    recipients = [to] if isinstance(to, str) else list(to)
    if not recipients:
        return {"status": "skipped", "detail": "no recipients"}
    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = ", ".join(recipients)
    message["Subject"] = subject
    message.set_content(text)
    if html:
        message.add_alternative(html, subtype="html")

    if not settings.smtp_host:
        path = _outbox(message)
        logger.info("SMTP not configured; email saved to %s", path)
        return {"status": "outbox", "detail": path}
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as server:
            if settings.smtp_starttls:
                server.starttls(context=ssl.create_default_context())
            if settings.smtp_user:
                server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(message)
        return {"status": "sent", "detail": f"{len(recipients)} recipient(s)"}
    except (smtplib.SMTPException, OSError) as exc:
        logger.error("Email to %s failed: %s", recipients, exc)
        path = _outbox(message)
        return {"status": "failed", "detail": f"{type(exc).__name__}; saved to {path}"}
