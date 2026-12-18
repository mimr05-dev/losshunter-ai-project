import pytest
from sqlalchemy import select

from losshunter import desktop
from losshunter.config import save_local_setting, settings
from losshunter.db import SessionLocal
from losshunter.models import User
from losshunter.routers import setup as setup_router


def test_first_start_writes_settings_with_new_secrets(tmp_path):
    env_path = desktop.prepare_home(tmp_path / "home")
    text = env_path.read_text(encoding="utf-8")
    secret = next(line.split("=", 1)[1] for line in text.splitlines() if line.startswith("JWT_SECRET="))
    assert len(secret) >= 32
    assert (tmp_path / "home" / "config").is_dir() and (tmp_path / "home" / "logs").is_dir()
    desktop.prepare_home(tmp_path / "home")
    assert env_path.read_text(encoding="utf-8") == text


def test_setup_code_uses_unambiguous_letters():
    code = desktop.new_setup_code()
    assert len(code) == 8 and all(letter in desktop.SETUP_CODE_LETTERS for letter in code)


def test_saving_a_setting_replaces_its_line(tmp_path, monkeypatch):
    env_path = tmp_path / ".env"
    env_path.write_text("JWT_SECRET=abc\nOPENAI_API_KEY=\nMQTT_HOST=\n", encoding="utf-8")
    monkeypatch.setattr(settings, "local_env_path", str(env_path))
    monkeypatch.setattr(settings, "telegram_chat_id", "")
    save_local_setting("TELEGRAM_CHAT_ID", "12345")
    save_local_setting("TELEGRAM_CHAT_ID", "67890")
    lines = env_path.read_text(encoding="utf-8").splitlines()
    assert lines.count("TELEGRAM_CHAT_ID=67890") == 1 and "JWT_SECRET=abc" in lines
    assert settings.telegram_chat_id == "67890"


@pytest.mark.db
def test_first_admin_is_closed_outside_the_desktop_app(client, monkeypatch):
    monkeypatch.setattr(settings, "setup_code", "")
    assert client.get("/api/setup/first-run").json()["needs_admin"] is False
    response = client.post("/api/setup/first-admin", json={
        "setup_code": "ANYTHING", "email": "boss@bukitjaya.com.my", "full_name": "Boss", "password": "Factory2026x"})
    assert response.status_code == 409


@pytest.mark.db
def test_first_admin_needs_the_setup_code_and_saves_the_key(client, monkeypatch, tmp_path):
    env_path = tmp_path / ".env"
    env_path.write_text("OPENAI_API_KEY=\n", encoding="utf-8")
    monkeypatch.setattr(settings, "setup_code", "K7Q2M9XD")
    monkeypatch.setattr(settings, "local_env_path", str(env_path))
    monkeypatch.setattr(settings, "openai_api_key", settings.openai_api_key)
    monkeypatch.setattr(setup_router, "needs_first_admin", lambda db: bool(settings.setup_code))
    body = {"setup_code": "WRONG000", "email": "owner@bukitjaya.com.my", "full_name": "Hafiz Owner",
            "password": "Factory2026x", "openai_api_key": "sk-test-key"}

    assert client.get("/api/setup/first-run").json()["needs_admin"] is True
    assert client.post("/api/setup/first-admin", json=body).status_code == 403

    body["setup_code"] = "k7q2m9xd"
    created = client.post("/api/setup/first-admin", json=body)
    assert created.status_code == 200 and created.json()["email"] == "owner@bukitjaya.com.my"
    assert "OPENAI_API_KEY=sk-test-key" in env_path.read_text(encoding="utf-8")
    assert settings.setup_code == ""
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == "owner@bukitjaya.com.my"))
        assert user.role == "admin" and user.is_verified
    assert client.post("/api/setup/first-admin", json=body).status_code == 409


def test_a_startup_error_is_saved_to_the_crash_log(tmp_path, monkeypatch):
    monkeypatch.setenv("LOSSHUNTER_HOME", str(tmp_path / "home"))

    def broken_start():
        raise RuntimeError("pg_ctl timed out")

    monkeypatch.setattr(desktop, "run", broken_start)
    with pytest.raises(SystemExit) as stopped:
        desktop.main()
    assert stopped.value.code == 1
    crash_log = (tmp_path / "home" / "logs" / "crash.log").read_text(encoding="utf-8")
    assert "pg_ctl timed out" in crash_log


def test_windows_lets_initdb_create_the_data_folder(tmp_path, monkeypatch):
    calls = []
    pgdata = tmp_path / "pgdata"
    pgdata.mkdir()
    (pgdata / "postmaster.opts").write_text("left over", encoding="utf-8")

    class FakeCommands:
        @staticmethod
        def initdb(args, pgdata):
            calls.append((args, pgdata.exists()))

    monkeypatch.setitem(__import__("sys").modules, "pgserver._commands", FakeCommands)
    desktop.initialise_database_folder(pgdata)
    assert calls == [(["--auth=trust", "--auth-local=trust", "--encoding=utf8", "-U", "postgres"], False)]
