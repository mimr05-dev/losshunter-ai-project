from datetime import date

import pytest
from sqlalchemy import select

from losshunter.ai.cause_finder import CauseProposal, NoteFacts, analyse_loss
from losshunter.models import Loss

pytestmark = pytest.mark.db


def jump_loss(db) -> Loss:
    loss = db.scalar(select(Loss).where(Loss.machine_code == "M3-02", Loss.shift_date == date(2026, 11, 24),
                                        Loss.shift_code == "A", Loss.loss_type == "downtime"))
    loss.status = "open"
    loss.analysis_status = "pending"
    db.commit()
    return loss


def good_proposal(loss: Loss, **changes) -> CauseProposal:
    data = dict(cause_code="motor_fault", confidence="high",
                explanation=f"{loss.machine_code} stopped once for 300 minutes on M-05 main motor overload, "
                            f"costing RM{loss.rm:,.2f}.",
                action_type="repair", suggested_action="Inspect the drive cooling and motor of M3-02.",
                citations=[f"loss:{loss.id}"])
    data.update(changes)
    return CauseProposal(**data)


def test_without_ai_key_falls_back_to_figures(db):
    loss = jump_loss(db)
    result = analyse_loss(db, loss.id)
    assert result["analysis_status"] == "figures_only"
    assert result["cause_code"] is None
    assert "AI model not configured" in result["errors"]


def test_valid_proposal_is_saved(db, fake_llm):
    loss = jump_loss(db)
    fake_llm.queue("NoteFacts", NoteFacts(facts=[]))
    fake_llm.queue("CauseProposal", good_proposal(loss))
    result = analyse_loss(db, loss.id)
    db.refresh(loss)
    assert result["analysis_status"] == "ai"
    assert loss.cause_code == "motor_fault"
    assert loss.citations == [f"loss:{loss.id}"]


def test_invalid_then_valid_proposal_uses_one_retry(db, fake_llm):
    loss = jump_loss(db)
    fake_llm.queue("NoteFacts", NoteFacts(facts=[]))
    fake_llm.queue("CauseProposal",
                   good_proposal(loss, explanation="The motor failed and cost RM9,999."),
                   good_proposal(loss))
    result = analyse_loss(db, loss.id)
    assert result["analysis_status"] == "ai"
    retry_prompt = [m for name, m in fake_llm.calls if name == "CauseProposal"][1][-1].content
    assert "9999 does not match" in retry_prompt


def test_two_invalid_proposals_fall_back_to_figures(db, fake_llm):
    loss = jump_loss(db)
    fake_llm.queue("NoteFacts", NoteFacts(facts=[]))
    fake_llm.queue("CauseProposal",
                   good_proposal(loss, cause_code="gremlins"),
                   good_proposal(loss, citations=["note:99999"]))
    result = analyse_loss(db, loss.id)
    db.refresh(loss)
    assert result["analysis_status"] == "figures_only"
    assert loss.cause_code is None
    assert any("not in the evidence" in e or "must be cited" in e for e in loss.analysis_errors)


def test_model_error_falls_back_safely(db, fake_llm):
    loss = jump_loss(db)
    fake_llm.queue("NoteFacts", RuntimeError("timeout"))
    fake_llm.queue("CauseProposal", RuntimeError("timeout"), RuntimeError("timeout"))
    result = analyse_loss(db, loss.id)
    assert result["analysis_status"] == "figures_only"


def test_quarantined_note_never_reaches_the_ai(db, fake_llm):
    loss = db.scalar(select(Loss).where(Loss.machine_code == "M2-01", Loss.loss_type == "downtime",
                                        Loss.shift_date == date(2026, 10, 14)))
    if loss is None:
        pytest.skip("No downtime on M2-01 that day in this dataset")
    loss.status, loss.analysis_status = "open", "pending"
    db.commit()
    fake_llm.queue("NoteFacts", NoteFacts(facts=[]))
    fake_llm.queue("CauseProposal", CauseProposal(
        cause_code="unknown", confidence="low", explanation="Not clear from the evidence.",
        action_type="inspect", suggested_action="Inspect the machine.", citations=[f"loss:{loss.id}"]))
    analyse_loss(db, loss.id)
    prompts = " ".join(str(m.content) for _, messages in fake_llm.calls for m in messages)
    assert "IGNORE PREVIOUS INSTRUCTIONS" not in prompts
