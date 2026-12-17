import logging
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from losshunter.config import settings
from losshunter.factory import load_factory
from losshunter.models import Alert, Loss
from losshunter.notify.email import send_email
from losshunter.notify.messaging import send_telegram, send_webhook

logger = logging.getLogger("losshunter.alerts")

LOSS_LABELS = {"downtime": "Downtime", "slow_running": "Slow running", "scrap": "Scrap",
               "idle_energy": "Idle energy"}


def alert_text(loss: Loss) -> str:
    # The urgent alert message: what happened, what it cost and where to act
    factory = load_factory()
    reason = factory.alarm_codes.get(loss.reason_code or "", loss.reason_code or "not recorded")
    lines = [
        f"URGENT LOSS - {factory.company.name}",
        f"{loss.machine_code} on line {loss.line_code}, shift {loss.shift_code or '-'} {loss.shift_date:%d %b %Y}",
        f"{LOSS_LABELS.get(loss.loss_type, loss.loss_type)}: RM{loss.rm:,.2f} "
        f"({loss.minutes:.0f} min, {loss.lost_parts:,.0f} parts lost)",
        f"Main reason: {loss.reason_code or '-'} {reason}",
        "Why this alert: " + "; ".join(loss.urgent_reasons or []),
    ]
    if loss.cause_code:
        lines.append(f"Likely cause: {loss.cause_code} ({loss.confidence} confidence)")
    lines.append(f"Review and decide: {settings.frontend_url.rstrip('/')}/losses/{loss.id}")
    return "\n".join(lines)


def send_alert(db: Session, loss: Loss) -> Alert | None:
    # Sends one urgent alert by Telegram, email and webhook, once per loss
    if db.scalar(select(Alert).where(Alert.loss_id == loss.id)):
        return None
    factory = load_factory()
    text = alert_text(loss)
    channels = {
        "telegram": send_telegram(text),
        "email": send_email(factory.reports.email_recipients,
                            f"URGENT: RM{loss.rm:,.0f} loss on {loss.machine_code}", text),
        "webhook": send_webhook({"type": "urgent_loss", "loss_id": loss.id, "machine": loss.machine_code,
                                 "line": loss.line_code, "loss_type": loss.loss_type, "rm": loss.rm,
                                 "reasons": loss.urgent_reasons, "text": text}),
    }
    alert = Alert(loss_id=loss.id, message=text, channels=channels)
    db.add(alert)
    db.commit()
    logger.info("Urgent alert sent for loss %s: %s", loss.id, {k: v["status"] for k, v in channels.items()})
    return alert


def send_pending_alerts(db: Session, since: date | None = None) -> list[Alert]:
    # Sends every urgent loss that has no alert yet
    query = select(Loss).where(Loss.severity == "urgent").outerjoin(Alert, Alert.loss_id == Loss.id) \
        .where(Alert.id.is_(None)).order_by(Loss.shift_date)
    if since:
        query = query.where(Loss.shift_date >= since)
    sent = []
    for loss in db.scalars(query).all():
        alert = send_alert(db, loss)
        if alert:
            sent.append(alert)
    return sent
