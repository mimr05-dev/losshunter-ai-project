from collections import defaultdict
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from losshunter import calc
from losshunter.auth.deps import allowed_lines, get_current_user
from losshunter.db import get_db
from losshunter.factory import load_factory
from losshunter.learning import override_rate
from losshunter.models import Alert, Event, Loss, MeterReading, ShiftMetric, User
from losshunter.ratelimit import rate_limit

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"], dependencies=[Depends(rate_limit())])

MAX_RANGE_DAYS = 370


def latest_data_day(db: Session) -> date | None:
    return db.scalar(select(func.max(ShiftMetric.shift_date)))


def resolve_period(db: Session, start: date | None, end: date | None) -> tuple[date, date]:
    # Defaults to the last 30 days of available data
    end = end or latest_data_day(db) or date.today()
    start = start or end - timedelta(days=29)
    if start > end:
        raise HTTPException(status_code=422, detail="start must be on or before end")
    if (end - start).days > MAX_RANGE_DAYS:
        raise HTTPException(status_code=422, detail=f"Choose {MAX_RANGE_DAYS} days or fewer")
    return start, end


def _oee(rows: list[ShiftMetric]) -> dict:
    factory = load_factory()
    data = [{"planned_minutes": r.planned_minutes, "downtime_minutes": r.downtime_minutes,
             "total_count": r.total_count, "good_count": r.good_count,
             "ideal_cycle_min": factory.machine(r.machine_code).ideal_cycle_minutes}
            for r in rows if not r.bad_data and factory.machine(r.machine_code)]
    result = calc.aggregate_oee(data) if data else None
    return {
        "oee": result.oee if result else None,
        "availability": result.availability if result else None,
        "performance": result.performance if result else None,
        "quality": result.quality if result else None,
        "kwh": round(sum(r.kwh for r in rows), 1),
        "energy_cost_rm": round(sum(r.energy_cost_rm for r in rows), 2),
        "good_count": sum(r.good_count for r in rows),
        "kwh_per_good_unit": round(sum(r.kwh for r in rows) / max(sum(r.good_count for r in rows), 1), 4),
        "bad_data_shifts": sum(1 for r in rows if r.bad_data),
    }


@router.get("/summary")
def summary(start: date | None = Query(default=None), end: date | None = Query(default=None),
            user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # Headline figures, daily loss trend and per-line OEE for the lines this user can see
    start, end = resolve_period(db, start, end)
    lines = allowed_lines(user)
    metrics = db.scalars(select(ShiftMetric).where(ShiftMetric.line_code.in_(lines),
                                                   ShiftMetric.shift_date >= start,
                                                   ShiftMetric.shift_date <= end)).all()
    loss_filter = [Loss.line_code.in_(lines), Loss.shift_date >= start, Loss.shift_date <= end,
                   Loss.status != "dismissed"]
    by_type = dict(db.execute(select(Loss.loss_type, func.sum(Loss.rm)).where(*loss_filter)
                              .group_by(Loss.loss_type)).all())
    daily = db.execute(select(Loss.shift_date, Loss.loss_type, func.sum(Loss.rm)).where(*loss_filter)
                       .group_by(Loss.shift_date, Loss.loss_type).order_by(Loss.shift_date)).all()
    series: dict[str, dict] = defaultdict(lambda: {"downtime": 0, "slow_running": 0, "scrap": 0, "idle_energy": 0})
    for day, loss_type, rm in daily:
        series[day.isoformat()][loss_type] = round(rm, 2)
    open_decisions = db.scalar(select(func.count()).select_from(Loss).where(
        *loss_filter, Loss.status == "open", Loss.cause_code.is_not(None))) or 0
    urgent = db.scalar(select(func.count()).select_from(Loss).where(*loss_filter, Loss.severity == "urgent")) or 0
    urgent_unresolved = db.scalar(select(func.count()).select_from(Loss).where(
        *loss_filter, Loss.severity == "urgent", Loss.resolved_at.is_(None))) or 0
    alerts = db.scalar(select(func.count()).select_from(Alert).join(Loss, Loss.id == Alert.loss_id)
                       .where(*loss_filter)) or 0
    per_line = {}
    for line_code in lines:
        per_line[line_code] = _oee([m for m in metrics if m.line_code == line_code])
    factory = load_factory()
    return {
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "latest_data_day": (latest_data_day(db) or end).isoformat(),
        "lines": lines,
        "line_names": {line.code: line.name for line in factory.lines if line.code in lines},
        "total_loss_rm": round(sum(by_type.values()), 2),
        "loss_by_type_rm": {k: round(v, 2) for k, v in by_type.items()},
        "overall": _oee(metrics),
        "oee_target": factory.reports.oee_target,
        "per_line": per_line,
        "daily": [{"date": day, **values} for day, values in sorted(series.items())],
        "urgent_losses": urgent,
        "urgent_unresolved": urgent_unresolved,
        "alerts_sent": alerts,
        "open_decisions": open_decisions,
        "override_rate": override_rate(db),
    }


@router.get("/machines")
def machines(start: date | None = Query(default=None), end: date | None = Query(default=None),
             user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # OEE, energy and losses per machine, with each machine's current state
    start, end = resolve_period(db, start, end)
    factory = load_factory()
    lines = allowed_lines(user)
    metrics = db.scalars(select(ShiftMetric).where(ShiftMetric.line_code.in_(lines),
                                                   ShiftMetric.shift_date >= start,
                                                   ShiftMetric.shift_date <= end)).all()
    losses = dict(db.execute(select(Loss.machine_code, func.sum(Loss.rm)).where(
        Loss.line_code.in_(lines), Loss.shift_date >= start, Loss.shift_date <= end, Loss.status != "dismissed")
        .group_by(Loss.machine_code)).all())
    result = []
    for line_code, machine in factory.machines():
        if line_code not in lines:
            continue
        last = db.scalar(select(Event).where(Event.machine_code == machine.code)
                         .order_by(Event.start_at.desc()).limit(1))
        rows = [m for m in metrics if m.machine_code == machine.code]
        result.append({
            "code": machine.code, "name": machine.name, "line": line_code,
            **_oee(rows),
            "loss_rm": round(losses.get(machine.code, 0), 2),
            "current_state": last.state if last else None,
            "current_reason": last.reason_code if last else None,
            "state_since": last.start_at.isoformat() if last else None,
        })
    return {"period": {"start": start.isoformat(), "end": end.isoformat()}, "machines": result}


@router.get("/live")
def live(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # Latest readings and today's losses, polled by the dashboard every 30 seconds
    lines = allowed_lines(user)
    latest_day = latest_data_day(db)
    latest_reading = db.scalar(select(func.max(MeterReading.read_at)))
    today = []
    if latest_day:
        losses = db.scalars(select(Loss).where(Loss.line_code.in_(lines), Loss.shift_date == latest_day)
                            .order_by(Loss.rm.desc()).limit(10)).all()
        today = [{"id": l.id, "machine": l.machine_code, "loss_type": l.loss_type, "rm": l.rm,
                  "severity": l.severity, "status": l.status, "cause_code": l.cause_code,
                  "resolved": l.resolved_at is not None} for l in losses]
    return {"latest_data_day": latest_day.isoformat() if latest_day else None,
            "latest_reading": latest_reading.isoformat() if latest_reading else None,
            "losses": today}


@router.get("/shifts")
def shifts(user: User = Depends(get_current_user)):
    # Shift codes and times from factory.yaml, so pages can explain A, B and C
    factory = load_factory()
    return {"shifts": [s.model_dump() for s in factory.shifts], "working_days": factory.working_days}
