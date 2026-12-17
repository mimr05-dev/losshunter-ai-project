import json
from dataclasses import asdict, dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from losshunter.config import settings
from losshunter.factory import load_factory
from losshunter.ingest.store import store
from losshunter.ingest.validation import validate_rows


@dataclass
class IngestSummary:
    kind: str
    source: str
    received: int
    inserted: int
    skipped: int
    rejected: int
    quarantined: int
    errors: list[dict]


def log_rejections(kind: str, source: str, rejected: list) -> None:
    # Appends rejected rows to data/rejected/<date>.jsonl so nothing is dropped silently
    if not rejected:
        return
    folder = settings.data_dir / "rejected"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{datetime.now():%Y-%m-%d}.jsonl"
    with path.open("a", encoding="utf-8") as handle:
        for item in rejected:
            line = {"at": datetime.now().isoformat(timespec="seconds"), "kind": kind,
                    "source": source, **asdict(item)}
            handle.write(json.dumps(line, default=str) + "\n")


def ingest_rows(db: Session, kind: str, rows: list[dict], source: str,
                extracted_by: str = "manual", first_row: int = 1) -> IngestSummary:
    # Validates, stores and logs one batch of rows from any adapter
    factory = load_factory()
    result = validate_rows(kind, rows, factory, db, first_row=first_row)
    log_rejections(kind, source, result.rejected)
    saved = store(db, result, source, extracted_by=extracted_by)
    errors = [{"row": item.row, "errors": item.errors} for item in result.rejected[:100]]
    return IngestSummary(
        kind=kind,
        source=source,
        received=len(rows),
        inserted=saved.inserted,
        skipped=saved.skipped,
        rejected=len(result.rejected),
        quarantined=saved.quarantined,
        errors=errors,
    )
