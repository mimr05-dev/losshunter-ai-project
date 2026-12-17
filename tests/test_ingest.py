import io

import pytest
from openpyxl import Workbook

from losshunter.factory import load_factory
from losshunter.ingest.files import FileFormatError, read_table
from losshunter.ingest.validation import validate_rows

FACTORY = load_factory()


def validate(kind, rows):
    return validate_rows(kind, rows, FACTORY, db=None)


def test_valid_event_accepted():
    result = validate("events", [{"machine_code": "M2-03", "start_at": "2026-12-01 07:00",
                                  "end_at": "2026-12-01 08:00", "state": "run"}])
    assert len(result.valid) == 1 and not result.rejected


@pytest.mark.parametrize("row, message", [
    ({"machine_code": "M9-99", "start_at": "2026-12-01 07:00", "end_at": "2026-12-01 08:00", "state": "run"},
     "unknown machine"),
    ({"machine_code": "M2-03", "start_at": "2026-12-01 08:00", "end_at": "2026-12-01 07:00", "state": "run"},
     "end_at must be after"),
    ({"machine_code": "M2-03", "start_at": "2026-12-01 00:00", "end_at": "2026-12-02 06:00", "state": "run"},
     "more than 24 hours"),
    ({"machine_code": "M2-03", "start_at": "2026-12-01 07:00", "end_at": "2026-12-01 08:00", "state": "dancing"},
     "state must be"),
    ({"machine_code": "M2-03", "start_at": "2026-12-01 07:00", "end_at": "2026-12-01 08:00", "state": "stop",
      "reason_code": "X-99"}, "unknown code"),
    ({"machine_code": "M2-03", "start_at": "not a date", "end_at": "2026-12-01 08:00", "state": "run"},
     "start_at"),
])
def test_impossible_events_rejected(row, message):
    result = validate("events", [row])
    assert not result.valid
    assert message in " ".join(result.rejected[0].errors)


def test_machine_running_30_hours_a_day_rejected():
    rows = [
        {"machine_code": "M1-01", "start_at": "2026-12-01 00:00", "end_at": "2026-12-01 20:00", "state": "run"},
        {"machine_code": "M1-01", "start_at": "2026-12-01 10:00", "end_at": "2026-12-02 00:00", "state": "run"},
    ]
    result = validate("events", rows)
    assert len(result.rejected) >= 1
    assert any("overlaps" in " ".join(r.errors) or "booked" in " ".join(r.errors) for r in result.rejected)


@pytest.mark.parametrize("row, message", [
    ({"machine_code": "M2-03", "shift_date": "2026-12-01", "shift_code": "A", "total_count": -5, "scrap_count": 0},
     "greater than or equal to 0"),
    ({"machine_code": "M2-03", "shift_date": "2026-12-01", "shift_code": "A", "total_count": 10, "scrap_count": 20},
     "scrap_count cannot be higher"),
    ({"machine_code": "M2-03", "shift_date": "2026-12-01", "shift_code": "A", "total_count": 50000,
      "scrap_count": 0}, "impossible in one shift"),
    ({"machine_code": "M2-03", "shift_date": "2026-12-01", "shift_code": "Z", "total_count": 10, "scrap_count": 0},
     "unknown shift"),
])
def test_impossible_counts_rejected(row, message):
    result = validate("counts", [row])
    assert not result.valid
    assert message in " ".join(result.rejected[0].errors)


def test_meter_reading_checks():
    rows = [
        {"machine_code": "M2-03", "read_at": "2026-12-01 07:00", "kwh": 15.2},
        {"machine_code": "M2-03", "read_at": "2026-12-01 07:10", "kwh": 15.2},
        {"machine_code": "M2-03", "read_at": "2026-12-01 07:30", "kwh": 5000},
        {"machine_code": "M2-03", "read_at": "2026-12-01 08:00", "kwh": -1},
    ]
    result = validate("meter", rows)
    assert len(result.valid) == 1
    assert len(result.rejected) == 3


def test_unknown_column_rejected():
    result = validate("counts", [{"machine_code": "M2-03", "shift_date": "2026-12-01", "shift_code": "A",
                                  "total_count": 10, "scrap_count": 0, "oee_override": 1}])
    assert result.rejected


def test_unrealistic_bill_rejected():
    result = validate("bills", [{"period": "2026-12", "kwh": 100, "amount_rm": 99999}])
    assert "not a realistic tariff" in " ".join(result.rejected[0].errors)


def test_note_on_wrong_line_rejected():
    result = validate("notes", [{"line_code": "L1", "machine_code": "M2-03", "shift_date": "2026-12-01",
                                 "shift_code": "A", "author": "x", "text": "hello"}])
    assert "is not on line L1" in " ".join(result.rejected[0].errors)


def test_sql_injection_text_is_just_data():
    result = validate("notes", [{"line_code": "L2", "machine_code": "", "shift_date": "2026-12-01",
                                 "shift_code": "A", "author": "x",
                                 "text": "'; DROP TABLE losses; -- Robert"}])
    assert len(result.valid) == 1


def test_read_csv_and_excel():
    csv_bytes = b"machine_code,read_at,kwh\nM2-03,2026-12-01 07:00:00,15.6\n\n"
    rows = read_table("meter.csv", csv_bytes, 100)
    assert rows == [{"machine_code": "M2-03", "read_at": "2026-12-01 07:00:00", "kwh": "15.6"}]

    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["Machine Code", "Read At", "kWh"])
    sheet.append(["M2-03", "2026-12-01 07:30:00", 15.9])
    buffer = io.BytesIO()
    workbook.save(buffer)
    rows = read_table("meter.xlsx", buffer.getvalue(), 100)
    assert rows[0]["machine_code"] == "M2-03" and rows[0]["kwh"] == 15.9


def test_bad_files_rejected():
    with pytest.raises(FileFormatError):
        read_table("data.exe", b"MZ", 100)
    with pytest.raises(FileFormatError):
        read_table("data.xlsx", b"not a zip", 100)
    with pytest.raises(FileFormatError):
        read_table("data.csv", b"a,b\n1,2,3\n", 100)
    with pytest.raises(FileFormatError):
        read_table("data.csv", b"a\n" + b"1\n" * 20, 10)
