import json
import logging
from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from losshunter.ai.llm import embedding_model_name, get_embedder
from losshunter.config import PROJECT_ROOT
from losshunter.factory import FactoryConfig, load_factory
from losshunter.models import Correction, Loss, Rule, ShiftNote, User

logger = logging.getLogger("losshunter.learning")

EVAL_CASES_PATH = PROJECT_ROOT / "eval" / "cases" / "corrections.jsonl"


class DecisionError(ValueError):
    pass


def case_text(db: Session, loss: Loss, factory: FactoryConfig) -> str:
    # Short description of a loss used to find similar past corrections
    machine = factory.machine(loss.machine_code)
    alarm = factory.alarm_codes.get(loss.reason_code or "", "")
    notes = db.scalars(select(ShiftNote.text).where(
        ShiftNote.line_code == loss.line_code, ShiftNote.shift_date == loss.shift_date,
        ShiftNote.screen_status == "clean",
        (ShiftNote.machine_code == loss.machine_code) | (ShiftNote.machine_code.is_(None))).limit(3)).all()
    parts = [
        f"machine {loss.machine_code} {machine.name if machine else ''}",
        f"line {loss.line_code}",
        f"loss {loss.loss_type}",
        f"alarm {loss.reason_code or 'none'} {alarm}",
        f"{loss.stop_count} stops {loss.minutes:.0f} minutes",
    ]
    if notes:
        parts.append("notes: " + " | ".join(notes))
    return ". ".join(parts)


def similar_cases(db: Session, loss: Loss, factory: FactoryConfig, limit: int | None = None) -> list[dict]:
    # Finds past corrections closest to this loss with pgvector, preferring the same machine
    limit = factory.learning.similar_cases if limit is None else limit
    if limit <= 0:
        return []
    has_any = db.scalar(select(func.count()).select_from(Correction).where(Correction.embedding.is_not(None)))
    if not has_any:
        return []
    vector = get_embedder().embed_query(case_text(db, loss, factory))
    distance = Correction.embedding.cosine_distance(vector)
    rows = db.execute(
        select(Correction, distance.label("distance"))
        .where(Correction.embedding.is_not(None), Correction.embedding_model == embedding_model_name(),
               Correction.loss_id != loss.id, Correction.loss_type == loss.loss_type)
        .order_by((Correction.machine_code != loss.machine_code), distance)
        .limit(limit)
    ).all()
    return [
        {
            "id": row.Correction.id,
            "machine": row.Correction.machine_code,
            "reason_code": row.Correction.reason_code,
            "ai_said": row.Correction.ai_cause,
            "supervisor_said": row.Correction.correct_cause,
            "supervisor_reason": row.Correction.reason,
            "date": row.Correction.created_at.date().isoformat(),
            "similarity": round(1 - float(row.distance), 3),
        }
        for row in rows
    ]


def record_decision(db: Session, loss: Loss, user: User, action: str,
                    correct_cause: str | None = None, reason: str = "") -> dict:
    # Saves a supervisor's Approve, Dismiss or Wrong cause decision on a loss
    factory = load_factory()
    if loss.status != "open":
        raise DecisionError(f"This loss was already {loss.status}")
    now = datetime.now(timezone.utc)
    result: dict = {"loss_id": loss.id, "action": action}

    if action == "approve":
        if not loss.cause_code:
            raise DecisionError("There is no cause to approve yet")
        loss.status = "approved"
    elif action == "dismiss":
        loss.status = "dismissed"
    elif action == "wrong_cause":
        if user.role != "supervisor":
            raise DecisionError("Only supervisors can correct a cause")
        allowed = factory.causes_for(loss.loss_type)
        if correct_cause not in allowed:
            raise DecisionError(f"Correct cause must be one of: {', '.join(allowed)}")
        if correct_cause == loss.cause_code:
            raise DecisionError("The correct cause is the same as the AI's cause")
        reason = (reason or "").strip()[:500]
        text = case_text(db, loss, factory)
        correction = Correction(
            loss_id=loss.id, machine_code=loss.machine_code, loss_type=loss.loss_type,
            reason_code=loss.reason_code, ai_cause=loss.cause_code, correct_cause=correct_cause,
            reason=reason, case_text=text, user_id=user.id,
            embedding=get_embedder().embed_query(text), embedding_model=embedding_model_name(),
        )
        db.add(correction)
        loss.status = "corrected"
        loss.cause_code = correct_cause
        db.flush()
        result["correction_id"] = correction.id
        suggestion = suggest_rule(db, loss, correct_cause, factory)
        if suggestion:
            result["rule_suggestion_id"] = suggestion.id
    else:
        raise DecisionError("Action must be approve, dismiss or wrong_cause")

    loss.decided_by = user.id
    loss.decided_at = now
    db.commit()
    return result


def record_resolution(db: Session, loss: Loss, user: User, note: str) -> dict:
    # Closes a loss once the machine has been fixed; the cause must be approved or corrected first
    note = (note or "").strip()[:500]
    if loss.status not in ("approved", "corrected"):
        raise DecisionError("Approve or correct the cause before marking the loss resolved")
    if loss.resolved_at:
        raise DecisionError("This loss is already resolved")
    if len(note) < 3:
        raise DecisionError("Write what was done to fix the machine")
    loss.resolved_by = user.id
    loss.resolved_at = datetime.now(timezone.utc)
    loss.resolution_note = note
    db.commit()
    return {"loss_id": loss.id, "action": "resolve", "resolved_at": loss.resolved_at.isoformat()}


def suggest_rule(db: Session, loss: Loss, cause: str, factory: FactoryConfig) -> Rule | None:
    # Proposes a fixed rule once the same correction has been made enough times
    corrections = db.scalars(select(Correction).where(
        Correction.machine_code == loss.machine_code, Correction.reason_code == loss.reason_code,
        Correction.loss_type == loss.loss_type, Correction.correct_cause == cause)).all()
    if len(corrections) < factory.learning.rule_suggestion_threshold:
        return None
    existing = db.scalar(select(Rule).where(
        Rule.machine_code == loss.machine_code, Rule.reason_code == loss.reason_code,
        Rule.loss_type == loss.loss_type, Rule.cause_code == cause, Rule.status.in_(["pending", "active"])))
    if existing:
        return None
    alarm = factory.alarm_codes.get(loss.reason_code or "", loss.reason_code or "this loss")
    label = next((c.label for c in factory.causes if c.code == cause), cause)
    rule = Rule(
        machine_code=loss.machine_code, reason_code=loss.reason_code, loss_type=loss.loss_type,
        cause_code=cause, action_type="inspect",
        suggested_action=f"{loss.reason_code or loss.loss_type} on {loss.machine_code} ({alarm}): "
                         f"check for '{label.lower()}' first, as supervisors confirmed "
                         f"{len(corrections)} times.",
        status="pending", correction_ids=[c.id for c in corrections],
    )
    db.add(rule)
    db.flush()
    logger.info("Rule suggestion %s created for %s %s -> %s", rule.id, loss.machine_code, loss.reason_code, cause)
    return rule


def approve_rule(db: Session, rule: Rule, admin: User, action_type: str | None = None,
                 suggested_action: str | None = None) -> Rule:
    # Activates a suggested rule, retiring any older version for the same machine and alarm
    factory = load_factory()
    if rule.status != "pending":
        raise DecisionError(f"Rule is {rule.status}, not pending")
    if action_type:
        if action_type not in factory.actions:
            raise DecisionError(f"Action type must be one of: {', '.join(factory.actions)}")
        rule.action_type = action_type
    if suggested_action:
        rule.suggested_action = suggested_action.strip()[:500]
    current = db.scalar(select(Rule).where(
        Rule.status == "active", Rule.machine_code == rule.machine_code,
        Rule.reason_code == rule.reason_code, Rule.loss_type == rule.loss_type))
    if current:
        current.status = "retired"
        rule.version = current.version + 1
        rule.supersedes_id = current.id
    rule.status = "active"
    rule.approved_by = admin.id
    rule.approved_at = datetime.now(timezone.utc)
    db.commit()
    return rule


def reject_rule(db: Session, rule: Rule) -> Rule:
    if rule.status != "pending":
        raise DecisionError(f"Rule is {rule.status}, not pending")
    rule.status = "rejected"
    db.commit()
    return rule


def rollback_rule(db: Session, rule: Rule) -> Rule:
    # Retires an active rule and reactivates the version it replaced, if there was one
    if rule.status != "active":
        raise DecisionError("Only an active rule can be rolled back")
    rule.status = "retired"
    previous = db.get(Rule, rule.supersedes_id) if rule.supersedes_id else None
    if previous:
        previous.status = "active"
    db.commit()
    return previous or rule


def override_rate(db: Session) -> list[dict]:
    # Share of AI causes that supervisors marked as wrong, month by month
    rows = db.execute(
        select(func.to_char(Loss.decided_at, "YYYY-MM").label("month"), Loss.status, func.count())
        .where(Loss.analysis_status == "ai", Loss.status.in_(["approved", "corrected"]),
               Loss.decided_at.is_not(None))
        .group_by("month", Loss.status).order_by("month")
    ).all()
    months: dict[str, dict[str, int]] = defaultdict(lambda: {"approved": 0, "corrected": 0})
    for month, status, count in rows:
        months[month][status] = count
    result = []
    for month, counts in sorted(months.items()):
        decided = counts["approved"] + counts["corrected"]
        result.append({"month": month, "approved": counts["approved"], "corrected": counts["corrected"],
                       "override_rate": round(counts["corrected"] / decided, 3) if decided else None})
    return result


def export_eval_cases(db: Session):
    # Writes every correction to the evaluation set so prompt and rule changes are tested against them
    EVAL_CASES_PATH.parent.mkdir(parents=True, exist_ok=True)
    rows = db.execute(select(Correction, Loss).join(Loss, Loss.id == Correction.loss_id)
                      .order_by(Correction.id)).all()
    with EVAL_CASES_PATH.open("w", encoding="utf-8") as handle:
        for correction, loss in rows:
            handle.write(json.dumps({
                "source": "correction",
                "correction_id": correction.id,
                "machine": loss.machine_code,
                "loss_type": loss.loss_type,
                "reason_code": loss.reason_code,
                "shift_date": loss.shift_date.isoformat(),
                "shift_code": loss.shift_code,
                "true_cause": correction.correct_cause,
                "ai_cause": correction.ai_cause,
            }) + "\n")
    return EVAL_CASES_PATH
