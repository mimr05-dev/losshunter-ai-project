import logging
import signal
import threading
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select

from losshunter.ai.cause_finder import analyse_pending
from losshunter.config import settings
from losshunter.db import SessionLocal, create_tables
from losshunter.detect import run_detection
from losshunter.factory import WEEKDAYS, FactoryNotConfigured, load_factory
from losshunter.models import Report
from losshunter.notify.alerts import send_pending_alerts
from losshunter.reports import build_monthly, build_weekly, deliver_report

logger = logging.getLogger("losshunter.worker")
stop_event = threading.Event()


def run_cycle(now: datetime | None = None) -> dict:
    # One pass: detect new losses, explain them, send urgent alerts, and send scheduled reports
    factory = load_factory()
    now = now or datetime.now(ZoneInfo(factory.company.timezone))
    today = now.date()
    summary: dict = {}
    with SessionLocal() as db:
        summary["detect"] = run_detection(db, today - timedelta(days=1), today)
        summary["analysed"] = len(analyse_pending(db, limit=20))
        summary["alerts"] = len(send_pending_alerts(db, since=today - timedelta(days=2)))

        monthly = factory.reports.monthly
        if monthly.enabled and today.day == monthly.day_of_month and now.hour >= monthly.hour:
            last_month_end = today.replace(day=1) - timedelta(days=1)
            start = last_month_end.replace(day=1)
            if not _already_sent(db, "monthly", start):
                report = build_monthly(db, start.year, start.month)
                summary["monthly"] = deliver_report(db, report)

        weekly = factory.reports.weekly
        if weekly.enabled and WEEKDAYS[today.weekday()] == weekly.weekday and now.hour >= weekly.hour:
            start = today - timedelta(days=7)
            if not _already_sent(db, "weekly", start):
                report = build_weekly(db, start)
                summary["weekly"] = deliver_report(db, report)
    return summary


def _already_sent(db, kind: str, start) -> bool:
    report = db.scalar(select(Report).where(Report.kind == kind, Report.period_start == start))
    return bool(report and report.channels)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    signal.signal(signal.SIGINT, lambda *_: stop_event.set())
    signal.signal(signal.SIGTERM, lambda *_: stop_event.set())
    create_tables()
    logger.info("Worker started; running every %s seconds", settings.worker_interval_seconds)
    while not stop_event.is_set():
        try:
            logger.info("Cycle finished: %s", run_cycle())
        except FactoryNotConfigured:
            logger.info("Waiting for the factory to be set up on the Setup page")
        except Exception:
            logger.exception("Worker cycle failed")
        stop_event.wait(settings.worker_interval_seconds)


if __name__ == "__main__":
    main()
