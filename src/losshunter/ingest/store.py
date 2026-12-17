from dataclasses import dataclass

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from losshunter.ai.screen import screen_text
from losshunter.ingest.validation import ValidationResult
from losshunter.models import Bill, Event, MeterReading, ProductionCount, ShiftNote

CHUNK = 2000


@dataclass
class StoreResult:
    kind: str
    inserted: int
    skipped: int
    quarantined: int


def _bulk_insert(db: Session, table, rows: list[dict], conflict: list[str]) -> int:
    # Inserts rows in chunks, skipping any that already exist
    inserted = 0
    for start in range(0, len(rows), CHUNK):
        chunk = rows[start:start + CHUNK]
        stmt = insert(table).values(chunk).on_conflict_do_nothing(index_elements=conflict).returning(table.c.id)
        inserted += len(db.execute(stmt).all())
    return inserted


def store(db: Session, result: ValidationResult, source: str, extracted_by: str = "manual") -> StoreResult:
    # Saves validated records; shift notes and bills pass the safety screen first
    kind = result.kind
    records = [record.model_dump() for record in result.valid]
    quarantined = 0

    if kind == "events":
        rows = [{**r, "source": source} for r in records]
        inserted = _bulk_insert(db, Event.__table__, rows, ["machine_code", "start_at"])
    elif kind == "counts":
        rows = [{**r, "source": source} for r in records]
        inserted = _bulk_insert(db, ProductionCount.__table__, rows,
                                ["machine_code", "shift_date", "shift_code"])
    elif kind == "meter":
        rows = [{**r, "source": source} for r in records]
        inserted = _bulk_insert(db, MeterReading.__table__, rows, ["machine_code", "read_at"])
    elif kind == "notes":
        inserted = 0
        for r in records:
            screen = screen_text(r["text"])
            quarantined += screen.quarantined
            # Simulated history counts as already reviewed; notes from people or machines wait for a supervisor
            reviewed = source == "simulator" and not screen.quarantined
            db.add(ShiftNote(**{**r, "text": screen.clean_text}, screen_status=screen.status,
                             screen_reasons=screen.reasons, source=source,
                             review_status="approved" if reviewed else "pending"))
            inserted += 1
    elif kind == "bills":
        inserted = 0
        for r in records:
            screen = screen_text(r.get("raw_text", ""), max_length=20_000)
            quarantined += screen.quarantined
            values = {**r, "raw_text": screen.clean_text, "screen_status": screen.status,
                      "screen_reasons": screen.reasons, "source": source, "extracted_by": extracted_by}
            stmt = insert(Bill.__table__).values(values).on_conflict_do_update(
                index_elements=["period"],
                set_={key: values[key] for key in values if key != "period"},
            )
            db.execute(stmt)
            inserted += 1
    else:
        raise ValueError(f"Unknown data type: {kind}")

    db.commit()
    return StoreResult(kind, inserted, len(records) - inserted, quarantined)
