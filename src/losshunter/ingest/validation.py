import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from losshunter.factory import FactoryConfig
from losshunter.ingest.schemas import RECORD_MODELS, SPECIAL_REASONS, EventIn
from losshunter.models import Event

logger = logging.getLogger("losshunter.ingest")

# Headroom above the theoretical maximum before a count is treated as impossible
COUNT_TOLERANCE = 1.10
METER_TOLERANCE = 1.50


@dataclass
class Rejected:
    row: int
    errors: list[str]
    data: dict


@dataclass
class ValidationResult:
    kind: str
    valid: list = field(default_factory=list)
    rejected: list[Rejected] = field(default_factory=list)


def _pydantic_errors(exc: ValidationError) -> list[str]:
    messages = []
    for err in exc.errors():
        where = ".".join(str(part) for part in err["loc"]) or "row"
        messages.append(f"{where}: {err['msg']}")
    return messages


def _check_machine(code: str | None, factory: FactoryConfig) -> list[str]:
    if code is not None and factory.machine(code) is None:
        return [f"machine_code: unknown machine '{code}'"]
    return []


def _check_record(kind: str, record, factory: FactoryConfig) -> list[str]:
    # Business checks that need factory.yaml, such as known machines and possible counts
    errors = []
    shift_codes = {shift.code: shift for shift in factory.shifts}

    if kind == "events":
        errors += _check_machine(record.machine_code, factory)
        if record.reason_code and record.reason_code not in factory.alarm_codes \
                and record.reason_code not in SPECIAL_REASONS:
            errors.append(f"reason_code: unknown code '{record.reason_code}'")

    elif kind == "counts":
        errors += _check_machine(record.machine_code, factory)
        shift = shift_codes.get(record.shift_code)
        if shift is None:
            errors.append(f"shift_code: unknown shift '{record.shift_code}'")
        machine = factory.machine(record.machine_code)
        if shift and machine:
            most_possible = shift.length_minutes / machine.ideal_cycle_minutes * COUNT_TOLERANCE
            if record.total_count > most_possible:
                errors.append(
                    f"total_count: {record.total_count} parts is impossible in one shift "
                    f"(at most {int(most_possible)} at the ideal cycle time)"
                )

    elif kind == "meter":
        errors += _check_machine(record.machine_code, factory)
        machine = factory.machine(record.machine_code)
        if machine:
            most_possible = machine.running_kw * 0.5 * METER_TOLERANCE
            if record.kwh > most_possible:
                errors.append(
                    f"kwh: {record.kwh} kWh in 30 minutes is impossible for {machine.code} "
                    f"(rated {machine.running_kw} kW)"
                )

    elif kind == "notes":
        line = next((line for line in factory.lines if line.code == record.line_code), None)
        if line is None:
            errors.append(f"line_code: unknown line '{record.line_code}'")
        elif record.machine_code and record.machine_code not in [m.code for m in line.machines]:
            errors.append(f"machine_code: '{record.machine_code}' is not on line {record.line_code}")
        if record.shift_code not in shift_codes:
            errors.append(f"shift_code: unknown shift '{record.shift_code}'")

    return errors


def _event_overlaps(events: list[tuple[int, EventIn]], db: Session | None) -> dict[int, list[str]]:
    # Finds events that overlap each other or stored events, and machines booked over 24 hours a day
    problems: dict[int, list[str]] = defaultdict(list)
    by_machine: dict[str, list[tuple[int, EventIn]]] = defaultdict(list)
    for row, event in events:
        by_machine[event.machine_code].append((row, event))

    for machine_code, items in by_machine.items():
        items.sort(key=lambda item: item[1].start_at)
        for (row_a, a), (row_b, b) in zip(items, items[1:]):
            if b.start_at < a.end_at:
                problems[row_b].append(f"overlaps the event in row {row_a} for {machine_code}")

        per_day: dict = defaultdict(float)
        for row, event in items:
            cursor = event.start_at
            while cursor < event.end_at:
                day_end = datetime.combine(cursor.date() + timedelta(days=1), datetime.min.time())
                chunk_end = min(day_end, event.end_at)
                per_day[cursor.date()] += (chunk_end - cursor).total_seconds() / 3600
                cursor = chunk_end
        for day, hours in per_day.items():
            if hours > 24.0001:
                for row, event in items:
                    if event.start_at.date() == day:
                        problems[row].append(f"{machine_code} would be booked {hours:.1f} hours on {day}")

        if db is not None and items:
            first = items[0][1].start_at
            last = max(event.end_at for _, event in items)
            stored = db.execute(
                select(Event.start_at, Event.end_at).where(
                    Event.machine_code == machine_code,
                    Event.start_at < last,
                    Event.end_at > first,
                )
            ).all()
            for row, event in items:
                for start_at, end_at in stored:
                    same = start_at == event.start_at and end_at == event.end_at
                    if not same and start_at < event.end_at and end_at > event.start_at:
                        problems[row].append(f"overlaps a stored event for {machine_code} at {start_at}")
                        break
    return problems


def validate_rows(kind: str, rows: list[dict], factory: FactoryConfig,
                  db: Session | None = None, first_row: int = 1) -> ValidationResult:
    # Validates raw rows, keeping good records and listing every rejected row with its reasons
    if kind not in RECORD_MODELS:
        raise ValueError(f"Unknown data type: {kind}")
    model = RECORD_MODELS[kind]
    result = ValidationResult(kind=kind)
    parsed: list[tuple[int, object]] = []

    for offset, raw in enumerate(rows):
        row = first_row + offset
        try:
            record = model.model_validate(raw)
        except ValidationError as exc:
            result.rejected.append(Rejected(row, _pydantic_errors(exc), _safe(raw)))
            continue
        errors = _check_record(kind, record, factory)
        if errors:
            result.rejected.append(Rejected(row, errors, _safe(raw)))
            continue
        parsed.append((row, record))

    if kind == "events":
        overlaps = _event_overlaps(parsed, db)
        kept = []
        for row, record in parsed:
            if row in overlaps:
                result.rejected.append(Rejected(row, overlaps[row], _safe(record.model_dump(mode="json"))))
            else:
                kept.append((row, record))
        parsed = kept

    result.valid = [record for _, record in parsed]
    if result.rejected:
        logger.warning("Rejected %s of %s %s rows", len(result.rejected), len(rows), kind)
        for item in result.rejected[:20]:
            logger.warning("  row %s: %s", item.row, "; ".join(item.errors))
    return result


def _safe(raw) -> dict:
    # Keeps a short, printable copy of a rejected row for the log
    if not isinstance(raw, dict):
        return {"value": str(raw)[:200]}
    return {str(k)[:40]: str(v)[:200] for k, v in list(raw.items())[:20]}
