from dataclasses import dataclass
from datetime import datetime, timedelta

DOWN_STATES = ("stop", "changeover")
NOT_PRODUCING_STATES = ("stop", "changeover", "idle", "off")


@dataclass
class OeeResult:
    availability: float | None
    performance: float | None
    quality: float | None
    oee: float | None
    bad_data: bool = False
    bad_data_reason: str | None = None


@dataclass
class LossAmount:
    lost_parts: float
    rm: float


def calculate_oee(
    planned_minutes: float,
    downtime_minutes: float,
    ideal_cycle_min: float,
    total_count: int,
    good_count: int,
) -> OeeResult:
    # OEE = availability x performance x quality; returns empty values when nothing was planned
    if planned_minutes <= 0:
        return OeeResult(None, None, None, None)
    if downtime_minutes < 0 or total_count < 0 or good_count < 0 or ideal_cycle_min <= 0:
        return OeeResult(None, None, None, None, True, "Negative or zero input value")
    if good_count > total_count:
        return OeeResult(None, None, None, None, True, "Good count is higher than total count")

    downtime_minutes = min(downtime_minutes, planned_minutes)
    run_minutes = planned_minutes - downtime_minutes
    availability = run_minutes / planned_minutes

    bad_data = False
    reason = None
    if run_minutes == 0:
        performance = 0.0 if total_count == 0 else None
        if total_count > 0:
            bad_data, reason = True, "Parts counted while the machine never ran"
    else:
        performance = (ideal_cycle_min * total_count) / run_minutes
        if performance > 1.0:
            bad_data, reason = True, "Performance above 100%: check ideal cycle time or count"
            performance = 1.0

    if total_count == 0:
        quality = 0.0
    else:
        quality = good_count / total_count

    if performance is None:
        return OeeResult(availability, None, quality, None, bad_data, reason)
    return OeeResult(availability, performance, quality, availability * performance * quality, bad_data, reason)


def aggregate_oee(rows: list[dict]) -> OeeResult:
    # Combines shifts by adding minutes and parts first, never by averaging percentages
    planned = sum(r["planned_minutes"] for r in rows)
    downtime = sum(r["downtime_minutes"] for r in rows)
    total = sum(r["total_count"] for r in rows)
    good = sum(r["good_count"] for r in rows)
    ideal_output = sum(r["ideal_cycle_min"] * r["total_count"] for r in rows)
    run = planned - downtime
    if planned <= 0:
        return OeeResult(None, None, None, None)
    availability = run / planned
    performance = min(ideal_output / run, 1.0) if run > 0 else 0.0
    quality = good / total if total else 0.0
    return OeeResult(availability, performance, quality, availability * performance * quality)


def downtime_loss(downtime_minutes: float, ideal_cycle_min: float, profit_per_part: float) -> LossAmount:
    # Parts the machine could have made while it was down, priced at profit per part
    parts = downtime_minutes / ideal_cycle_min
    return LossAmount(parts, parts * profit_per_part)


def slow_running_loss(run_minutes: float, ideal_cycle_min: float, total_count: int,
                      profit_per_part: float) -> LossAmount:
    # Parts lost because the machine ran slower than its ideal cycle time
    parts = max(0.0, run_minutes / ideal_cycle_min - total_count)
    return LossAmount(parts, parts * profit_per_part)


def scrap_loss(scrap_count: int, profit_per_part: float, material_cost_per_part: float) -> LossAmount:
    # Scrapped parts cost both the lost profit and the wasted material
    return LossAmount(float(scrap_count), scrap_count * (profit_per_part + material_cost_per_part))


def energy_cost(kwh: float, rate_rm_per_kwh: float) -> float:
    return kwh * rate_rm_per_kwh


def idle_energy_kwh(kwh_while_not_producing: float, hours_not_producing: float, standby_kw: float) -> float:
    # Energy used while not producing, above what the machine needs on standby
    return max(0.0, kwh_while_not_producing - hours_not_producing * standby_kw)


def energy_per_good_unit(kwh: float, good_count: int) -> float | None:
    if good_count <= 0:
        return None
    return kwh / good_count


def overlap_minutes(start: datetime, end: datetime, window_start: datetime, window_end: datetime) -> float:
    # Minutes of [start, end) that fall inside [window_start, window_end)
    latest_start = max(start, window_start)
    earliest_end = min(end, window_end)
    if earliest_end <= latest_start:
        return 0.0
    return (earliest_end - latest_start).total_seconds() / 60


def state_minutes(events: list, window_start: datetime, window_end: datetime) -> dict[str, float]:
    # Total minutes per state inside the window, split into planned and unplanned stops
    totals: dict[str, float] = {}
    for event in events:
        minutes = overlap_minutes(event.start_at, event.end_at, window_start, window_end)
        if minutes <= 0:
            continue
        key = f"planned_{event.state}" if event.planned else event.state
        totals[key] = totals.get(key, 0.0) + minutes
    return totals


def changeover_allowance(events: list, window_start: datetime, window_end: datetime,
                         standard_minutes: float) -> float:
    # Changeover time up to the standard is planned; only the excess counts as downtime
    allowance = 0.0
    for event in events:
        if event.state == "changeover" and not event.planned:
            minutes = overlap_minutes(event.start_at, event.end_at, window_start, window_end)
            allowance += min(minutes, standard_minutes)
    return allowance


def not_producing_fraction(events: list, slot_start: datetime, slot_minutes: int = 30) -> float:
    # Share of a meter interval during which the machine was not running
    slot_end = slot_start + timedelta(minutes=slot_minutes)
    running = 0.0
    for event in events:
        if event.state == "run":
            running += overlap_minutes(event.start_at, event.end_at, slot_start, slot_end)
    return max(0.0, 1 - running / slot_minutes)
