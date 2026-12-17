import logging
import statistics
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from losshunter import calc
from losshunter.factory import FactoryConfig, load_factory
from losshunter.models import Event, Loss, MachineRow, MeterReading, ProductionCount, ShiftMetric

logger = logging.getLogger("losshunter.detect")


@dataclass
class LossCandidate:
    machine_code: str
    line_code: str
    loss_type: str
    shift_date: date
    shift_code: str | None
    start_at: datetime
    end_at: datetime
    minutes: float
    lost_parts: float
    kwh: float
    rm: float
    reason_code: str | None
    stop_count: int
    longest_stop_minutes: float = 0
    urgent_reasons: list[str] = field(default_factory=list)
    baseline_rm: float | None = None
    severity: str = "normal"


def sync_machines(db: Session, factory: FactoryConfig) -> None:
    # Keeps the machines table in step with factory.yaml
    codes = set()
    for line_code, machine in factory.machines():
        codes.add(machine.code)
        stmt = insert(MachineRow).values(code=machine.code, line_code=line_code, name=machine.name, active=True)
        db.execute(stmt.on_conflict_do_update(index_elements=["code"],
                                              set_={"line_code": line_code, "name": machine.name, "active": True}))
    for row in db.scalars(select(MachineRow)).all():
        if row.code not in codes:
            row.active = False
    db.commit()


def _load_machine_data(db: Session, machine_code: str, start: datetime, end: datetime):
    events = db.scalars(
        select(Event).where(Event.machine_code == machine_code, Event.start_at < end, Event.end_at > start)
        .order_by(Event.start_at)
    ).all()
    meter = db.execute(
        select(MeterReading.read_at, MeterReading.kwh).where(
            MeterReading.machine_code == machine_code,
            MeterReading.read_at >= start - timedelta(minutes=30),
            MeterReading.read_at < end,
        ).order_by(MeterReading.read_at)
    ).all()
    counts = {
        (c.shift_date, c.shift_code): c
        for c in db.scalars(select(ProductionCount).where(
            ProductionCount.machine_code == machine_code,
            ProductionCount.shift_date >= start.date() - timedelta(days=1),
            ProductionCount.shift_date <= end.date(),
        )).all()
    }
    return events, meter, counts


def _slot_energy(meter, events, window_start, window_end, factory: FactoryConfig, states: tuple[str, ...]):
    # kWh and RM used inside the window, and the part of it used while in the given states
    total_kwh = total_rm = state_kwh = state_rm = 0.0
    for read_at, kwh in meter:
        slot_end = read_at + timedelta(minutes=30)
        inside = calc.overlap_minutes(read_at, slot_end, window_start, window_end)
        if inside <= 0:
            continue
        share = inside / 30
        rate = factory.tariff.rate_at(read_at)
        total_kwh += kwh * share
        total_rm += kwh * share * rate
        state_min = 0.0
        for event in events:
            if event.state in states and not event.planned:
                state_min += calc.overlap_minutes(event.start_at, event.end_at,
                                                  max(read_at, window_start), min(slot_end, window_end))
        if state_min:
            state_kwh += kwh * state_min / 30
            state_rm += kwh * state_min / 30 * rate
    return total_kwh, total_rm, state_kwh, state_rm


def compute_period(db: Session, start_day: date, end_day: date,
                   factory: FactoryConfig | None = None) -> tuple[list[ShiftMetric], list[LossCandidate]]:
    # Calculates OEE per machine and shift, and the money lost to each loss type
    factory = factory or load_factory()
    metrics: list[ShiftMetric] = []
    losses: list[LossCandidate] = []
    first_shift = factory.shifts[0]

    for line_code, machine in factory.machines():
        span_start, _ = first_shift.window(start_day)
        span_end = first_shift.window(end_day)[0] + timedelta(days=1)
        events, meter, counts = _load_machine_data(db, machine.code, span_start, span_end)
        day = start_day
        while day <= end_day:
            day_start, _ = first_shift.window(day)
            day_end = day_start + timedelta(days=1)
            day_events = [e for e in events if e.start_at < day_end and e.end_at > day_start]
            if factory.is_working_day(day):
                for shift in factory.shifts:
                    metric, shift_losses = _shift(machine, line_code, day, shift, day_events, meter,
                                                  counts.get((day, shift.code)), factory)
                    if metric is not None:
                        metrics.append(metric)
                        losses += shift_losses
            else:
                idle = _idle_day(machine, line_code, day, day_start, day_end, day_events, meter, factory)
                if idle is not None:
                    losses.append(idle)
            day += timedelta(days=1)
    return metrics, losses


def _shift(machine, line_code, day, shift, day_events, meter, count, factory: FactoryConfig):
    start, end = shift.window(day)
    events = [e for e in day_events if e.start_at < end and e.end_at > start]
    if count is None and not events:
        return None, []

    minutes = calc.state_minutes(events, start, end)
    planned_stops = sum(value for key, value in minutes.items() if key.startswith("planned_"))
    changeover_minutes = minutes.get("changeover", 0.0)
    changeover_allowance = calc.changeover_allowance(events, start, end, machine.standard_changeover_minutes)
    planned_minutes = shift.length_minutes - max(planned_stops, float(shift.break_minutes)) - changeover_allowance
    downtime = minutes.get("stop", 0.0) + changeover_minutes - changeover_allowance
    total = count.total_count if count else 0
    scrap = count.scrap_count if count else 0
    good = total - scrap

    result = calc.calculate_oee(planned_minutes, downtime, machine.ideal_cycle_minutes, total, good)
    bad_reason = result.bad_data_reason
    if count is None:
        bad_reason = "No production count for this shift"
    elif not events:
        bad_reason = "No machine events for this shift"
    run_minutes = max(0.0, planned_minutes - downtime)

    kwh, cost_rm, down_kwh, down_rm = _slot_energy(meter, events, start, end, factory, ("stop",))
    if changeover_minutes > 0:
        _, _, co_kwh, co_rm = _slot_energy(meter, events, start, end, factory, ("changeover",))
        excess_share = (changeover_minutes - changeover_allowance) / changeover_minutes
        down_kwh += co_kwh * excess_share
        down_rm += co_rm * excess_share
    metric = ShiftMetric(
        machine_code=machine.code, line_code=line_code, shift_date=day, shift_code=shift.code,
        planned_minutes=round(planned_minutes, 2), downtime_minutes=round(downtime, 2),
        run_minutes=round(run_minutes, 2), total_count=total, good_count=good, scrap_count=scrap,
        availability=result.availability, performance=result.performance, quality=result.quality,
        oee=result.oee, kwh=round(kwh, 3), energy_cost_rm=round(cost_rm, 2),
        kwh_per_good_unit=calc.energy_per_good_unit(kwh, good),
        bad_data=bad_reason is not None, bad_data_reason=bad_reason,
    )

    reason_minutes: dict[str, float] = defaultdict(float)
    stop_count = 0
    longest = 0.0
    for event in events:
        if event.state in calc.DOWN_STATES and not event.planned:
            overlap = calc.overlap_minutes(event.start_at, event.end_at, start, end)
            if event.state == "changeover":
                overlap = max(0.0, overlap - machine.standard_changeover_minutes)
            if overlap <= 0:
                continue
            reason_minutes[event.reason_code or "unspecified"] += overlap
            stop_count += 1
            longest = max(longest, overlap)
    top_reason = max(reason_minutes, key=reason_minutes.get) if reason_minutes else None

    losses = []
    common = dict(machine_code=machine.code, line_code=line_code, shift_date=day, shift_code=shift.code,
                  start_at=start, end_at=end)
    if downtime > 0.5:
        amount = calc.downtime_loss(downtime, machine.ideal_cycle_minutes, machine.profit_per_part_rm)
        losses.append(LossCandidate(loss_type="downtime", minutes=round(downtime, 1),
                                    lost_parts=round(amount.lost_parts, 1), kwh=round(down_kwh, 2),
                                    rm=round(amount.rm + down_rm, 2), reason_code=top_reason,
                                    stop_count=stop_count, longest_stop_minutes=round(longest, 1), **common))
    if count is not None and not result.bad_data:
        slow = calc.slow_running_loss(run_minutes, machine.ideal_cycle_minutes, total, machine.profit_per_part_rm)
        if slow.lost_parts > 0:
            slow_minutes = slow.lost_parts * machine.ideal_cycle_minutes
            losses.append(LossCandidate(loss_type="slow_running", minutes=round(slow_minutes, 1),
                                        lost_parts=round(slow.lost_parts, 1), kwh=0.0, rm=round(slow.rm, 2),
                                        reason_code=None, stop_count=0, **common))
        if scrap > 0:
            amount = calc.scrap_loss(scrap, machine.profit_per_part_rm, machine.material_cost_per_part_rm)
            losses.append(LossCandidate(loss_type="scrap", minutes=0.0, lost_parts=float(scrap), kwh=0.0,
                                        rm=round(amount.rm, 2), reason_code=None, stop_count=0, **common))
    return metric, losses


def _idle_day(machine, line_code, day, start, end, events, meter, factory: FactoryConfig):
    # Energy used on a non-working day above the machine's standby draw
    if not meter:
        return None
    kwh = rm = 0.0
    hours = 0.0
    for read_at, slot_kwh in meter:
        inside = calc.overlap_minutes(read_at, read_at + timedelta(minutes=30), start, end)
        if inside <= 0:
            continue
        share = inside / 30
        not_producing = calc.not_producing_fraction(events, read_at) if events else 1.0
        kwh += slot_kwh * share * not_producing
        rm += slot_kwh * share * not_producing * factory.tariff.rate_at(read_at)
        hours += inside / 60 * not_producing
    idle_kwh = calc.idle_energy_kwh(kwh, hours, machine.standby_kw)
    if idle_kwh <= 0 or kwh <= 0:
        return None
    idle_rm = rm * idle_kwh / kwh
    states = sorted({e.state for e in events}) if events else ["no events"]
    return LossCandidate(machine_code=machine.code, line_code=line_code, loss_type="idle_energy",
                         shift_date=day, shift_code=None, start_at=start, end_at=end, minutes=round(hours * 60, 1),
                         lost_parts=0.0, kwh=round(idle_kwh, 2), rm=round(idle_rm, 2),
                         reason_code=",".join(states)[:32], stop_count=0)


def _median_before(items: list[LossCandidate], day: date, days: int) -> float | None:
    window_start = day - timedelta(days=days)
    previous = [h.rm for h in items if window_start <= h.shift_date < day]
    return round(statistics.median(previous), 2) if len(previous) >= 5 else None


def score(candidates: list[LossCandidate], history: list[LossCandidate], factory: FactoryConfig) -> None:
    # Compares each loss with the machine's baseline and marks urgent or abnormal ones
    limits = factory.alerts
    by_machine: dict[tuple[str, str], list[LossCandidate]] = defaultdict(list)
    by_reason: dict[tuple[str, str, str | None], list[LossCandidate]] = defaultdict(list)
    for item in history:
        by_machine[(item.machine_code, item.loss_type)].append(item)
        by_reason[(item.machine_code, item.loss_type, item.reason_code)].append(item)
    shift_totals: dict[tuple, float] = defaultdict(float)
    for item in candidates:
        if item.shift_code:
            shift_totals[(item.machine_code, item.shift_date, item.shift_code)] += item.rm

    for item in candidates:
        item.baseline_rm = _median_before(by_machine[(item.machine_code, item.loss_type)],
                                          item.shift_date, limits.baseline_days)
        reason_baseline = _median_before(by_reason[(item.machine_code, item.loss_type, item.reason_code)],
                                         item.shift_date, limits.baseline_days)
        reasons = []
        if item.loss_type == "downtime" and item.longest_stop_minutes >= limits.long_stop_minutes:
            reasons.append(f"stop of {item.longest_stop_minutes:.0f} min is longer than "
                           f"{limits.long_stop_minutes} min")
        if item.loss_type == "downtime" and item.shift_code:
            total = shift_totals[(item.machine_code, item.shift_date, item.shift_code)]
            if total >= limits.shift_loss_rm:
                reasons.append(f"shift loss RM{total:,.2f} is above the RM{limits.shift_loss_rm:,.0f} limit")
        if item.baseline_rm is not None and item.loss_type != "idle_energy" \
                and item.rm >= limits.baseline_min_rm \
                and item.rm >= item.baseline_rm * limits.baseline_multiplier:
            reasons.append(f"RM{item.rm:,.2f} is {item.rm / max(item.baseline_rm, 0.01):.1f}x the "
                           f"machine's baseline of RM{item.baseline_rm:,.2f}")
        item.urgent_reasons = reasons
        if reasons:
            item.severity = "urgent"
        elif reason_baseline is not None and item.rm >= max(reason_baseline * 2, limits.analyse_min_rm):
            item.severity = "abnormal"
        else:
            item.severity = "normal"


def needs_analysis(item: LossCandidate, factory: FactoryConfig) -> bool:
    # Sends urgent and abnormal losses, and large downtime or idle-energy losses, to the cause finder
    if item.severity != "normal":
        return True
    if item.loss_type == "downtime":
        return item.rm >= factory.alerts.analyse_min_rm
    if item.loss_type == "idle_energy":
        return item.rm >= factory.alerts.analyse_min_idle_rm
    return False


def save(db: Session, metrics: list[ShiftMetric], candidates: list[LossCandidate],
         factory: FactoryConfig) -> int:
    # Upserts metrics and losses; analysis and decisions already made are kept
    for metric in metrics:
        db.execute(delete(ShiftMetric).where(ShiftMetric.machine_code == metric.machine_code,
                                             ShiftMetric.shift_date == metric.shift_date,
                                             ShiftMetric.shift_code == metric.shift_code))
    db.add_all(metrics)
    saved = 0
    for item in candidates:
        if item.rm < factory.alerts.min_loss_rm:
            continue
        needs_ai = needs_analysis(item, factory)
        values = dict(
            machine_code=item.machine_code, line_code=item.line_code, loss_type=item.loss_type,
            shift_date=item.shift_date, shift_code=item.shift_code, start_at=item.start_at, end_at=item.end_at,
            minutes=item.minutes, lost_parts=item.lost_parts, kwh=item.kwh, rm=item.rm,
            baseline_rm=item.baseline_rm, reason_code=item.reason_code, stop_count=item.stop_count,
            severity=item.severity, urgent_reasons=item.urgent_reasons,
            analysis_status="pending" if needs_ai else "skipped",
        )
        stmt = insert(Loss).values(**values)
        update = {key: values[key] for key in ("minutes", "lost_parts", "kwh", "rm", "baseline_rm",
                                               "reason_code", "stop_count", "severity", "urgent_reasons")}
        db.execute(stmt.on_conflict_do_update(constraint="uq_loss_machine_type_start", set_=update))
        saved += 1
    db.commit()
    return saved


def run_detection(db: Session, start_day: date, end_day: date) -> dict:
    # Calculates metrics and losses for the period, using earlier days for the baseline
    factory = load_factory()
    sync_machines(db, factory)
    history_start = start_day - timedelta(days=factory.alerts.baseline_days)
    metrics, candidates = compute_period(db, history_start, end_day, factory)
    score(candidates, candidates, factory)
    in_period = [c for c in candidates if c.shift_date >= start_day]
    period_metrics = [m for m in metrics if m.shift_date >= start_day]
    saved = save(db, period_metrics, in_period, factory)
    urgent = sum(1 for c in in_period if c.severity == "urgent" and c.rm >= factory.alerts.min_loss_rm)
    logger.info("Detection %s to %s: %s metrics, %s losses, %s urgent", start_day, end_day,
                len(period_metrics), saved, urgent)
    return {"metrics": len(period_metrics), "losses": saved, "urgent": urgent}
