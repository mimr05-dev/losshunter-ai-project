from datetime import datetime
from types import SimpleNamespace

import pytest

from losshunter import calc


def event(start, end, state, planned=False, reason=None):
    return SimpleNamespace(start_at=datetime.fromisoformat(start), end_at=datetime.fromisoformat(end),
                           state=state, planned=planned, reason_code=reason)


# Hand-worked case 1: 450 planned min, 60 min down, 0.5 min cycle, 700 parts, 35 scrap
def test_oee_normal_shift():
    result = calc.calculate_oee(
        planned_minutes=450,
        downtime_minutes=60,
        ideal_cycle_min=0.5,
        total_count=700,
        good_count=665,
    )
    assert round(result.availability, 3) == 0.867
    assert round(result.performance, 3) == 0.897
    assert round(result.quality, 3) == 0.950
    assert round(result.oee, 3) == 0.739
    assert result.bad_data is False


# Hand-worked case 1 cross-check: 665 good parts out of a possible 900
def test_oee_matches_good_parts_over_possible_parts():
    result = calc.calculate_oee(450, 60, 0.5, 700, 665)
    assert round(result.oee, 3) == round(665 / 900, 3)


# Hand-worked case 2: no downtime, ideal speed, no scrap gives 100%
def test_oee_perfect_shift():
    result = calc.calculate_oee(450, 0, 0.5, 900, 900)
    assert result.availability == 1.0
    assert result.performance == 1.0
    assert result.quality == 1.0
    assert result.oee == 1.0


# Hand-worked case 3: down the whole shift gives 0%
def test_oee_down_whole_shift():
    result = calc.calculate_oee(450, 450, 0.5, 0, 0)
    assert result.availability == 0.0
    assert result.oee == 0.0
    assert result.bad_data is False


# Hand-worked case 4: nothing planned is skipped, not a division by zero
def test_oee_no_planned_time_is_skipped():
    result = calc.calculate_oee(0, 0, 0.5, 0, 0)
    assert result.oee is None
    assert result.availability is None


# Hand-worked case 5: 1000 parts in 390 run minutes at 0.5 min is 128%, capped and flagged
def test_oee_performance_above_100_is_flagged_and_capped():
    result = calc.calculate_oee(450, 60, 0.5, 1000, 990)
    assert result.bad_data is True
    assert "Performance above 100%" in result.bad_data_reason
    assert result.performance == 1.0


def test_oee_good_above_total_is_bad_data():
    result = calc.calculate_oee(450, 60, 0.5, 100, 120)
    assert result.bad_data is True
    assert result.oee is None


def test_oee_negative_input_is_bad_data():
    result = calc.calculate_oee(450, -5, 0.5, 100, 90)
    assert result.bad_data is True


def test_parts_counted_with_no_run_time_is_bad_data():
    result = calc.calculate_oee(450, 450, 0.5, 50, 50)
    assert result.bad_data is True
    assert result.oee is None


# Hand-worked case 6: 60 min down at 0.5 min per part and RM2 per part = 120 parts, RM240
def test_downtime_loss_in_ringgit():
    amount = calc.downtime_loss(60, 0.5, 2.0)
    assert amount.lost_parts == 120
    assert amount.rm == 240


# Hand-worked case 7: 390 run min could make 780 parts; 700 made, so 80 parts and RM160 lost
def test_slow_running_loss_in_ringgit():
    amount = calc.slow_running_loss(390, 0.5, 700, 2.0)
    assert amount.lost_parts == 80
    assert amount.rm == 160


def test_slow_running_never_negative():
    amount = calc.slow_running_loss(390, 0.5, 800, 2.0)
    assert amount.lost_parts == 0
    assert amount.rm == 0


# Hand-worked case 8: 35 scrap x (RM2 profit + RM0.80 material) = RM98
def test_scrap_loss_includes_material():
    amount = calc.scrap_loss(35, 2.0, 0.8)
    assert amount.rm == pytest.approx(98.0)


# Hand-worked case 9: 15 kW for 60 min at RM0.50 per kWh = RM7.50
def test_energy_cost_during_downtime():
    assert calc.energy_cost(15 * 1.0, 0.50) == pytest.approx(7.50)


# Hand-worked case 10: 480 kWh over 24 idle hours with 1 kW standby leaves 456 kWh wasted
def test_idle_energy_above_standby():
    assert calc.idle_energy_kwh(480, 24, 1.0) == pytest.approx(456)
    assert calc.idle_energy_kwh(20, 24, 1.0) == 0


def test_energy_per_good_unit():
    assert calc.energy_per_good_unit(130, 650) == pytest.approx(0.2)
    assert calc.energy_per_good_unit(130, 0) is None


# Two shifts of different lengths must be combined by minutes and parts, not averaged
def test_aggregate_adds_minutes_and_parts_first():
    rows = [
        {"planned_minutes": 450, "downtime_minutes": 60, "total_count": 700, "good_count": 665,
         "ideal_cycle_min": 0.5},
        {"planned_minutes": 210, "downtime_minutes": 0, "total_count": 420, "good_count": 420,
         "ideal_cycle_min": 0.5},
    ]
    combined = calc.aggregate_oee(rows)
    assert round(combined.oee, 4) == round((665 + 420) / (660 / 0.5), 4)
    averaged = (calc.calculate_oee(450, 60, 0.5, 700, 665).oee + 1.0) / 2
    assert round(combined.oee, 4) != round(averaged, 4)


def test_overlap_minutes():
    a = datetime(2026, 11, 3, 7, 0)
    b = datetime(2026, 11, 3, 8, 0)
    assert calc.overlap_minutes(a, b, datetime(2026, 11, 3, 7, 30), datetime(2026, 11, 3, 9, 0)) == 30
    assert calc.overlap_minutes(a, b, datetime(2026, 11, 3, 9, 0), datetime(2026, 11, 3, 10, 0)) == 0


def test_state_minutes_splits_planned_stops():
    events = [
        event("2026-11-03 07:00", "2026-11-03 10:00", "run"),
        event("2026-11-03 10:00", "2026-11-03 10:30", "idle", planned=True, reason="break"),
        event("2026-11-03 10:30", "2026-11-03 11:15", "stop", reason="H-21"),
        event("2026-11-03 11:15", "2026-11-03 15:00", "run"),
    ]
    minutes = calc.state_minutes(events, datetime(2026, 11, 3, 7), datetime(2026, 11, 3, 15))
    assert minutes["planned_idle"] == 30
    assert minutes["stop"] == 45
    assert minutes["run"] == 405


# A 54-minute changeover against a 30-minute standard: 30 planned, 24 counted as downtime
def test_changeover_allowance():
    events = [event("2026-11-03 07:00", "2026-11-03 07:54", "changeover", reason="changeover")]
    allowance = calc.changeover_allowance(events, datetime(2026, 11, 3, 7), datetime(2026, 11, 3, 15), 30)
    assert allowance == 30


def test_not_producing_fraction():
    events = [event("2026-11-03 07:00", "2026-11-03 07:20", "run"),
              event("2026-11-03 07:20", "2026-11-03 07:30", "stop")]
    assert calc.not_producing_fraction(events, datetime(2026, 11, 3, 7)) == pytest.approx(1 / 3)
