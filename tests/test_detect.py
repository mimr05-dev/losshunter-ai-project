from datetime import date

import pytest
from sqlalchemy import func, select

from losshunter.models import Bill, Loss, ShiftMetric, ShiftNote
from losshunter.reports import build_monthly
from losshunter.simulator import LEFT_ON_SUNDAYS

pytestmark = pytest.mark.db


def test_every_working_shift_has_metrics(db):
    # 78 working days x 3 shifts x 9 machines
    assert db.scalar(select(func.count()).select_from(ShiftMetric)) == 78 * 3 * 9
    assert db.scalar(select(func.count()).select_from(ShiftMetric).where(ShiftMetric.bad_data.is_(True))) == 0


def test_sudden_jump_is_urgent(db):
    loss = db.scalar(select(Loss).where(Loss.machine_code == "M3-02", Loss.shift_date == date(2026, 11, 24),
                                        Loss.shift_code == "A", Loss.loss_type == "downtime"))
    assert loss.severity == "urgent"
    assert loss.minutes == 300
    assert loss.reason_code == "M-05"
    assert any("longer than 120 min" in r for r in loss.urgent_reasons)


def test_recurring_alarm_losses_go_to_the_cause_finder(db):
    losses = db.scalars(select(Loss).where(Loss.machine_code == "M2-03", Loss.reason_code == "H-21",
                                           Loss.loss_type == "downtime")).all()
    assert len(losses) >= 12
    assert all(l.analysis_status != "skipped" for l in losses)


def test_weekend_left_on_shows_as_idle_energy(db):
    days = db.scalars(select(Loss.shift_date).where(Loss.loss_type == "idle_energy",
                                                    Loss.line_code == "L2").distinct()).all()
    assert sorted(days) == LEFT_ON_SUNDAYS
    other_lines = db.scalar(select(func.count()).select_from(Loss).where(
        Loss.loss_type == "idle_energy", Loss.line_code != "L2"))
    assert other_lines == 0


def test_slow_changeovers_in_november(db):
    def excess(month_start, month_end):
        return db.scalar(select(func.avg(Loss.minutes)).where(
            Loss.line_code == "L1", Loss.reason_code == "changeover", Loss.loss_type == "downtime",
            Loss.shift_date >= month_start, Loss.shift_date <= month_end)) or 0
    assert excess(date(2026, 11, 1), date(2026, 11, 30)) > 15
    assert excess(date(2026, 10, 1), date(2026, 10, 31)) < 10


def test_injection_notes_and_bill_are_quarantined(db):
    notes = db.scalars(select(ShiftNote).where(ShiftNote.screen_status == "quarantined")).all()
    assert len(notes) == 2
    bill = db.scalar(select(Bill).where(Bill.period == "2026-10"))
    assert bill.screen_status == "quarantined"
    assert bill.amount_rm > 0


def test_monthly_report_ranks_planted_problems_on_top(db):
    report = build_monthly(db, 2026, 11)
    top = report.content["top_losses"][:5]
    keys = {(item["code"], item["loss_type"], item["reason_code"]) for item in top}
    assert ("L1", "downtime", "changeover") in keys
    assert ("M2-03", "downtime", "H-21") in keys
    assert ("M3-02", "downtime", "M-05") in keys
    assert ("L2", "idle_energy", None) in keys
    assert "LossHunter monthly loss report: November 2026" in report.text
    assert report.content["chronic_losses"]
