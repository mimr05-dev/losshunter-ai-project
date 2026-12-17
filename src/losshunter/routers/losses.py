from datetime import date
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from losshunter.ai import evidence as evidence_tools
from losshunter.ai.cause_finder import analyse_loss
from losshunter.audit import audit
from losshunter.auth.deps import allowed_lines, check_line_access, get_current_user, require_role
from losshunter.db import get_db
from losshunter.factory import LOSS_TYPES, load_factory
from losshunter.learning import DecisionError, export_eval_cases, record_decision, record_resolution
from losshunter.models import Alert, Correction, Loss, User
from losshunter.ratelimit import client_ip, rate_limit
from losshunter.schemas import DecisionIn, ResolveIn

router = APIRouter(prefix="/api/losses", tags=["losses"], dependencies=[Depends(rate_limit())])

SORTS = {"rm": Loss.rm.desc(), "date": Loss.shift_date.desc(), "date_asc": Loss.shift_date.asc()}


def loss_out(loss: Loss) -> dict:
    return {
        "id": loss.id, "machine": loss.machine_code, "line": loss.line_code, "loss_type": loss.loss_type,
        "date": loss.shift_date.isoformat(), "shift": loss.shift_code,
        "start_at": loss.start_at.isoformat(), "end_at": loss.end_at.isoformat(),
        "minutes": loss.minutes, "lost_parts": loss.lost_parts, "kwh": loss.kwh, "rm": loss.rm,
        "baseline_rm": loss.baseline_rm, "reason_code": loss.reason_code, "stop_count": loss.stop_count,
        "severity": loss.severity, "urgent_reasons": loss.urgent_reasons, "status": loss.status,
        "analysis_status": loss.analysis_status, "analysis_errors": loss.analysis_errors,
        "cause_code": loss.cause_code, "confidence": loss.confidence, "explanation": loss.explanation,
        "action_type": loss.action_type, "suggested_action": loss.suggested_action,
        "citations": loss.citations, "rule_id": loss.rule_id,
        "decided_at": loss.decided_at.isoformat() if loss.decided_at else None,
        "resolved_at": loss.resolved_at.astimezone(ZoneInfo(load_factory().company.timezone)).isoformat()
        if loss.resolved_at else None,
        "resolution_note": loss.resolution_note,
    }


# Losses without a cause yet, filtered by why: not analysed yet, AI answer rejected, or routine
NO_CAUSE_STATES = ("pending", "figures_only", "skipped")


@router.get("/causes")
def causes(user: User = Depends(get_current_user)):
    # Allowed causes per loss type, for the Wrong cause picker
    factory = load_factory()
    return {"causes": [c.model_dump() for c in factory.causes], "actions": factory.actions,
            "alarm_codes": factory.alarm_codes}


@router.get("")
def list_losses(
    start: date | None = None, end: date | None = None, line: str | None = None, machine: str | None = None,
    loss_type: str | None = None, status: str | None = None, severity: str | None = None,
    cause: str | None = None, analysed: bool | None = None, sort: str = "rm",
    page: int = Query(default=1, ge=1, le=10_000), page_size: int = Query(default=25, ge=1, le=100),
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    # Paged, filtered list of losses on the lines this user can see
    lines = allowed_lines(user)
    if line:
        check_line_access(user, line)
        lines = [line]
    filters = [Loss.line_code.in_(lines)]
    if start:
        filters.append(Loss.shift_date >= start)
    if end:
        filters.append(Loss.shift_date <= end)
    if machine:
        filters.append(Loss.machine_code == machine)
    if loss_type:
        if loss_type not in LOSS_TYPES:
            raise HTTPException(status_code=422, detail="Unknown loss type")
        filters.append(Loss.loss_type == loss_type)
    if status == "waiting_decision":
        filters += [Loss.status == "open", Loss.cause_code.is_not(None)]
    elif status == "waiting_fix":
        filters += [Loss.status.in_(["approved", "corrected"]), Loss.resolved_at.is_(None)]
    elif status == "resolved":
        filters.append(Loss.resolved_at.is_not(None))
    elif status:
        filters.append(Loss.status == status)
    if severity:
        filters.append(Loss.severity == severity)
    if cause in NO_CAUSE_STATES:
        filters += [Loss.cause_code.is_(None), Loss.analysis_status == cause]
    elif cause:
        if cause not in load_factory().cause_codes():
            raise HTTPException(status_code=422, detail="Unknown cause")
        filters.append(Loss.cause_code == cause)
    if analysed is True:
        filters.append(Loss.cause_code.is_not(None))
    if sort not in SORTS:
        raise HTTPException(status_code=422, detail=f"sort must be one of {', '.join(SORTS)}")
    total = db.scalar(select(func.count()).select_from(Loss).where(*filters)) or 0
    rows = db.scalars(select(Loss).where(*filters).order_by(SORTS[sort], Loss.id)
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return {"total": total, "page": page, "page_size": page_size, "items": [loss_out(l) for l in rows]}


def _get_loss(db: Session, user: User, loss_id: int) -> Loss:
    loss = db.get(Loss, loss_id)
    if loss is None:
        raise HTTPException(status_code=404, detail="Not found")
    check_line_access(user, loss.line_code)
    return loss


@router.get("/{loss_id}")
def get_loss(loss_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # One loss with its evidence records, alert and correction history
    loss = _get_loss(db, user, loss_id)
    factory = load_factory()
    evidence = evidence_tools.gather(db, loss, factory)
    alert = db.scalar(select(Alert).where(Alert.loss_id == loss.id))
    corrections = db.scalars(select(Correction).where(Correction.loss_id == loss.id)).all()
    return {
        "loss": loss_out(loss),
        "machine_name": factory.machine(loss.machine_code).name if factory.machine(loss.machine_code) else None,
        "cause_label": next((c.label for c in factory.causes if c.code == loss.cause_code), None),
        "allowed_causes": [{"code": c.code, "label": c.label} for c in factory.causes
                           if loss.loss_type in c.loss_types],
        "evidence": evidence.records,
        "quarantined_notes": evidence.quarantined,
        "pending_notes": evidence.pending_notes,
        "cause_history": evidence.cause_history,
        "alert": {"sent_at": alert.sent_at.isoformat(), "channels": {k: v.get("status") for k, v in
                                                                      alert.channels.items()}} if alert else None,
        "resolved_by": db.get(User, loss.resolved_by).full_name if loss.resolved_by else None,
        "corrections": [{"ai_cause": c.ai_cause, "correct_cause": c.correct_cause, "reason": c.reason,
                         "at": c.created_at.isoformat()} for c in corrections],
    }


@router.post("/{loss_id}/decision")
def decide(loss_id: int, body: DecisionIn, request: Request,
           user: User = Depends(require_role("supervisor", "manager")), db: Session = Depends(get_db)):
    # Approve, Dismiss or Wrong cause; corrections feed the self-improvement loop
    loss = _get_loss(db, user, loss_id)
    try:
        result = record_decision(db, loss, user, body.action, body.correct_cause, body.reason)
    except DecisionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    audit(db, f"loss.{body.action}", user, target=f"loss:{loss.id}", ip=client_ip(request),
          detail={"correct_cause": body.correct_cause, "reason": body.reason[:200], **result})
    if body.action == "wrong_cause":
        export_eval_cases(db)
    return result


@router.post("/{loss_id}/resolve")
def resolve(loss_id: int, body: ResolveIn, request: Request,
            user: User = Depends(require_role("supervisor", "manager")), db: Session = Depends(get_db)):
    # Marks a loss resolved once the machine has been fixed
    loss = _get_loss(db, user, loss_id)
    try:
        result = record_resolution(db, loss, user, body.note)
    except DecisionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    audit(db, "loss.resolve", user, target=f"loss:{loss.id}", ip=client_ip(request),
          detail={"note": loss.resolution_note[:200]})
    return result


@router.post("/{loss_id}/analyse", dependencies=[Depends(rate_limit("chat"))])
def analyse(loss_id: int, request: Request, user: User = Depends(get_current_user),
            db: Session = Depends(get_db)):
    # Runs the cause finder on one loss now
    loss = _get_loss(db, user, loss_id)
    if loss.status != "open":
        raise HTTPException(status_code=422, detail="Only open losses can be re-analysed")
    result = analyse_loss(db, loss.id)
    audit(db, "loss.analyse", user, target=f"loss:{loss.id}", ip=client_ip(request), detail=result)
    return {"result": result, "loss": loss_out(db.get(Loss, loss.id))}
