import os
import re
import shutil
import tempfile
from pathlib import Path

import pytest
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]


def _test_database_url() -> str:
    # Uses a separate losshunter_test database so tests never touch demo data
    if os.environ.get("TEST_DATABASE_URL"):
        return os.environ["TEST_DATABASE_URL"]
    base = os.environ.get("DATABASE_URL") or dotenv_values(ROOT / ".env").get("DATABASE_URL") \
        or "postgresql+psycopg://losshunter:losshunter@localhost:5434/losshunter"
    return re.sub(r"/[^/]+$", "/losshunter_test", base)


def _test_factory_path() -> Path:
    # Tests run against a temporary copy of the demo factory, so saving settings never touches config/factory.yaml
    folder = Path(tempfile.mkdtemp(prefix="losshunter-config-"))
    shutil.copy(ROOT / "config" / "demo" / "factory.yaml", folder / "factory.yaml")
    return folder / "factory.yaml"


TEST_DATABASE_URL = _test_database_url()
os.environ["FACTORY_CONFIG_PATH"] = str(_test_factory_path())
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["LLM_PROVIDER"] = "none"
os.environ["EMBEDDING_PROVIDER"] = "local"
os.environ["OPENAI_API_KEY"] = ""
os.environ["LANGFUSE_PUBLIC_KEY"] = ""
os.environ["LANGFUSE_SECRET_KEY"] = ""
os.environ["SMTP_HOST"] = ""
os.environ["TELEGRAM_BOT_TOKEN"] = ""
os.environ["WEBHOOK_URL"] = ""
os.environ["JWT_SECRET"] = "test-secret-that-is-long-enough-for-hs256-signing"
os.environ["INGEST_API_KEY"] = "test-ingest-key"
os.environ["RATE_LIMIT_DEFAULT"] = "10000"
os.environ["RATE_LIMIT_AUTH"] = "10000"
os.environ["RATE_LIMIT_CHAT"] = "10000"
os.environ["RATE_LIMIT_UPLOAD"] = "10000"


def _ensure_database() -> bool:
    import psycopg

    plain = TEST_DATABASE_URL.replace("postgresql+psycopg://", "postgresql://")
    admin_url = re.sub(r"/[^/]+$", "/postgres", plain)
    name = plain.rsplit("/", 1)[1]
    try:
        with psycopg.connect(admin_url, autocommit=True, connect_timeout=3) as conn:
            exists = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone()
            if not exists:
                conn.execute(f'CREATE DATABASE "{name}"')
        return True
    except psycopg.OperationalError:
        return False


DB_AVAILABLE = _ensure_database()


def pytest_collection_modifyitems(config, items):
    if DB_AVAILABLE:
        return
    skip = pytest.mark.skip(reason="PostgreSQL test database not reachable; start it with docker compose up -d db")
    for item in items:
        if "db" in item.keywords:
            item.add_marker(skip)


@pytest.fixture(scope="session")
def seeded(tmp_path_factory):
    # Creates the tables and loads the full simulated dataset once per test session
    from sqlalchemy import text

    from losshunter.db import SessionLocal, create_tables
    from losshunter.detect import run_detection, sync_machines
    from losshunter.factory import load_factory
    from losshunter.ingest.pipeline import ingest_rows
    from losshunter.simulator import END, START, generate
    from losshunter.cli import PLANT_TABLES, _read_csv

    create_tables()
    out_dir = tmp_path_factory.mktemp("sim")
    factory = load_factory()
    generate(factory, out_dir)
    with SessionLocal() as db:
        db.execute(text(f"TRUNCATE {', '.join(PLANT_TABLES)}, audit_log, email_tokens, users "
                        "RESTART IDENTITY CASCADE"))
        db.commit()
        sync_machines(db, factory)
        for kind in ["events", "counts", "meter", "notes", "bills"]:
            ingest_rows(db, kind, _read_csv(out_dir / f"{kind}.csv"), "simulator")
        run_detection(db, START, END)
    return out_dir


@pytest.fixture()
def db(seeded):
    from losshunter.db import SessionLocal

    with SessionLocal() as session:
        yield session


@pytest.fixture(autouse=True)
def outbox(tmp_path, monkeypatch):
    # Sends notifications to a temporary outbox folder
    from losshunter import learning
    from losshunter.config import settings

    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(learning, "EVAL_CASES_PATH", tmp_path / "eval" / "corrections.jsonl")
    yield tmp_path / "outbox"


@pytest.fixture()
def client(seeded):
    from fastapi.testclient import TestClient

    from losshunter.api import app
    from losshunter.ratelimit import limiter

    limiter.reset()
    with TestClient(app) as test_client:
        yield test_client


_counter = {"n": 0}


@pytest.fixture()
def make_user(seeded):
    # Creates a verified user and returns (user, auth headers)
    from losshunter.auth.security import create_access_token
    from losshunter.auth.service import create_user_direct
    from losshunter.db import SessionLocal

    def factory(role: str = "supervisor", lines: list[str] | None = None):
        _counter["n"] += 1
        with SessionLocal() as session:
            user = create_user_direct(session, f"user{_counter['n']}.{role}@serimaju-test.com",
                                      f"Test {role}", "Testing12345", role, lines or [])
            token = create_access_token(user.id, user.role)
        return user, {"Authorization": f"Bearer {token}"}

    return factory


class FakeStructured:
    def __init__(self, parent, schema):
        self.parent = parent
        self.schema = schema

    def invoke(self, messages, config=None):
        self.parent.calls.append((self.schema.__name__, messages))
        queue = self.parent.outputs.get(self.schema.__name__, [])
        if not queue:
            raise RuntimeError(f"No fake output queued for {self.schema.__name__}")
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class FakeToolModel:
    def __init__(self, parent):
        self.parent = parent

    def invoke(self, messages, config=None):
        self.parent.calls.append(("tools", messages))
        return self.parent.tool_turns.pop(0)


class FakeChatModel:
    """Stands in for the LLM: returns queued structured outputs and tool-calling turns."""

    def __init__(self):
        self.outputs: dict[str, list] = {}
        self.tool_turns: list = []
        self.calls: list = []

    def queue(self, schema_name: str, *items):
        self.outputs.setdefault(schema_name, []).extend(items)

    def with_structured_output(self, schema):
        return FakeStructured(self, schema)

    def bind_tools(self, tools):
        return FakeToolModel(self)


@pytest.fixture()
def fake_llm(monkeypatch):
    # Switches the AI on with a fake model, for testing the graphs without an API key
    from losshunter.ai import bills, cause_finder, chat
    from losshunter.config import settings

    model = FakeChatModel()
    monkeypatch.setattr(settings, "llm_provider", "openai")
    monkeypatch.setattr(settings, "openai_api_key", "fake-key-for-tests")
    for module in (cause_finder, chat, bills):
        monkeypatch.setattr(module, "get_chat_model", lambda: model)
    yield model
