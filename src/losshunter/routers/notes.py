from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from losshunter.audit import audit
from losshunter.auth.deps import allowed_lines, check_line_access, get_current_user, require_role
from losshunter.db import get_db
from losshunter.factory import load_factory
from losshunter.models import ShiftNote, User
from losshunter.ratelimit import client_ip, rate_limit
from losshunter.schemas import NoteReviewIn

router = APIRouter(prefix="/api/notes", tags=["notes"], dependencies=[Depends(rate_limit())])

REVIEW_STATUSES = ("pending", "approved", "rejected", "all")


def note_out(note: ShiftNote, reviewers: dict[int, str]) -> dict:
    return {
        "id": note.id, "line": note.line_code, "machine": note.machine_code,
        "date": note.shift_date.isoformat(), "shift": note.shift_code,
        "author": note.author, "position": note.author_position, "text": note.text,
        "screen_status": note.screen_status, "screen_reasons": note.screen_reasons,
        "review_status": note.review_status, "review_note": note.review_note,
        "reviewed_by": reviewers.get(note.reviewed_by) if note.reviewed_by else None,
        "reviewed_at": note.reviewed_at.astimezone(ZoneInfo(load_factory().company.timezone)).isoformat()
        if note.reviewed_at else None,
        "source": note.source,
    }


@router.get("")
def list_notes(status: str = "pending", line: str | None = None,
               start: date | None = None, end: date | None = None,
               page: int = Query(default=1, ge=1, le=10_000), page_size: int = Query(default=25, ge=1, le=100),
               user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # Shift notes on the lines this user can see, waiting for review first by default
    lines = allowed_lines(user)
    if line:
        check_line_access(user, line)
        lines = [line]
    filters = [ShiftNote.line_code.in_(lines)]
    if status not in REVIEW_STATUSES:
        raise HTTPException(status_code=422, detail=f"status must be one of {', '.join(REVIEW_STATUSES)}")
    if status != "all":
        filters.append(ShiftNote.review_status == status)
    if start:
        filters.append(ShiftNote.shift_date >= start)
    if end:
        filters.append(ShiftNote.shift_date <= end)
    total = db.scalar(select(func.count()).select_from(ShiftNote).where(*filters)) or 0
    pending = db.scalar(select(func.count()).select_from(ShiftNote).where(
        ShiftNote.line_code.in_(allowed_lines(user)), ShiftNote.review_status == "pending")) or 0
    rows = db.scalars(select(ShiftNote).where(*filters)
                      .order_by(ShiftNote.shift_date.desc(), ShiftNote.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    reviewer_ids = {n.reviewed_by for n in rows if n.reviewed_by}
    reviewers = {u.id: u.full_name for u in db.scalars(select(User).where(User.id.in_(reviewer_ids)))} \
        if reviewer_ids else {}
    return {"total": total, "pending": pending, "page": page, "page_size": page_size,
            "items": [note_out(n, reviewers) for n in rows]}


@router.post("/{note_id}/review")
def review(note_id: int, body: NoteReviewIn, request: Request,
           user: User = Depends(require_role("supervisor", "manager")), db: Session = Depends(get_db)):
    # Approve sends a note to the AI as evidence; reject keeps it from the AI for good
    note = db.get(ShiftNote, note_id)
    if note is None:
        raise HTTPException(status_code=404, detail="Not found")
    check_line_access(user, note.line_code)
    if note.review_status != "pending":
        raise HTTPException(status_code=422, detail=f"This note was already {note.review_status}")
    if body.action == "approve" and note.screen_status != "clean":
        raise HTTPException(status_code=422,
                            detail="The safety screen held this note back, so it cannot be sent to the AI")
    reason = body.reason.strip()[:300]
    if body.action == "reject" and len(reason) < 3:
        raise HTTPException(status_code=422, detail="Write why the note is rejected")
    note.review_status = "approved" if body.action == "approve" else "rejected"
    note.reviewed_by = user.id
    note.reviewed_at = datetime.now(timezone.utc)
    note.review_note = reason or None
    db.commit()
    audit(db, f"note.{body.action}", user, target=f"note:{note.id}", ip=client_ip(request),
          detail={"line": note.line_code, "author": note.author, "reason": reason})
    return {"id": note.id, "review_status": note.review_status}
