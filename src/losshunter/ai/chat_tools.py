"""Read-only tools for the chatbot, scoped to the lines a user may see.

Each tool returns a dictionary with a ``records`` map of record id to data.
The chatbot validator only accepts numbers and citations found in these records.
"""

from collections import defaultdict
from datetime import date, timedelta

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from losshunter import calc
from losshunter.factory import FactoryConfig
from losshunter.models import Bill, Event, Loss, MeterReading, ShiftMetric, ShiftNote

MAX_DAYS = 120


class ToolScopeError(ValueError):
    pass


class PeriodArgs(BaseModel):
    start_date: date = Field(description="First day, YYYY-MM-DD")
    end_date: date = Field(description="Last day, YYYY-MM-DD")
    line: str | None = Field(default=None, description="Line code such as L2")
    machine: str | None = Field(default=None, description="Machine code such as M2-03")


class LossArgs(PeriodArgs):
    loss_type: str | None = Field(default=None, description="downtime, slow_running, scrap or idle_energy")
    limit: int = Field(default=10, ge=1, le=25)


class EventArgs(BaseModel):
    machine: str = Field(description="Machine code such as M2-03")
    start_date: date
    end_date: date


class LossIdArgs(BaseModel):
    loss_id: int = Field(description="Loss id, the number after loss:")


class BillArgs(BaseModel):
    periods: list[str] = Field(description="One or more billing months as YYYY-MM", min_length=1, max_length=6)


class NotesArgs(BaseModel):
    line: str = Field(description="Line code such as L2")
    start_date: date
    end_date: date


class ChatScope:
    """Holds the user's permissions and the records every tool call returned."""

    def __init__(self, db: Session, factory: FactoryConfig, lines: list[str], can_see_bills: bool):
        self.db = db
        self.factory = factory
        self.lines = set(lines)
        self.can_see_bills = can_see_bills
        self.records: dict[str, dict] = {}

    def check_period(self, start: date, end: date) -> None:
        if end < start:
            raise ToolScopeError("end_date is before start_date")
        if (end - start).days > MAX_DAYS:
            raise ToolScopeError(f"Ask for {MAX_DAYS} days or fewer at a time")

    def resolve(self, line: str | None, machine: str | None) -> list[str]:
        # Machines the query covers, refusing lines the user may not see
        if machine:
            line_code = self.factory.line_of(machine)
            if line_code is None:
                raise ToolScopeError(f"Unknown machine {machine}")
            if line_code not in self.lines:
                raise ToolScopeError(f"You do not have access to {machine}")
            return [machine]
        if line:
            if line not in {l.code for l in self.factory.lines}:
                raise ToolScopeError(f"Unknown line {line}")
            if line not in self.lines:
                raise ToolScopeError(f"You do not have access to line {line}")
            return [m.code for l in self.factory.lines if l.code == line for m in l.machines]
        return [m.code for code, m in self.factory.machines() if code in self.lines]

    def keep(self, records: dict[str, dict]) -> dict:
        self.records.update(records)
        return {"records": records}


def build_tools(scope: ChatScope) -> list[StructuredTool]:
    db, factory = scope.db, scope.factory

    def top_losses(start_date: date, end_date: date, line: str | None = None, machine: str | None = None,
                   loss_type: str | None = None, limit: int = 10) -> dict:
        scope.check_period(start_date, end_date)
        machines = scope.resolve(line, machine)
        conditions = [Loss.machine_code.in_(machines), Loss.shift_date >= start_date, Loss.shift_date <= end_date]
        if loss_type:
            conditions.append(Loss.loss_type == loss_type)
        losses = db.scalars(select(Loss).where(*conditions).order_by(Loss.rm.desc()).limit(limit)).all()
        total = db.scalar(select(func.sum(Loss.rm)).where(*conditions)) or 0
        records = {f"loss:{l.id}": {
            "line": l.line_code, "machine": l.machine_code, "loss_type": l.loss_type,
            "date": l.shift_date.isoformat(), "shift": l.shift_code, "minutes": l.minutes,
            "rm": l.rm, "kwh": l.kwh, "reason_code": l.reason_code, "stop_count": l.stop_count,
            "likely_cause": l.cause_code, "status": l.status,
            "resolved": l.resolved_at.date().isoformat() if l.resolved_at else "no"} for l in losses}
        summary_id = f"losses:{line or machine or 'all'}:{start_date}:{end_date}:{loss_type or 'all'}"
        records[summary_id] = {"line": line or (factory.line_of(machine) if machine else "allowed"),
                               "total_rm": round(total, 2), "loss_count_shown": len(losses)}
        return scope.keep(records)

    def oee(start_date: date, end_date: date, line: str | None = None, machine: str | None = None) -> dict:
        scope.check_period(start_date, end_date)
        machines = scope.resolve(line, machine)
        rows = db.scalars(select(ShiftMetric).where(
            ShiftMetric.machine_code.in_(machines), ShiftMetric.shift_date >= start_date,
            ShiftMetric.shift_date <= end_date, ShiftMetric.bad_data.is_(False))).all()
        grouped: dict[str, list] = defaultdict(list)
        for row in rows:
            grouped[row.machine_code].append(row)
        records = {}
        everything = []
        for code, items in sorted(grouped.items()):
            data = [{"planned_minutes": r.planned_minutes, "downtime_minutes": r.downtime_minutes,
                     "total_count": r.total_count, "good_count": r.good_count,
                     "ideal_cycle_min": factory.machine(code).ideal_cycle_minutes} for r in items]
            everything += data
            result = calc.aggregate_oee(data)
            records[f"oee:{code}:{start_date}:{end_date}"] = _oee_record(
                factory.line_of(code), code, result, data)
        if len(grouped) > 1:
            result = calc.aggregate_oee(everything)
            records[f"oee:{line or 'allowed'}:{start_date}:{end_date}"] = _oee_record(
                line or "allowed", None, result, everything)
        return scope.keep(records)

    def downtime_events(machine: str, start_date: date, end_date: date) -> dict:
        scope.check_period(start_date, end_date)
        scope.resolve(None, machine)
        start_at = factory.shifts[0].window(start_date)[0]
        end_at = factory.shifts[0].window(end_date)[0] + timedelta(days=1)
        events = db.scalars(select(Event).where(
            Event.machine_code == machine, Event.start_at < end_at, Event.end_at > start_at,
            Event.planned.is_(False), Event.state.in_(["stop", "changeover"])).order_by(Event.start_at)).all()
        by_reason: dict[str, list[float]] = defaultdict(list)
        records = {}
        for event in events[:30]:
            minutes = round((event.end_at - event.start_at).total_seconds() / 60, 1)
            records[f"event:{event.id}"] = {
                "line": factory.line_of(machine), "machine": machine, "state": event.state,
                "reason_code": event.reason_code, "start": f"{event.start_at:%Y-%m-%d %H:%M}", "minutes": minutes}
        for event in events:
            by_reason[event.reason_code or "unspecified"].append((event.end_at - event.start_at).total_seconds() / 60)
        records[f"downtime:{machine}:{start_date}:{end_date}"] = {
            "line": factory.line_of(machine), "machine": machine,
            "by_reason": {code: {"stops": len(values), "minutes": round(sum(values), 1),
                                 "label": factory.alarm_codes.get(code, code)}
                          for code, values in by_reason.items()},
            "total_stops": len(events), "events_listed": min(len(events), 30)}
        return scope.keep(records)

    def energy(start_date: date, end_date: date, line: str | None = None, machine: str | None = None) -> dict:
        scope.check_period(start_date, end_date)
        machines = scope.resolve(line, machine)
        metric = db.execute(select(func.sum(ShiftMetric.kwh), func.sum(ShiftMetric.energy_cost_rm),
                                   func.sum(ShiftMetric.good_count)).where(
            ShiftMetric.machine_code.in_(machines), ShiftMetric.shift_date >= start_date,
            ShiftMetric.shift_date <= end_date)).one()
        idle = db.execute(select(func.sum(Loss.kwh), func.sum(Loss.rm)).where(
            Loss.machine_code.in_(machines), Loss.loss_type == "idle_energy",
            Loss.shift_date >= start_date, Loss.shift_date <= end_date)).one()
        kwh, cost, good = metric[0] or 0, metric[1] or 0, metric[2] or 0
        record_id = f"energy:{line or machine or 'allowed'}:{start_date}:{end_date}"
        return scope.keep({record_id: {
            "line": line or (factory.line_of(machine) if machine else "allowed"),
            "kwh_in_shifts": round(kwh, 1), "energy_cost_in_shifts_rm": round(cost, 2),
            "good_units": good, "kwh_per_good_unit": round(kwh / good, 4) if good else None,
            "idle_energy_kwh": round(idle[0] or 0, 1), "idle_energy_rm": round(idle[1] or 0, 2)}})

    def loss_detail(loss_id: int) -> dict:
        loss = db.get(Loss, loss_id)
        if loss is None or loss.line_code not in scope.lines:
            raise ToolScopeError("Loss not found")
        return scope.keep({f"loss:{loss.id}": {
            "line": loss.line_code, "machine": loss.machine_code, "loss_type": loss.loss_type,
            "date": loss.shift_date.isoformat(), "shift": loss.shift_code, "minutes": loss.minutes,
            "lost_parts": loss.lost_parts, "kwh": loss.kwh, "rm": loss.rm, "baseline_rm": loss.baseline_rm,
            "reason_code": loss.reason_code, "stop_count": loss.stop_count, "severity": loss.severity,
            "likely_cause": loss.cause_code, "confidence": loss.confidence, "explanation": loss.explanation,
            "suggested_action": loss.suggested_action, "status": loss.status,
            "resolved": loss.resolved_at.date().isoformat() if loss.resolved_at else "no"}})

    def bills(periods: list[str]) -> dict:
        if not scope.can_see_bills:
            raise ToolScopeError("Utility bills are only available to managers and admins")
        rows = db.scalars(select(Bill).where(Bill.period.in_(periods)).order_by(Bill.period)).all()
        records = {}
        for b in rows:
            month_start = date.fromisoformat(f"{b.period}-01")
            month_end = (month_start + timedelta(days=32)).replace(day=1)
            metered = db.scalar(select(func.sum(MeterReading.kwh)).where(
                MeterReading.read_at >= month_start, MeterReading.read_at < month_end)) or 0
            idle = db.scalar(select(func.sum(Loss.kwh)).where(
                Loss.loss_type == "idle_energy", Loss.shift_date >= month_start, Loss.shift_date < month_end)) or 0
            records[f"bill:{b.period}"] = {
                "line": "factory", "period": b.period, "kwh": b.kwh, "amount_rm": b.amount_rm,
                "max_demand_kw": b.max_demand_kw,
                "rm_per_kwh": round(b.amount_rm / b.kwh, 4) if b.kwh else None,
                "metered_machine_kwh": round(metered),
                "unmetered_kwh": round(b.kwh - metered),
                "idle_energy_kwh": round(idle)}
        if len(rows) >= 2:
            first, last = records[f"bill:{rows[0].period}"], records[f"bill:{rows[-1].period}"]
            records[f"bill_change:{rows[0].period}:{rows[-1].period}"] = {
                "line": "factory",
                "amount_change_rm": round(last["amount_rm"] - first["amount_rm"], 2),
                "kwh_change": round(last["kwh"] - first["kwh"]),
                "metered_machine_kwh_change": last["metered_machine_kwh"] - first["metered_machine_kwh"],
                "unmetered_kwh_change": last["unmetered_kwh"] - first["unmetered_kwh"],
                "idle_energy_kwh_change": last["idle_energy_kwh"] - first["idle_energy_kwh"],
                "max_demand_change_kw": round((last["max_demand_kw"] or 0) - (first["max_demand_kw"] or 0), 1)}
        return scope.keep(records)

    def shift_notes(line: str, start_date: date, end_date: date) -> dict:
        scope.check_period(start_date, end_date)
        scope.resolve(line, None)
        notes = db.scalars(select(ShiftNote).where(
            ShiftNote.line_code == line, ShiftNote.shift_date >= start_date, ShiftNote.shift_date <= end_date)
            .order_by(ShiftNote.shift_date).limit(20)).all()
        records = {}
        for note in notes:
            if note.screen_status != "clean":
                text = "[withheld: flagged by the safety screen]"
            elif note.review_status == "pending":
                text = "[withheld: waiting for supervisor review]"
            elif note.review_status == "rejected":
                text = "[withheld: rejected by a supervisor]"
            else:
                text = note.text
            records[f"note:{note.id}"] = {"line": note.line_code, "machine": note.machine_code,
                                          "date": note.shift_date.isoformat(), "shift": note.shift_code,
                                          "position": note.author_position, "text": text}
        return scope.keep(records)

    return [
        StructuredTool.from_function(top_losses, name="top_losses", args_schema=LossArgs,
                                     description="Largest losses in RM for a period, line or machine"),
        StructuredTool.from_function(oee, name="oee", args_schema=PeriodArgs,
                                     description="OEE, availability, performance and quality for a period"),
        StructuredTool.from_function(downtime_events, name="downtime_events", args_schema=EventArgs,
                                     description="Stops and changeovers on one machine, grouped by alarm code"),
        StructuredTool.from_function(energy, name="energy", args_schema=PeriodArgs,
                                     description="Energy use, cost, idle energy and kWh per good unit"),
        StructuredTool.from_function(loss_detail, name="loss_detail", args_schema=LossIdArgs,
                                     description="Full detail of one loss including its likely cause"),
        StructuredTool.from_function(bills, name="bills", args_schema=BillArgs,
                                     description="Monthly utility bills with metered machine energy, unmetered building energy, idle energy, and the change between months"),
        StructuredTool.from_function(shift_notes, name="shift_notes", args_schema=NotesArgs,
                                     description="Shift notes for a line that a supervisor has approved"),
    ]


def _oee_record(line: str | None, machine: str | None, result, data: list[dict]) -> dict:
    return {
        "line": line, "machine": machine, "shifts": len(data),
        "availability": round(result.availability, 3) if result.availability is not None else None,
        "performance": round(result.performance, 3) if result.performance is not None else None,
        "quality": round(result.quality, 3) if result.quality is not None else None,
        "oee": round(result.oee, 3) if result.oee is not None else None,
        "planned_minutes": round(sum(d["planned_minutes"] for d in data), 1),
        "downtime_minutes": round(sum(d["downtime_minutes"] for d in data), 1),
        "total_count": sum(d["total_count"] for d in data),
        "good_count": sum(d["good_count"] for d in data),
    }
