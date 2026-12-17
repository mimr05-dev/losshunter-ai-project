import re
from datetime import date

import pytest
from sqlalchemy import select

from losshunter.models import AuditLog, Loss, User

pytestmark = pytest.mark.db

GOOD_PASSWORD = "Factory2026safe"


def verification_token(outbox) -> str:
    emails = sorted(outbox.glob("*.eml"))
    assert emails, "no verification email written"
    text = emails[-1].read_text(encoding="utf-8")
    return re.search(r"token=([A-Za-z0-9_\-]+)", text).group(1)


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["database"] == "connected"


def test_signup_verify_login_flow(client, outbox):
    body = {"email": "aina@kilang-test.my", "full_name": "Aina", "password": GOOD_PASSWORD}
    assert client.post("/api/auth/signup", json=body).status_code == 200

    login = client.post("/api/auth/login", json={"email": body["email"], "password": GOOD_PASSWORD})
    assert login.status_code == 403
    assert "Verify" in login.json()["detail"]

    token = verification_token(outbox)
    assert client.post("/api/auth/verify", json={"token": token}).status_code == 200
    assert client.post("/api/auth/verify", json={"token": token}).status_code == 400

    login = client.post("/api/auth/login", json={"email": body["email"], "password": GOOD_PASSWORD})
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    me = client.get("/api/auth/me", headers=headers).json()
    assert me["role"] == "supervisor" and me["lines"] == []


def test_signup_does_not_reveal_existing_emails(client):
    body = {"email": "repeat@kilang-test.my", "full_name": "Repeat", "password": GOOD_PASSWORD}
    first = client.post("/api/auth/signup", json=body)
    second = client.post("/api/auth/signup", json=body)
    assert first.json() == second.json()


@pytest.mark.parametrize("email", ["someone@mailinator.com", "x@sub.yopmail.com", "boss@example.com"])
def test_disposable_emails_blocked(client, email):
    response = client.post("/api/auth/signup", json={"email": email, "full_name": "X", "password": GOOD_PASSWORD})
    assert response.status_code == 422
    assert "Disposable" in response.json()["detail"]


@pytest.mark.parametrize("email", ["not-an-email", "a@b", "x@localhost", "test@domain.invalid",
                                   "' OR 1=1 --@x.com", "a" * 300 + "@x.com"])
def test_fake_emails_rejected(client, email):
    response = client.post("/api/auth/signup", json={"email": email, "full_name": "X", "password": GOOD_PASSWORD})
    assert response.status_code == 422


@pytest.mark.parametrize("password", ["short1", "allletterslong", "1234567890123", "password1234"])
def test_weak_passwords_rejected(client, password):
    response = client.post("/api/auth/signup", json={"email": "weak@kilang-test.my", "full_name": "W",
                                                     "password": password})
    assert response.status_code == 422


@pytest.mark.parametrize("email", ["' OR '1'='1", "admin@serimaju-test.com' --", "x@y.com; DROP TABLE users;"])
def test_sql_injection_in_login(client, email):
    response = client.post("/api/auth/login", json={"email": email, "password": "' OR '1'='1"})
    assert response.status_code == 401


def test_lockout_after_repeated_failures(client, make_user, db):
    user, _ = make_user("supervisor", ["L2"])
    for _ in range(5):
        response = client.post("/api/auth/login", json={"email": user.email, "password": "WrongPassword1"})
        assert response.status_code == 401
    locked = client.post("/api/auth/login", json={"email": user.email, "password": "Testing12345"})
    assert locked.status_code == 401
    assert "Too many failed attempts" in locked.json()["detail"]
    assert db.scalar(select(AuditLog).where(AuditLog.action == "auth.login_locked", AuditLog.email == user.email))


def test_tampered_token_rejected(client, make_user):
    _, headers = make_user("admin")
    token = headers["Authorization"].split()[1]
    tampered = token[:-4] + ("AAAA" if not token.endswith("AAAA") else "BBBB")
    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {tampered}"})
    assert response.status_code == 401
    assert client.get("/api/auth/me").status_code == 401


def test_role_checks(client, make_user):
    _, supervisor = make_user("supervisor", ["L2"])
    _, manager = make_user("manager")
    _, admin = make_user("admin")
    assert client.get("/api/admin/users", headers=supervisor).status_code == 403
    assert client.get("/api/admin/users", headers=manager).status_code == 403
    assert client.get("/api/admin/users", headers=admin).status_code == 200
    assert client.get("/api/admin/rules", headers=manager).status_code == 200


def test_supervisor_only_sees_own_lines(client, make_user, db):
    _, headers = make_user("supervisor", ["L2"])
    l1_loss = db.scalar(select(Loss).where(Loss.line_code == "L1").limit(1))
    assert client.get(f"/api/losses/{l1_loss.id}", headers=headers).status_code == 404
    listing = client.get("/api/losses?page_size=100", headers=headers).json()
    assert listing["total"] > 0
    assert {item["line"] for item in listing["items"]} == {"L2"}
    assert client.get("/api/losses?line=L1", headers=headers).status_code == 404
    summary = client.get("/api/dashboard/summary", headers=headers).json()
    assert summary["lines"] == ["L2"]


def test_sql_injection_in_query_parameters(client, make_user):
    _, headers = make_user("manager")
    response = client.get("/api/losses", params={"machine": "M2-03' OR '1'='1", "line": "L2"}, headers=headers)
    assert response.status_code == 200
    assert response.json()["total"] == 0
    bad_sort = client.get("/api/losses", params={"sort": "rm; DROP TABLE losses"}, headers=headers)
    assert bad_sort.status_code == 422


def test_rate_limit_returns_429(client, monkeypatch):
    from losshunter.config import settings

    monkeypatch.setattr(settings, "rate_limit_auth", 3)
    codes = [client.post("/api/auth/login", json={"email": "x@kilang-test.my", "password": "Nope12345678"}
                         ).status_code for _ in range(5)]
    assert codes[:3] == [401, 401, 401]
    assert codes[3] == 429


def test_admin_changes_are_audited(client, make_user, db):
    admin, admin_headers = make_user("admin")
    target, _ = make_user("supervisor", [])
    response = client.patch(f"/api/admin/users/{target.id}", json={"lines": ["L3"]}, headers=admin_headers)
    assert response.status_code == 200
    assert response.json()["lines"] == ["L3"]
    entry = db.scalar(select(AuditLog).where(AuditLog.action == "user.updated", AuditLog.target == f"user:{target.id}"))
    assert entry.detail["after"]["lines"] == ["L3"]
    bad = client.patch(f"/api/admin/users/{target.id}", json={"lines": ["L99"]}, headers=admin_headers)
    assert bad.status_code == 422
    own = client.patch(f"/api/admin/users/{admin.id}", json={"role": "supervisor"}, headers=admin_headers)
    assert own.status_code == 422
