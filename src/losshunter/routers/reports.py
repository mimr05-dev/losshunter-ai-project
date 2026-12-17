from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from losshunter.audit import audit
from losshunter.auth.deps import get_current_user, require_role
from losshunter.db import get_db
from losshunter.models import Report, User
from losshunter.ratelimit import client_ip, rate_limit
from losshunter.reports import build_monthly, build_weekly, deliver_report
from losshunter.schemas import ReportBuildIn

router = APIRouter(prefix="/api/reports", tags=["reports"], dependencies=[Depends(rate_limit())])


def report_out(report: Report, full: bool = False) -> dict:
    data = {"id": report.id, "kind": report.kind, "period_start": report.period_start.isoformat(),
            "period_end": report.period_end.isoformat(), "created_at": report.created_at.isoformat(),
            "total_loss_rm": report.content.get("figures", {}).get("total_loss_rm"),
            "sent": bool(report.channels)}
    if full:
        data.update(content=report.content, text=report.text, channels=report.channels)
    return data


@router.get("")
def list_reports(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # Monthly reports and weekly summaries, newest first
    rows = db.scalars(select(Report).order_by(Report.period_start.desc(), Report.kind).limit(60)).all()
    return {"items": [report_out(r) for r in rows]}


@router.get("/{report_id}")
def get_report(report_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Not found")
    return report_out(report, full=True)


@router.post("/build")
def build(body: ReportBuildIn, request: Request, user: User = Depends(require_role("manager", "admin")),
          db: Session = Depends(get_db)):
    # Builds or rebuilds a report for a period
    try:
        if body.kind == "monthly":
            year, month = (int(part) for part in body.period[:7].split("-"))
            report = build_monthly(db, year, month)
        else:
            report = build_weekly(db, date.fromisoformat(body.period))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Invalid period") from exc
    audit(db, "report.build", user, target=f"report:{report.id}", ip=client_ip(request),
          detail={"kind": body.kind, "period": body.period})
    return report_out(report, full=True)


@router.post("/{report_id}/send")
def send(report_id: int, request: Request, user: User = Depends(require_role("manager", "admin")),
         db: Session = Depends(get_db)):
    # Emails the report and posts the Telegram summary
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Not found")
    channels = deliver_report(db, report)
    audit(db, "report.send", user, target=f"report:{report.id}", ip=client_ip(request),
          detail={k: v.get("status") for k, v in channels.items()})
    return {"channels": channels}
