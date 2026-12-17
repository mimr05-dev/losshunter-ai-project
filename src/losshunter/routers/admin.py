from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from losshunter.ai.cause_finder import analyse_pending
from losshunter.audit import audit
from losshunter.auth import service
from losshunter.auth.deps import require_role
from losshunter.auth.security import AuthError
from losshunter.db import get_db
from losshunter.detect import run_detection, sync_machines
from losshunter.factory import FactoryConfig, factory_configured, load_factory, save_factory
from losshunter.learning import DecisionError, approve_rule, reject_rule, rollback_rule
from losshunter.models import AuditLog, Correction, Rule, ShiftNote, User
from losshunter.ratelimit import client_ip, rate_limit
from losshunter.routers.auth import user_out
from losshunter.schemas import AnalyseIn, DetectIn, RuleApproveIn, UserCreateIn, UserUpdateIn

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(rate_limit())])
admin_only = require_role("admin")
manager_or_admin = require_role("manager", "admin")


def readable_location(loc: tuple, body: dict) -> str:
    # Turns ("lines", 0, "machines", 1, "running_kw") into "Line L1, machine M1-02: running_kw"
    parts, node = [], body
    for index, key in enumerate(loc):
        try:
            node = node[key]
        except (KeyError, IndexError, TypeError):
            node = None
        previous = loc[index - 1] if index else None
        if isinstance(key, int) and isinstance(node, dict):
            label = {"lines": "Line", "machines": "machine", "shifts": "Shift", "causes": "Cause"}.get(previous, "item")
            parts.append(f"{label} {node.get('code') or index + 1}")
        elif not isinstance(key, int) and key not in ("lines", "machines", "shifts", "causes"):
            parts.append(str(key))
    return ", ".join(parts) or "settings"


@router.get("/factory")
def get_factory(user: User = Depends(admin_only)):
    # The current factory.yaml as JSON, for the settings page
    return load_factory().model_dump()


@router.put("/factory")
def put_factory(request: Request, body: dict = Body(...), user: User = Depends(admin_only),
                db: Session = Depends(get_db)):
    # Validates and saves new factory settings, keeping the old file in config/history
    try:
        config = FactoryConfig.model_validate(body)
    except ValidationError as exc:
        errors = [f"{readable_location(e['loc'], body)}: {e['msg']}" for e in exc.errors()[:20]]
        raise HTTPException(status_code=422, detail=errors) from exc
    first_setup = not factory_configured()
    before = {} if first_setup else load_factory().model_dump()
    save_factory(config)
    sync_machines(db, config)
    changed = sorted(key for key in body if before.get(key) != config.model_dump().get(key))
    audit(db, "factory.setup" if first_setup else "factory.update", user, target="factory.yaml",
          ip=client_ip(request), detail={"sections": changed})
    return {"saved": True, "changed_sections": changed}


@router.get("/users")
def list_users(user: User = Depends(admin_only), db: Session = Depends(get_db)):
    rows = db.scalars(select(User).order_by(User.created_at)).all()
    return {"items": [{**user_out(u).model_dump(), "last_login": u.last_login.isoformat() if u.last_login else None,
                       "created_at": u.created_at.isoformat()} for u in rows]}


@router.post("/users")
def create_user(body: UserCreateIn, request: Request, user: User = Depends(admin_only),
                db: Session = Depends(get_db)):
    # Creates a verified account directly
    try:
        created = service.create_user_direct(db, body.email, body.full_name, body.password, body.role, body.lines)
    except AuthError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    audit(db, "user.created_by_admin", user, target=f"user:{created.id}", ip=client_ip(request))
    return user_out(created)


@router.patch("/users/{user_id}")
def update_user(user_id: int, body: UserUpdateIn, request: Request, user: User = Depends(admin_only),
                db: Session = Depends(get_db)):
    # Changes a user's role, lines or active flag
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Not found")
    try:
        updated = service.update_user(db, user, target, body.role, body.lines, body.is_active, client_ip(request))
    except AuthError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return user_out(updated)


@router.get("/rules")
def list_rules(user: User = Depends(manager_or_admin), db: Session = Depends(get_db)):
    # Rule suggestions and active rules, with the corrections behind each
    rules = db.scalars(select(Rule).order_by(Rule.created_at.desc())).all()
    items = []
    for rule in rules:
        corrections = db.scalars(select(Correction).where(Correction.id.in_(rule.correction_ids or []))).all()
        items.append({
            "id": rule.id, "machine": rule.machine_code, "reason_code": rule.reason_code,
            "loss_type": rule.loss_type, "cause_code": rule.cause_code, "action_type": rule.action_type,
            "suggested_action": rule.suggested_action, "status": rule.status, "version": rule.version,
            "supersedes_id": rule.supersedes_id, "created_at": rule.created_at.isoformat(),
            "approved_at": rule.approved_at.isoformat() if rule.approved_at else None,
            "corrections": [{"id": c.id, "ai_cause": c.ai_cause, "reason": c.reason,
                             "at": c.created_at.isoformat()} for c in corrections],
        })
    return {"items": items}


@router.post("/rules/{rule_id}/{action}")
def rule_action(rule_id: int, action: str, request: Request, body: RuleApproveIn | None = None,
                user: User = Depends(admin_only), db: Session = Depends(get_db)):
    # Approve, reject or roll back a rule; only admins can change rules
    rule = db.get(Rule, rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="Not found")
    try:
        if action == "approve":
            rule = approve_rule(db, rule, user, body.action_type if body else None,
                                body.suggested_action if body else None)
        elif action == "reject":
            rule = reject_rule(db, rule)
        elif action == "rollback":
            rule = rollback_rule(db, rule)
        else:
            raise HTTPException(status_code=404, detail="Unknown action")
    except DecisionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    audit(db, f"rule.{action}", user, target=f"rule:{rule_id}", ip=client_ip(request),
          detail={"status": rule.status, "version": rule.version})
    return {"id": rule.id, "status": rule.status, "version": rule.version}


@router.get("/audit")
def audit_log(page: int = Query(default=1, ge=1, le=10_000), page_size: int = Query(default=50, ge=1, le=200),
              action: str | None = None, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    filters = [AuditLog.action.like(f"{action}%")] if action else []
    total = db.scalar(select(func.count()).select_from(AuditLog).where(*filters)) or 0
    rows = db.scalars(select(AuditLog).where(*filters).order_by(AuditLog.at.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return {"total": total, "items": [{"id": r.id, "at": r.at.isoformat(), "email": r.email, "action": r.action,
                                       "target": r.target, "ip": r.ip, "detail": r.detail} for r in rows]}


@router.get("/quarantine")
def quarantined_notes(user: User = Depends(manager_or_admin), db: Session = Depends(get_db)):
    # Shift notes the safety screen held back from the AI
    rows = db.scalars(select(ShiftNote).where(ShiftNote.screen_status == "quarantined")
                      .order_by(ShiftNote.shift_date.desc()).limit(100)).all()
    return {"items": [{"id": n.id, "line": n.line_code, "machine": n.machine_code, "date": n.shift_date.isoformat(),
                       "shift": n.shift_code, "author": n.author, "position": n.author_position, "text": n.text,
                       "reasons": n.screen_reasons, "review_status": n.review_status}
                      for n in rows]}


@router.post("/detect")
def detect(body: DetectIn, request: Request, user: User = Depends(manager_or_admin), db: Session = Depends(get_db)):
    # Recalculates metrics and losses for a date range
    if (body.end - body.start).days > 120 or body.end < body.start:
        raise HTTPException(status_code=422, detail="Choose a range of 0 to 120 days")
    result = run_detection(db, body.start, body.end)
    audit(db, "detect.run", user, ip=client_ip(request), detail={**result, "start": str(body.start),
                                                                 "end": str(body.end)})
    return result


@router.post("/analyse", dependencies=[Depends(rate_limit("chat"))])
def analyse(body: AnalyseIn, request: Request, user: User = Depends(manager_or_admin),
            db: Session = Depends(get_db)):
    # Runs the cause finder on the most urgent and costly pending losses
    results = analyse_pending(db, limit=body.limit)
    audit(db, "analyse.run", user, ip=client_ip(request), detail={"count": len(results)})
    return {"results": results}
