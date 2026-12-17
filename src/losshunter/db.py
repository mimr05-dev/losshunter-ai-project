from collections.abc import Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from losshunter.config import settings

# Connection pool to PostgreSQL; pre_ping drops dead connections before use
engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_size=settings.db_pool_size,
    max_overflow=settings.db_max_overflow,
    pool_timeout=10,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def check_database() -> bool:
    # Returns True when a simple query succeeds
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def get_db() -> Iterator[Session]:
    # FastAPI dependency that opens one session per request
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Columns added after the first release, applied to databases created before them
ADDED_COLUMNS = [
    "ALTER TABLE losses ADD COLUMN IF NOT EXISTS resolved_by INTEGER REFERENCES users(id)",
    "ALTER TABLE losses ADD COLUMN IF NOT EXISTS resolved_at TIMESTAMPTZ",
    "ALTER TABLE losses ADD COLUMN IF NOT EXISTS resolution_note TEXT",
    "CREATE INDEX IF NOT EXISTS ix_losses_resolved_at ON losses (resolved_at)",
    "ALTER TABLE shift_notes ADD COLUMN IF NOT EXISTS author_position VARCHAR(40) NOT NULL DEFAULT ''",
    # Notes stored before reviews existed were already in use, so they start as approved
    "ALTER TABLE shift_notes ADD COLUMN IF NOT EXISTS review_status VARCHAR(16) NOT NULL DEFAULT 'approved'",
    "ALTER TABLE shift_notes ADD COLUMN IF NOT EXISTS reviewed_by INTEGER REFERENCES users(id)",
    "ALTER TABLE shift_notes ADD COLUMN IF NOT EXISTS reviewed_at TIMESTAMPTZ",
    "ALTER TABLE shift_notes ADD COLUMN IF NOT EXISTS review_note TEXT",
    "CREATE INDEX IF NOT EXISTS ix_shift_notes_review_status ON shift_notes (review_status)",
]


def create_tables() -> None:
    # Enables pgvector, creates any missing tables and adds any missing columns
    from losshunter import models

    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    models.Base.metadata.create_all(engine)
    with engine.begin() as conn:
        for statement in ADDED_COLUMNS:
            conn.execute(text(statement))
