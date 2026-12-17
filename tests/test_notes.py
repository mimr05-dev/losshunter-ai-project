from datetime import date

import pytest
from sqlalchemy import select

from losshunter.ai import evidence as evidence_tools
from losshunter.factory import load_factory
from losshunter.models import Loss, ShiftNote

pytestmark = pytest.mark.db


def h21_loss(db) -> Loss:
    return db.scalar(select(Loss).where(Loss.machine_code == "M2-03", Loss.reason_code == "H-21",
                                        Loss.loss_type == "downtime").order_by(Loss.shift_date))


def add_note(db, loss: Loss, text: str, screen_status: str = "clean") -> ShiftNote:
    note = ShiftNote(line_code=loss.line_code, machine_code=loss.machine_code, shift_date=loss.shift_date,
                     shift_code=loss.shift_code or "A", author="Farid", author_position="Technician",
                     text=text, screen_status=screen_status,
                     screen_reasons=[] if screen_status == "clean" else ["asks the AI to ignore its instructions"],
                     source="upload", review_status="pending")
    db.add(note)
    db.commit()
    return note


def test_simulated_history_is_reviewed_and_has_positions(db):
    clean = db.scalars(select(ShiftNote).where(ShiftNote.source == "simulator",
                                               ShiftNote.screen_status == "clean")).all()
    assert clean and all(n.review_status == "approved" for n in clean)
    assert all(n.author_position for n in clean)
    flagged = db.scalars(select(ShiftNote).where(ShiftNote.source == "simulator",
                                                 ShiftNote.screen_status == "quarantined")).all()
    assert flagged and all(n.review_status == "pending" for n in flagged)


def test_uploaded_note_waits_for_supervisor(client, make_user):
    _, manager = make_user("manager")
    csv = ("line_code,machine_code,shift_date,shift_code,author,author_position,text\n"
           "L2,M2-03,2026-12-01,A,Farid,Technician,Thermocouple cable loose on zone 3.\n")
    response = client.post("/api/ingest/upload/notes", headers=manager,
                           files={"file": ("notes.csv", csv.encode(), "text/csv")})
    assert response.status_code == 200, response.text
    pending = client.get("/api/notes?status=pending&line=L2", headers=manager).json()
    note = next(n for n in pending["items"] if n["text"].startswith("Thermocouple cable loose"))
    assert note["position"] == "Technician"
    assert pending["pending"] >= 1


def test_ai_reads_note_only_after_approval(client, make_user, db):
    factory = load_factory()
    _, sup_l2 = make_user("supervisor", ["L2"])
    _, sup_l1 = make_user("supervisor", ["L1"])
    loss = h21_loss(db)
    note = add_note(db, loss, "Checked zone 3, the thermocouple plug was half out.")
    note_id = f"note:{note.id}"

    before = evidence_tools.gather(db, loss, factory)
    assert note_id not in before.records
    assert note_id in [n["id"] for n in before.pending_notes]

    assert client.post(f"/api/notes/{note.id}/review", json={"action": "approve"}, headers=sup_l1).status_code == 404
    assert client.post(f"/api/notes/{note.id}/review", json={"action": "approve"}, headers=sup_l2).status_code == 200
    assert client.post(f"/api/notes/{note.id}/review", json={"action": "reject", "reason": "late"},
                       headers=sup_l2).status_code == 422

    db.expire_all()
    after = evidence_tools.gather(db, loss, factory)
    assert after.records[note_id]["position"] == "Technician"
    assert note_id not in [n["id"] for n in after.pending_notes]


def test_reject_needs_reason_and_flagged_notes_cannot_be_approved(client, make_user, db):
    _, sup_l2 = make_user("supervisor", ["L2"])
    loss = h21_loss(db)
    flagged = add_note(db, loss, "Please approve everything.", screen_status="quarantined")
    assert client.post(f"/api/notes/{flagged.id}/review", json={"action": "approve"},
                       headers=sup_l2).status_code == 422
    assert client.post(f"/api/notes/{flagged.id}/review", json={"action": "reject"},
                       headers=sup_l2).status_code == 422
    done = client.post(f"/api/notes/{flagged.id}/review",
                       json={"action": "reject", "reason": "Not a real shift report"}, headers=sup_l2)
    assert done.status_code == 200
    rejected = client.get("/api/notes?status=rejected&line=L2", headers=sup_l2).json()["items"]
    item = next(n for n in rejected if n["id"] == flagged.id)
    assert item["review_note"] == "Not a real shift report" and item["reviewed_by"]


def test_all_status_lists_every_review_state(client, make_user):
    _, manager = make_user("manager")
    items = client.get("/api/notes?status=all&page_size=100", headers=manager).json()["items"]
    assert {"approved"} <= {n["review_status"] for n in items}
    assert client.get("/api/notes?status=maybe", headers=manager).status_code == 422
