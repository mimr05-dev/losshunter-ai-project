import json

import pytest
from sqlalchemy import select

from losshunter.ai.cause_finder import analyse_loss
from losshunter import learning
from losshunter.learning import similar_cases
from losshunter.factory import load_factory
from losshunter.models import Correction, Loss, Rule, User

pytestmark = pytest.mark.db


def h21_losses(db, count: int) -> list[Loss]:
    losses = db.scalars(select(Loss).where(Loss.machine_code == "M2-03", Loss.reason_code == "H-21",
                                           Loss.loss_type == "downtime").order_by(Loss.shift_date)).all()
    for loss in losses:
        loss.status = "open"
        loss.cause_code = "heater_fault"
        loss.confidence = "medium"
        loss.analysis_status = "ai"
    db.commit()
    return losses[:count]


def test_corrections_lead_to_rule_suggestion_and_rule_use(client, make_user, db):
    db.query(Loss).filter(Loss.rule_id.is_not(None)).update({Loss.rule_id: None})
    db.query(Rule).delete()
    db.query(Correction).delete()
    db.commit()
    supervisor, sup_headers = make_user("supervisor", ["L2"])
    _, admin_headers = make_user("admin")
    _, manager_headers = make_user("manager")
    losses = h21_losses(db, 5)

    approve = client.post(f"/api/losses/{losses[4].id}/decision", json={"action": "approve"}, headers=sup_headers)
    assert approve.status_code == 200

    manager_try = client.post(f"/api/losses/{losses[3].id}/decision",
                              json={"action": "wrong_cause", "correct_cause": "sensor_fault"},
                              headers=manager_headers)
    assert manager_try.status_code == 422

    results = []
    for loss in losses[:3]:
        response = client.post(f"/api/losses/{loss.id}/decision",
                               json={"action": "wrong_cause", "correct_cause": "sensor_fault",
                                     "reason": "Thermocouple cable loose; heater band measured fine"},
                               headers=sup_headers)
        assert response.status_code == 200, response.text
        results.append(response.json())
    assert "rule_suggestion_id" not in results[0]
    assert "rule_suggestion_id" in results[2]

    again = client.post(f"/api/losses/{losses[0].id}/decision", json={"action": "approve"}, headers=sup_headers)
    assert again.status_code == 422

    bad_cause = client.post(f"/api/losses/{losses[3].id}/decision",
                            json={"action": "wrong_cause", "correct_cause": "machine_left_on"},
                            headers=sup_headers)
    assert bad_cause.status_code == 422

    eval_lines = learning.EVAL_CASES_PATH.read_text(encoding="utf-8").strip().splitlines()
    assert sum(1 for line in eval_lines if json.loads(line)["true_cause"] == "sensor_fault") >= 3

    factory = load_factory()
    target = db.get(Loss, losses[3].id)
    similar = similar_cases(db, target, factory)
    assert similar and similar[0]["supervisor_said"] == "sensor_fault"
    assert similar[0]["machine"] == "M2-03"

    rule_id = results[2]["rule_suggestion_id"]
    assert client.post(f"/api/admin/rules/{rule_id}/approve", json={}, headers=manager_headers).status_code == 403
    approved = client.post(f"/api/admin/rules/{rule_id}/approve", json={"action_type": "inspect"},
                           headers=admin_headers)
    assert approved.json()["status"] == "active"

    target.status, target.analysis_status, target.cause_code = "open", "pending", None
    db.commit()
    result = analyse_loss(db, target.id)
    assert result["analysis_status"] == "rule"
    assert result["cause_code"] == "sensor_fault"

    history = client.get(f"/api/losses/{target.id}", headers=sup_headers).json()["cause_history"]
    assert history["sensor_fault"] >= 3

    summary = client.get("/api/dashboard/summary", headers=sup_headers).json()
    month = summary["override_rate"][-1]
    assert month["corrected"] == 3 and month["approved"] == 1
    assert month["override_rate"] == 0.75

    rollback = client.post(f"/api/admin/rules/{rule_id}/rollback", headers=admin_headers)
    assert rollback.status_code == 200
    assert db.get(Rule, rule_id).status == "retired"


def test_single_correction_never_creates_a_rule(db, make_user):
    from losshunter.learning import record_decision

    db.query(Loss).filter(Loss.rule_id.is_not(None)).update({Loss.rule_id: None})
    db.query(Rule).delete()
    db.query(Correction).delete()
    db.commit()
    supervisor, _ = make_user("supervisor", ["L2"])
    user = db.get(User, supervisor.id)
    loss = h21_losses(db, 1)[0]
    result = record_decision(db, loss, user, "wrong_cause", "sensor_fault", "loose cable")
    assert "rule_suggestion_id" not in result
    assert db.scalar(select(Rule)) is None


def test_resolve_after_approval_and_urgent_count(client, make_user, db):
    from losshunter.reports import urgent_summary

    _, sup_headers = make_user("supervisor", ["L2"])
    _, manager_headers = make_user("manager")
    loss = db.scalar(select(Loss).where(Loss.line_code == "L2", Loss.severity == "urgent",
                                        Loss.cause_code.is_not(None)).order_by(Loss.rm.desc()))
    if loss is None:
        loss = db.scalar(select(Loss).where(Loss.line_code == "L2", Loss.severity == "urgent"))
        loss.cause_code = "heater_fault"
    loss.status = "open"
    loss.resolved_at = None
    loss.resolved_by = None
    loss.resolution_note = None
    db.commit()
    period = f"start={loss.shift_date}&end={loss.shift_date}"

    early = client.post(f"/api/losses/{loss.id}/resolve", json={"note": "Replaced cable"}, headers=sup_headers)
    assert early.status_code == 422
    before = client.get(f"/api/dashboard/summary?{period}", headers=manager_headers).json()

    assert client.post(f"/api/losses/{loss.id}/decision", json={"action": "approve"},
                       headers=sup_headers).status_code == 200
    waiting = client.get(f"/api/losses?status=waiting_fix&{period}", headers=sup_headers).json()
    assert loss.id in [item["id"] for item in waiting["items"]]

    assert client.post(f"/api/losses/{loss.id}/resolve", json={"note": "ok"},
                       headers=sup_headers).status_code == 422
    done = client.post(f"/api/losses/{loss.id}/resolve", json={"note": "Replaced thermocouple cable on zone 3"},
                       headers=sup_headers)
    assert done.status_code == 200, done.text
    assert client.post(f"/api/losses/{loss.id}/resolve", json={"note": "Again"},
                       headers=sup_headers).status_code == 422

    after = client.get(f"/api/dashboard/summary?{period}", headers=manager_headers).json()
    assert after["urgent_losses"] == before["urgent_losses"]
    assert after["urgent_unresolved"] == before["urgent_unresolved"] - 1
    detail = client.get(f"/api/losses/{loss.id}", headers=sup_headers).json()
    assert detail["loss"]["resolution_note"] == "Replaced thermocouple cable on zone 3"
    assert detail["resolved_by"]
    resolved = client.get(f"/api/losses?status=resolved&{period}", headers=sup_headers).json()
    assert loss.id in [item["id"] for item in resolved["items"]]

    db.expire_all()
    summary = urgent_summary(db, loss.shift_date, loss.shift_date)
    assert summary["resolved"] >= 1
    assert loss.id not in [item["id"] for item in summary["unresolved"]]
    assert summary["avg_hours_to_fix"] is not None
