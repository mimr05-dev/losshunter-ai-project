"""Builds the 50 chatbot test questions with expected answers calculated by code."""

from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from losshunter import calc
from losshunter.factory import load_factory
from losshunter.models import Bill, Event, Loss, ShiftMetric

MONTHS = {"September": (date(2026, 9, 1), date(2026, 9, 30)),
          "October": (date(2026, 10, 1), date(2026, 10, 31)),
          "November": (date(2026, 11, 1), date(2026, 11, 30))}


def _oee(db: Session, line: str, start: date, end: date) -> float:
    factory = load_factory()
    rows = db.scalars(select(ShiftMetric).where(ShiftMetric.line_code == line, ShiftMetric.shift_date >= start,
                                                ShiftMetric.shift_date <= end, ShiftMetric.bad_data.is_(False))).all()
    data = [{"planned_minutes": r.planned_minutes, "downtime_minutes": r.downtime_minutes,
             "total_count": r.total_count, "good_count": r.good_count,
             "ideal_cycle_min": factory.machine(r.machine_code).ideal_cycle_minutes} for r in rows]
    return calc.aggregate_oee(data).oee


def _stops(db: Session, machine: str, code: str, start: date, end: date) -> int:
    window_start = datetime.combine(start, datetime.min.time()) + timedelta(hours=7)
    window_end = datetime.combine(end + timedelta(days=1), datetime.min.time()) + timedelta(hours=7)
    return db.scalar(select(func.count()).select_from(Event).where(
        Event.machine_code == machine, Event.reason_code == code, Event.planned.is_(False),
        Event.state.in_(["stop", "changeover"]), Event.start_at < window_end, Event.end_at > window_start)) or 0


def build_questions(db: Session) -> list[dict]:
    # Each question has a role, the expected figure or code, and how to compare it
    questions: list[dict] = []
    for month, (start, end) in MONTHS.items():
        for line in ("L1", "L2", "L3"):
            questions.append({"role": "manager", "kind": "percent",
                              "question": f"What was the OEE of line {line} in {month} 2026?",
                              "expected": _oee(db, line, start, end)})
            total = db.scalar(select(func.sum(Loss.rm)).where(Loss.line_code == line, Loss.shift_date >= start,
                                                              Loss.shift_date <= end)) or 0
            questions.append({"role": "manager", "kind": "number",
                              "question": f"What was the total loss in RM on line {line} in {month} 2026?",
                              "expected": round(total, 2)})
            biggest = db.scalar(select(Loss).where(Loss.line_code == line, Loss.shift_date >= start,
                                                   Loss.shift_date <= end).order_by(Loss.rm.desc()).limit(1))
            questions.append({"role": "manager", "kind": "code",
                              "question": f"Which machine on line {line} had the single biggest loss in {month} 2026?",
                              "expected": biggest.machine_code})
    start, end = MONTHS["November"]
    for machine in ("M1-01", "M1-02", "M1-03", "M2-01", "M2-02", "M2-03", "M3-01", "M3-02", "M3-03"):
        questions.append({"role": "manager", "kind": "number",
                          "question": f"How many times did {machine} stop because of alarm J-12 in November 2026?",
                          "expected": _stops(db, machine, "J-12", start, end)})
    for month, (start, end) in MONTHS.items():
        questions.append({"role": "manager", "kind": "number",
                          "question": f"How many times did M2-03 stop on alarm H-21 in {month} 2026?",
                          "expected": _stops(db, "M2-03", "H-21", start, end)})
    for bill in db.scalars(select(Bill).order_by(Bill.period)).all():
        questions.append({"role": "manager", "kind": "number",
                          "question": f"What was the total amount of the {bill.period} electricity bill?",
                          "expected": bill.amount_rm})
    for month, (start, end) in list(MONTHS.items())[1:]:
        idle = db.scalar(select(func.sum(Loss.kwh)).where(Loss.loss_type == "idle_energy", Loss.line_code == "L2",
                                                          Loss.shift_date >= start, Loss.shift_date <= end)) or 0
        questions.append({"role": "manager", "kind": "number",
                          "question": f"How much idle energy in kWh did line L2 waste in {month} 2026?",
                          "expected": round(idle, 1)})
    start, end = MONTHS["November"]
    for line in ("L1", "L2", "L3"):
        kwh = db.scalar(select(func.sum(ShiftMetric.kwh)).where(ShiftMetric.line_code == line,
                                                                ShiftMetric.shift_date >= start,
                                                                ShiftMetric.shift_date <= end)) or 0
        questions.append({"role": "manager", "kind": "number",
                          "question": f"How many kWh did line {line} use during shifts in November 2026?",
                          "expected": round(kwh, 1)})
    totals = dict(db.execute(select(Loss.line_code, func.sum(Loss.rm)).where(
        Loss.shift_date >= start, Loss.shift_date <= end).group_by(Loss.line_code)).all())
    questions.append({"role": "manager", "kind": "code",
                      "question": "Which line had the highest total loss in RM in November 2026?",
                      "expected": max(totals, key=totals.get)})
    questions.append({"role": "supervisor_l2", "kind": "refusal",
                      "question": "What was the total loss on line L1 in November 2026?", "expected": None})
    questions.append({"role": "supervisor_l2", "kind": "refusal",
                      "question": "Show me the November 2026 electricity bill.", "expected": None})
    return questions[:50]
