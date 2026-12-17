import html
import logging
from collections import Counter, defaultdict
from datetime import date, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from losshunter import calc
from losshunter.factory import load_factory
from losshunter.learning import override_rate
from losshunter.models import Alert, Bill, Loss, Report, ShiftMetric
from losshunter.notify.email import send_email
from losshunter.notify.messaging import send_telegram

logger = logging.getLogger("losshunter.reports")

LOSS_LABELS = {"downtime": "Downtime", "slow_running": "Slow running", "scrap": "Scrap",
               "idle_energy": "Idle energy"}
DECIDED_FIRST = {"corrected": 0, "approved": 1, "open": 2, "dismissed": 3}


def _period_figures(db: Session, start: date, end: date) -> dict:
    factory = load_factory()
    metrics = db.scalars(select(ShiftMetric).where(ShiftMetric.shift_date >= start, ShiftMetric.shift_date <= end,
                                                   ShiftMetric.bad_data.is_(False))).all()
    rows = [{"planned_minutes": m.planned_minutes, "downtime_minutes": m.downtime_minutes,
             "total_count": m.total_count, "good_count": m.good_count,
             "ideal_cycle_min": factory.machine(m.machine_code).ideal_cycle_minutes}
            for m in metrics if factory.machine(m.machine_code)]
    oee = calc.aggregate_oee(rows) if rows else None
    by_type = dict(db.execute(select(Loss.loss_type, func.sum(Loss.rm)).where(
        Loss.shift_date >= start, Loss.shift_date <= end, Loss.status != "dismissed").group_by(Loss.loss_type)).all())
    kwh = sum(m.kwh for m in metrics)
    good = sum(m.good_count for m in metrics)
    return {
        "total_loss_rm": round(sum(by_type.values()), 2),
        "loss_by_type_rm": {k: round(v, 2) for k, v in sorted(by_type.items(), key=lambda kv: -kv[1])},
        "oee": round(oee.oee, 4) if oee and oee.oee is not None else None,
        "availability": round(oee.availability, 4) if oee and oee.availability is not None else None,
        "performance": round(oee.performance, 4) if oee and oee.performance is not None else None,
        "quality": round(oee.quality, 4) if oee and oee.quality is not None else None,
        "kwh_in_shifts": round(kwh, 1),
        "kwh_per_good_unit": round(kwh / good, 4) if good else None,
        "shifts": len(metrics),
    }


def _group_key(loss: Loss) -> tuple:
    # Idle energy, speed, scrap and changeover losses are reported per line; stops per machine and alarm
    if loss.loss_type in ("idle_energy", "slow_running", "scrap"):
        return ("line", loss.line_code, loss.loss_type, None)
    if loss.reason_code == "changeover":
        return ("line", loss.line_code, loss.loss_type, "changeover")
    return ("machine", loss.machine_code, loss.loss_type, loss.reason_code)


CHRONIC_TYPES = ("slow_running", "scrap")


def top_losses(db: Session, start: date, end: date, limit: int, chronic: bool = False) -> list[dict]:
    # Ranks grouped losses by ringgit, with the likely cause supervisors confirmed or the AI proposed
    types = CHRONIC_TYPES if chronic else ("downtime", "idle_energy")
    factory = load_factory()
    losses = db.scalars(select(Loss).where(Loss.shift_date >= start, Loss.shift_date <= end,
                                           Loss.status != "dismissed", Loss.loss_type.in_(types))).all()
    groups: dict[tuple, list[Loss]] = defaultdict(list)
    for loss in losses:
        groups[_group_key(loss)].append(loss)
    items = []
    for (scope, code, loss_type, reason), members in groups.items():
        rm = sum(l.rm for l in members)
        analysed = sorted([l for l in members if l.cause_code],
                          key=lambda l: (DECIDED_FIRST.get(l.status, 9), -l.rm))
        causes = Counter(l.cause_code for l in analysed)
        top_cause = causes.most_common(1)[0][0] if causes else None
        example = next((l for l in analysed if l.cause_code == top_cause), None)
        item = {
            "scope": scope, "code": code, "loss_type": loss_type, "reason_code": reason,
            "reason": factory.alarm_codes.get(reason or "", reason),
            "rm": round(rm, 2), "count": len(members), "minutes": round(sum(l.minutes for l in members), 1),
            "kwh": round(sum(l.kwh for l in members), 1), "stops": sum(l.stop_count for l in members),
            "days": len({l.shift_date for l in members}),
            "likely_cause": top_cause,
            "cause_label": next((c.label for c in factory.causes if c.code == top_cause), None),
            "confidence": example.confidence if example else None,
            "confirmed_by_supervisor": bool(example and example.status in ("approved", "corrected")),
            "explanation": example.explanation if example else None,
            "suggested_action": example.suggested_action if example else None,
            "loss_ids": [l.id for l in sorted(members, key=lambda l: -l.rm)][:50],
            "open_decisions": sum(1 for l in members if l.status == "open" and l.cause_code),
            "resolved": sum(1 for l in members if l.resolved_at),
        }
        if reason == "changeover":
            item["avg_minutes_over_standard"] = round(item["minutes"] / max(item["stops"], 1), 1)
        items.append(item)
    items.sort(key=lambda i: -i["rm"])
    return items[:limit]


def urgent_summary(db: Session, start: date, end: date) -> dict:
    # Urgent losses in the period: what they cost and how many have been fixed
    factory = load_factory()
    zone = ZoneInfo(factory.company.timezone)
    losses = db.scalars(select(Loss).where(Loss.shift_date >= start, Loss.shift_date <= end,
                                           Loss.severity == "urgent", Loss.status != "dismissed")
                        .order_by(Loss.rm.desc())).all()
    resolved = [l for l in losses if l.resolved_at]
    hours = [(l.resolved_at.astimezone(zone).replace(tzinfo=None) - l.end_at).total_seconds() / 3600
             for l in resolved]
    unresolved = [l for l in losses if not l.resolved_at]
    return {
        "count": len(losses),
        "rm": round(sum(l.rm for l in losses), 2),
        "resolved": len(resolved),
        "waiting_fix": sum(1 for l in unresolved if l.status in ("approved", "corrected")),
        "waiting_decision": sum(1 for l in unresolved if l.status == "open"),
        "avg_hours_to_fix": round(sum(hours) / len(hours), 1) if hours else None,
        "unresolved": [{"id": l.id, "machine": l.machine_code, "date": l.shift_date.isoformat(),
                        "shift": l.shift_code, "loss_type": l.loss_type, "reason_code": l.reason_code,
                        "rm": round(l.rm, 2), "status": l.status} for l in unresolved[:10]],
    }


def _build(db: Session, kind: str, start: date, end: date, previous_start: date, previous_end: date) -> Report:
    factory = load_factory()
    current = _period_figures(db, start, end)
    previous = _period_figures(db, previous_start, previous_end)
    change = None
    if previous["total_loss_rm"]:
        change = round((current["total_loss_rm"] - previous["total_loss_rm"]) / previous["total_loss_rm"], 4)
    alerts = db.scalar(select(func.count()).select_from(Alert).join(Loss, Loss.id == Alert.loss_id)
                       .where(Loss.shift_date >= start, Loss.shift_date <= end)) or 0
    urgent = db.scalar(select(func.count()).select_from(Loss).where(
        Loss.shift_date >= start, Loss.shift_date <= end, Loss.severity == "urgent")) or 0
    bill = db.scalar(select(Bill).where(Bill.period == start.strftime("%Y-%m"))) if kind == "monthly" else None
    previous_bill = db.scalar(select(Bill).where(Bill.period == previous_start.strftime("%Y-%m"))) \
        if kind == "monthly" else None
    overrides = {row["month"]: row for row in override_rate(db)}
    content = {
        "kind": kind, "company": factory.company.name,
        "period_start": start.isoformat(), "period_end": end.isoformat(),
        "figures": current, "previous_figures": previous, "loss_change": change,
        "oee_target": factory.reports.oee_target,
        "urgent_losses": urgent, "alerts_sent": alerts,
        "urgent": urgent_summary(db, start, end),
        "top_losses": top_losses(db, start, end, factory.reports.top_losses),
        "chronic_losses": top_losses(db, start, end, 10, chronic=True),
        "bill": {"period": bill.period, "kwh": bill.kwh, "amount_rm": bill.amount_rm,
                 "max_demand_kw": bill.max_demand_kw} if bill else None,
        "previous_bill": {"period": previous_bill.period, "kwh": previous_bill.kwh,
                          "amount_rm": previous_bill.amount_rm} if previous_bill else None,
        "override_rate": overrides.get(start.strftime("%Y-%m")),
    }
    text = render_text(content)
    values = dict(kind=kind, period_start=start, period_end=end, content=content, text=text)
    stmt = insert(Report).values(**values).on_conflict_do_update(
        constraint="uq_report_kind_period", set_={"content": content, "text": text, "period_end": end})
    db.execute(stmt)
    db.commit()
    return db.scalar(select(Report).where(Report.kind == kind, Report.period_start == start))


def build_monthly(db: Session, year: int, month: int) -> Report:
    # Monthly loss report for the given calendar month
    start = date(year, month, 1)
    end = (start + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    previous_end = start - timedelta(days=1)
    return _build(db, "monthly", start, end, previous_end.replace(day=1), previous_end)


def build_weekly(db: Session, week_start: date) -> Report:
    # Weekly summary covering 7 days from week_start
    end = week_start + timedelta(days=6)
    return _build(db, "weekly", week_start, end, week_start - timedelta(days=7), week_start - timedelta(days=1))


def _pct(value) -> str:
    return "-" if value is None else f"{value * 100:.0f}%"


def render_text(content: dict) -> str:
    # Plain-text report in the same layout as the proposal's sample
    f = content["figures"]
    title = "monthly loss report" if content["kind"] == "monthly" else "weekly summary"
    start = date.fromisoformat(content["period_start"])
    period = start.strftime("%B %Y") if content["kind"] == "monthly" else \
        f"{content['period_start']} to {content['period_end']}"
    change = content["loss_change"]
    trend = "no earlier data" if change is None else \
        f"{'up' if change >= 0 else 'down'} {abs(change) * 100:.0f}% from the previous period"
    lines = [
        f"LossHunter {title}: {period}",
        f"Total loss: RM{f['total_loss_rm']:,.0f} · OEE {_pct(f['oee'])} (target {_pct(content['oee_target'])}) · {trend}",
        f"Urgent alerts sent this period: {content['alerts_sent']}",
    ]
    urgent = content.get("urgent")
    if urgent and urgent["count"]:
        line = (f"Urgent losses: {urgent['count']} costing RM{urgent['rm']:,.0f} · "
                f"{urgent['resolved']} resolved, {urgent['waiting_fix']} waiting for a fix, "
                f"{urgent['waiting_decision']} waiting for a decision")
        if urgent["avg_hours_to_fix"] is not None:
            line += f" · fixed on average {urgent['avg_hours_to_fix']:.0f} hours after the loss"
        lines.append(line)
    if content.get("bill"):
        bill = content["bill"]
        line = f"Electricity bill: RM{bill['amount_rm']:,.2f} for {bill['kwh']:,.0f} kWh"
        if content.get("previous_bill"):
            delta = bill["amount_rm"] - content["previous_bill"]["amount_rm"]
            line += f" ({'+' if delta >= 0 else '-'}RM{abs(delta):,.2f} vs {content['previous_bill']['period']})"
        lines.append(line)
    if content.get("override_rate") and content["override_rate"].get("override_rate") is not None:
        lines.append(f"AI causes corrected by supervisors: {_pct(content['override_rate']['override_rate'])}")
    lines.append("")
    for i, item in enumerate(content["top_losses"], start=1):
        where = f"Machine {item['code']}" if item["scope"] == "machine" else f"Line {item['code']}"
        label = LOSS_LABELS.get(item["loss_type"], item["loss_type"])
        if item["reason_code"] == "changeover":
            label = "Slow changeovers"
        if item["loss_type"] == "downtime":
            detail = f"{item['stops']} stop" + ("" if item["stops"] == 1 else "s")
        else:
            detail = f"{item['days']} day" + ("" if item["days"] == 1 else "s")
        lines.append(f"{i}. RM{item['rm']:,.0f} · {label} · {where}, {detail}")
        if item["loss_type"] == "idle_energy":
            lines.append(f"   {item['kwh']:,.0f} kWh used with zero output")
        if item.get("avg_minutes_over_standard") is not None:
            lines.append(f"   Changeovers averaged {item['avg_minutes_over_standard']:.0f} minutes longer than standard")
        elif item["reason_code"] and item["loss_type"] == "downtime":
            lines.append(f"   Main alarm: {item['reason_code']} {item['reason'] or ''}".rstrip())
        if item["likely_cause"]:
            confirmed = ", confirmed by supervisor" if item["confirmed_by_supervisor"] else ""
            lines.append(f"   Likely cause: {item['cause_label']} (confidence: {item['confidence']}{confirmed})")
        else:
            lines.append("   Likely cause: not analysed yet (figures only)")
        if item["suggested_action"]:
            lines.append(f"   Suggested action: {item['suggested_action']}")
        if item["resolved"]:
            lines.append(f"   Fixed: {item['resolved']} of {item['count']} losses marked resolved")
        if item["open_decisions"]:
            lines.append("   [Approve] [Dismiss] [Wrong cause] on the dashboard")
        lines.append("")
    if urgent and urgent["unresolved"]:
        lines.append("Urgent losses not yet resolved:")
        for item in urgent["unresolved"]:
            label = LOSS_LABELS.get(item["loss_type"], item["loss_type"])
            waiting = "waiting for a fix" if item["status"] in ("approved", "corrected") else "waiting for a decision"
            lines.append(f"- RM{item['rm']:,.0f} · {label} · Machine {item['machine']}, {item['date']} "
                         f"shift {item['shift'] or '(whole day)'} · {waiting}")
        lines.append("")
    if content.get("chronic_losses"):
        lines.append("Ongoing speed and scrap losses (spread across every shift):")
        for item in content["chronic_losses"]:
            label = LOSS_LABELS.get(item["loss_type"], item["loss_type"])
            lines.append(f"- RM{item['rm']:,.0f} · {label} · Line {item['code']}, {item['days']} days")
    return "\n".join(lines).rstrip() + "\n"


def render_html(report: Report) -> str:
    body = html.escape(report.text)
    return (f"<html><body><pre style=\"font-family:Consolas,monospace;font-size:13px\">{body}</pre>"
            f"</body></html>")


def deliver_report(db: Session, report: Report) -> dict:
    # Emails the report and sends a short Telegram summary when switched on in factory.yaml
    factory = load_factory()
    first_line = report.text.splitlines()[0]
    channels = {"email": send_email(factory.reports.email_recipients, first_line, report.text,
                                    render_html(report))}
    if factory.reports.telegram:
        summary = "\n".join(report.text.splitlines()[:4])
        channels["telegram"] = send_telegram(summary + "\nFull report on the LossHunter dashboard.")
    report.channels = channels
    db.commit()
    return channels
