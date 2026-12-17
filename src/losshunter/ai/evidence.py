"""Read-only evidence tools used by the cause finder.

Every function only runs SELECT queries and returns plain dictionaries with a
record id, so the validator can check each citation and number the AI uses.
"""

from dataclasses import dataclass, field
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from losshunter.factory import FactoryConfig
from losshunter.models import Correction, Event, Loss, MeterReading, ProductionCount, Rule, ShiftNote


@dataclass
class Evidence:
    loss_id: int
    records: dict[str, dict] = field(default_factory=dict)
    figures: set[float] = field(default_factory=set)
    codes: set[str] = field(default_factory=set)
    quarantined: list[dict] = field(default_factory=list)
    pending_notes: list[dict] = field(default_factory=list)
    rule: dict | None = None
    similar_cases: list[dict] = field(default_factory=list)
    cause_history: dict[str, int] = field(default_factory=dict)

    def add(self, record_id: str, record: dict, numbers: list[float] = ()) -> None:
        self.records[record_id] = record
        for number in numbers:
            if number is not None:
                self.add_figure(number)

    def add_figure(self, number: float) -> None:
        self.figures.add(round(float(number), 2))

    @property
    def record_ids(self) -> set[str]:
        return set(self.records)


def loss_record(loss: Loss, factory: FactoryConfig) -> dict:
    # The calculated figures for one loss, as shown to the AI and the supervisor
    machine = factory.machine(loss.machine_code)
    record = {
        "loss_type": loss.loss_type,
        "machine": loss.machine_code,
        "machine_name": machine.name if machine else None,
        "line": loss.line_code,
        "date": loss.shift_date.isoformat(),
        "shift": loss.shift_code,
        "window": f"{loss.start_at:%Y-%m-%d %H:%M} to {loss.end_at:%Y-%m-%d %H:%M}",
        "minutes": loss.minutes,
        "lost_parts": loss.lost_parts,
        "kwh": loss.kwh,
        "rm": loss.rm,
        "baseline_rm": loss.baseline_rm,
        "main_reason_code": loss.reason_code,
        "main_reason": factory.alarm_codes.get(loss.reason_code or "", loss.reason_code),
        "stop_count": loss.stop_count,
        "severity": loss.severity,
        "urgent_reasons": loss.urgent_reasons,
    }
    if machine and loss.loss_type == "downtime":
        record["standard_changeover_minutes"] = machine.standard_changeover_minutes
    return record


def gather(db: Session, loss: Loss, factory: FactoryConfig, similar: list[dict] | None = None) -> Evidence:
    # Collects every record the cause finder may cite for one loss
    evidence = Evidence(loss_id=loss.id)
    record = loss_record(loss, factory)
    numbers = [loss.minutes, loss.lost_parts, loss.kwh, loss.rm, loss.baseline_rm, loss.stop_count]
    if loss.baseline_rm:
        numbers.append(round(loss.rm / loss.baseline_rm, 1))
    evidence.add(f"loss:{loss.id}", record, numbers)
    evidence.codes |= {loss.machine_code, loss.line_code, loss.shift_code or "", loss.reason_code or ""}
    evidence.codes |= set(factory.alarm_codes)
    evidence.codes |= {m.code for _, m in factory.machines()} | {line.code for line in factory.lines}
    machine = factory.machine(loss.machine_code)
    if machine:
        evidence.add_figure(machine.standard_changeover_minutes)

    events = db.scalars(
        select(Event).where(Event.machine_code == loss.machine_code, Event.start_at < loss.end_at,
                            Event.end_at > loss.start_at, Event.planned.is_(False),
                            Event.state.in_(["stop", "changeover", "idle"]))
        .order_by(Event.start_at).limit(40)
    ).all()
    for event in events:
        minutes = round((event.end_at - event.start_at).total_seconds() / 60, 1)
        evidence.add(f"event:{event.id}", {
            "machine": event.machine_code, "state": event.state, "reason_code": event.reason_code,
            "reason": factory.alarm_codes.get(event.reason_code or "", event.reason_code),
            "start": f"{event.start_at:%Y-%m-%d %H:%M}", "end": f"{event.end_at:%Y-%m-%d %H:%M}",
            "minutes": minutes,
        }, [minutes])

    if loss.shift_code:
        count = db.scalar(select(ProductionCount).where(
            ProductionCount.machine_code == loss.machine_code, ProductionCount.shift_date == loss.shift_date,
            ProductionCount.shift_code == loss.shift_code))
        if count:
            evidence.add(f"count:{count.id}", {
                "machine": count.machine_code, "date": count.shift_date.isoformat(), "shift": count.shift_code,
                "total_count": count.total_count, "scrap_count": count.scrap_count,
                "good_count": count.total_count - count.scrap_count,
            }, [count.total_count, count.scrap_count, count.total_count - count.scrap_count])

    meter_kwh = db.scalar(select(func.sum(MeterReading.kwh)).where(
        MeterReading.machine_code == loss.machine_code, MeterReading.read_at >= loss.start_at,
        MeterReading.read_at < loss.end_at)) or 0.0
    meter_id = f"meter:{loss.machine_code}:{loss.start_at:%Y-%m-%dT%H%M}"
    hours = (loss.end_at - loss.start_at).total_seconds() / 3600
    evidence.add(meter_id, {
        "machine": loss.machine_code, "window": record["window"], "kwh_total": round(meter_kwh, 2),
        "hours": round(hours, 1), "standby_kw": machine.standby_kw if machine else None,
        "idle_kw": machine.idle_kw if machine else None,
    }, [round(meter_kwh, 2), round(meter_kwh, 1), round(meter_kwh), round(hours, 1)])

    note_start = loss.shift_date - timedelta(days=1)
    note_end = loss.shift_date + timedelta(days=1)
    notes = db.scalars(select(ShiftNote).where(
        ShiftNote.line_code == loss.line_code, ShiftNote.shift_date >= note_start,
        ShiftNote.shift_date <= note_end).order_by(ShiftNote.shift_date, ShiftNote.id).limit(15)).all()
    for note in notes:
        if note.machine_code and note.machine_code != loss.machine_code:
            continue
        if note.screen_status != "clean":
            evidence.quarantined.append({"id": f"note:{note.id}", "reasons": note.screen_reasons})
            continue
        if note.review_status != "approved":
            if note.review_status == "pending":
                evidence.pending_notes.append({"id": f"note:{note.id}", "author": note.author,
                                               "position": note.author_position})
            continue
        evidence.add(f"note:{note.id}", {
            "line": note.line_code, "machine": note.machine_code, "date": note.shift_date.isoformat(),
            "shift": note.shift_code, "author": note.author, "position": note.author_position,
            "text": note.text, "facts": note.facts,
        })

    evidence.cause_history = cause_history(db, loss.machine_code, loss.reason_code)
    if evidence.cause_history:
        history_id = f"history:{loss.machine_code}:{loss.reason_code or 'any'}"
        evidence.add(history_id, {"machine": loss.machine_code, "reason_code": loss.reason_code,
                                  "confirmed_causes": evidence.cause_history},
                     list(evidence.cause_history.values()))

    for case in similar or []:
        evidence.similar_cases.append(case)
        evidence.add(f"case:{case['id']}", case)

    rule = active_rule(db, loss)
    if rule:
        evidence.rule = {"id": rule.id, "cause_code": rule.cause_code, "action_type": rule.action_type,
                         "suggested_action": rule.suggested_action, "version": rule.version}
        evidence.add(f"rule:{rule.id}", evidence.rule)
    return evidence


def cause_history(db: Session, machine_code: str, reason_code: str | None) -> dict[str, int]:
    # Counts confirmed causes for this machine and alarm: approved AI causes plus supervisor corrections
    approved = db.execute(
        select(Loss.cause_code, func.count()).where(
            Loss.machine_code == machine_code, Loss.reason_code == reason_code,
            Loss.status == "approved", Loss.cause_code.is_not(None))
        .group_by(Loss.cause_code)
    ).all()
    corrected = db.execute(
        select(Correction.correct_cause, func.count()).where(
            Correction.machine_code == machine_code, Correction.reason_code == reason_code)
        .group_by(Correction.correct_cause)
    ).all()
    history: dict[str, int] = {}
    for cause, count in list(approved) + list(corrected):
        history[cause] = history.get(cause, 0) + count
    return dict(sorted(history.items(), key=lambda item: -item[1]))


def active_rule(db: Session, loss: Loss) -> Rule | None:
    # The newest approved rule for this machine, loss type and alarm, if any
    return db.scalar(
        select(Rule).where(Rule.status == "active", Rule.machine_code == loss.machine_code,
                           Rule.loss_type == loss.loss_type, Rule.reason_code == loss.reason_code)
        .order_by(Rule.version.desc())
    )
