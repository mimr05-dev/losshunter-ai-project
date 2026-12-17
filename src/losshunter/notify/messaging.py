import json
import logging
from datetime import datetime

import httpx

from losshunter.config import settings

logger = logging.getLogger("losshunter.messaging")

TELEGRAM_LIMIT = 4000


def send_telegram(text: str) -> dict:
    # Posts a message through the Telegram Bot API, or saves it to the outbox when not configured
    if not (settings.telegram_bot_token and settings.telegram_chat_id):
        _outbox("telegram", {"text": text})
        return {"status": "outbox", "detail": "Telegram not configured"}
    url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
    try:
        response = httpx.post(url, json={"chat_id": settings.telegram_chat_id, "text": text[:TELEGRAM_LIMIT],
                                         "disable_web_page_preview": True}, timeout=15)
        response.raise_for_status()
        return {"status": "sent", "detail": "telegram"}
    except httpx.HTTPError as exc:
        logger.error("Telegram send failed: %s", type(exc).__name__)
        _outbox("telegram", {"text": text, "error": type(exc).__name__})
        return {"status": "failed", "detail": type(exc).__name__}


def send_webhook(payload: dict) -> dict:
    # Posts a JSON payload to the configured webhook URL
    if not settings.webhook_url:
        return {"status": "skipped", "detail": "Webhook not configured"}
    try:
        response = httpx.post(settings.webhook_url, json=payload, timeout=15)
        response.raise_for_status()
        return {"status": "sent", "detail": "webhook"}
    except httpx.HTTPError as exc:
        logger.error("Webhook failed: %s", type(exc).__name__)
        return {"status": "failed", "detail": type(exc).__name__}


def _outbox(channel: str, payload: dict) -> None:
    folder = settings.outbox_dir
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{datetime.now():%Y%m%d-%H%M%S-%f}-{channel}.json"
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
