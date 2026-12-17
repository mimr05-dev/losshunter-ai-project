from datetime import date, datetime, timezone

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

EMBEDDING_DIM = 1536


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


# Plant data. Machine timestamps are factory local time (factory.yaml company.timezone).

class MachineRow(Base):
    __tablename__ = "machines"

    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    line_code: Mapped[str] = mapped_column(String(32), index=True)
    name: Mapped[str] = mapped_column(String(120))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (
        UniqueConstraint("machine_code", "start_at", name="uq_event_machine_start"),
        Index("ix_event_machine_time", "machine_code", "start_at", "end_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    machine_code: Mapped[str] = mapped_column(String(32), ForeignKey("machines.code"))
    start_at: Mapped[datetime] = mapped_column(DateTime)
    end_at: Mapped[datetime] = mapped_column(DateTime)
    # run, stop, changeover, idle, off
    state: Mapped[str] = mapped_column(String(16))
    reason_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    planned: Mapped[bool] = mapped_column(Boolean, default=False)
    source: Mapped[str] = mapped_column(String(16), default="simulator")


class ProductionCount(Base):
    __tablename__ = "production_counts"
    __table_args__ = (
        UniqueConstraint("machine_code", "shift_date", "shift_code", name="uq_count_machine_shift"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    machine_code: Mapped[str] = mapped_column(String(32), ForeignKey("machines.code"), index=True)
    shift_date: Mapped[date] = mapped_column(Date, index=True)
    shift_code: Mapped[str] = mapped_column(String(8))
    total_count: Mapped[int] = mapped_column(Integer)
    scrap_count: Mapped[int] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(16), default="simulator")


class MeterReading(Base):
    __tablename__ = "meter_readings"
    __table_args__ = (
        UniqueConstraint("machine_code", "read_at", name="uq_meter_machine_time"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    machine_code: Mapped[str] = mapped_column(String(32), ForeignKey("machines.code"))
    # Start of the 30-minute interval
    read_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    kwh: Mapped[float] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(16), default="simulator")


class ShiftNote(Base):
    __tablename__ = "shift_notes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    line_code: Mapped[str] = mapped_column(String(32), index=True)
    machine_code: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    shift_date: Mapped[date] = mapped_column(Date, index=True)
    shift_code: Mapped[str] = mapped_column(String(8))
    author: Mapped[str] = mapped_column(String(80))
    author_position: Mapped[str] = mapped_column(String(40), default="")
    text: Mapped[str] = mapped_column(Text)
    # clean or quarantined
    screen_status: Mapped[str] = mapped_column(String(16), default="clean")
    screen_reasons: Mapped[list] = mapped_column(JSONB, default=list)
    # pending, approved, rejected; the AI only reads approved notes
    review_status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    reviewed_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    facts: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    source: Mapped[str] = mapped_column(String(16), default="simulator")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Bill(Base):
    __tablename__ = "bills"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # YYYY-MM
    period: Mapped[str] = mapped_column(String(7), unique=True)
    kwh: Mapped[float] = mapped_column(Float)
    amount_rm: Mapped[float] = mapped_column(Float)
    max_demand_kw: Mapped[float | None] = mapped_column(Float, nullable=True)
    raw_text: Mapped[str] = mapped_column(Text, default="")
    screen_status: Mapped[str] = mapped_column(String(16), default="clean")
    screen_reasons: Mapped[list] = mapped_column(JSONB, default=list)
    # llm, regex or manual
    extracted_by: Mapped[str] = mapped_column(String(16), default="manual")
    source: Mapped[str] = mapped_column(String(16), default="simulator")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# Calculated data

class ShiftMetric(Base):
    __tablename__ = "shift_metrics"
    __table_args__ = (
        UniqueConstraint("machine_code", "shift_date", "shift_code", name="uq_metric_machine_shift"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    machine_code: Mapped[str] = mapped_column(String(32), index=True)
    line_code: Mapped[str] = mapped_column(String(32), index=True)
    shift_date: Mapped[date] = mapped_column(Date, index=True)
    shift_code: Mapped[str] = mapped_column(String(8))
    planned_minutes: Mapped[float] = mapped_column(Float)
    downtime_minutes: Mapped[float] = mapped_column(Float)
    run_minutes: Mapped[float] = mapped_column(Float)
    total_count: Mapped[int] = mapped_column(Integer)
    good_count: Mapped[int] = mapped_column(Integer)
    scrap_count: Mapped[int] = mapped_column(Integer)
    availability: Mapped[float | None] = mapped_column(Float, nullable=True)
    performance: Mapped[float | None] = mapped_column(Float, nullable=True)
    quality: Mapped[float | None] = mapped_column(Float, nullable=True)
    oee: Mapped[float | None] = mapped_column(Float, nullable=True)
    kwh: Mapped[float] = mapped_column(Float, default=0)
    energy_cost_rm: Mapped[float] = mapped_column(Float, default=0)
    kwh_per_good_unit: Mapped[float | None] = mapped_column(Float, nullable=True)
    bad_data: Mapped[bool] = mapped_column(Boolean, default=False)
    bad_data_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)


class Loss(Base):
    __tablename__ = "losses"
    __table_args__ = (
        UniqueConstraint("machine_code", "loss_type", "start_at", name="uq_loss_machine_type_start"),
        Index("ix_loss_line_date", "line_code", "shift_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    machine_code: Mapped[str] = mapped_column(String(32), index=True)
    line_code: Mapped[str] = mapped_column(String(32))
    # downtime, slow_running, scrap, idle_energy
    loss_type: Mapped[str] = mapped_column(String(16), index=True)
    shift_date: Mapped[date] = mapped_column(Date, index=True)
    shift_code: Mapped[str | None] = mapped_column(String(8), nullable=True)
    start_at: Mapped[datetime] = mapped_column(DateTime)
    end_at: Mapped[datetime] = mapped_column(DateTime)
    minutes: Mapped[float] = mapped_column(Float, default=0)
    lost_parts: Mapped[float] = mapped_column(Float, default=0)
    kwh: Mapped[float] = mapped_column(Float, default=0)
    rm: Mapped[float] = mapped_column(Float, index=True)
    baseline_rm: Mapped[float | None] = mapped_column(Float, nullable=True)
    reason_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    stop_count: Mapped[int] = mapped_column(Integer, default=0)
    # normal, abnormal, urgent
    severity: Mapped[str] = mapped_column(String(16), default="normal")
    urgent_reasons: Mapped[list] = mapped_column(JSONB, default=list)
    # open, approved, dismissed, corrected
    status: Mapped[str] = mapped_column(String(16), default="open", index=True)
    # pending, ai, rule, figures_only
    analysis_status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    analysis_attempts: Mapped[int] = mapped_column(Integer, default=0)
    analysis_errors: Mapped[list] = mapped_column(JSONB, default=list)
    cause_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    confidence: Mapped[str | None] = mapped_column(String(8), nullable=True)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    action_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    suggested_action: Mapped[str | None] = mapped_column(Text, nullable=True)
    citations: Mapped[list] = mapped_column(JSONB, default=list)
    rule_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("rules.id"), nullable=True)
    decided_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Set when the machine has been fixed after the cause was approved or corrected
    resolved_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# Self-improvement

class Correction(Base):
    __tablename__ = "corrections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    loss_id: Mapped[int] = mapped_column(Integer, ForeignKey("losses.id"), index=True)
    machine_code: Mapped[str] = mapped_column(String(32), index=True)
    loss_type: Mapped[str] = mapped_column(String(16))
    reason_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    ai_cause: Mapped[str | None] = mapped_column(String(32), nullable=True)
    correct_cause: Mapped[str] = mapped_column(String(32))
    reason: Mapped[str] = mapped_column(Text, default="")
    case_text: Mapped[str] = mapped_column(Text)
    embedding = mapped_column(Vector(EMBEDDING_DIM), nullable=True)
    embedding_model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Rule(Base):
    __tablename__ = "rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    machine_code: Mapped[str] = mapped_column(String(32), index=True)
    reason_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    loss_type: Mapped[str] = mapped_column(String(16))
    cause_code: Mapped[str] = mapped_column(String(32))
    action_type: Mapped[str] = mapped_column(String(32))
    suggested_action: Mapped[str] = mapped_column(Text)
    # pending, active, rejected, retired
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    supersedes_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    correction_ids: Mapped[list] = mapped_column(JSONB, default=list)
    approved_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# Reporting

class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    loss_id: Mapped[int] = mapped_column(Integer, ForeignKey("losses.id"), unique=True)
    message: Mapped[str] = mapped_column(Text)
    channels: Mapped[dict] = mapped_column(JSONB, default=dict)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Report(Base):
    __tablename__ = "reports"
    __table_args__ = (
        UniqueConstraint("kind", "period_start", name="uq_report_kind_period"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # monthly or weekly
    kind: Mapped[str] = mapped_column(String(16))
    period_start: Mapped[date] = mapped_column(Date)
    period_end: Mapped[date] = mapped_column(Date)
    content: Mapped[dict] = mapped_column(JSONB)
    text: Mapped[str] = mapped_column(Text)
    channels: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# Accounts and audit

class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    # supervisor, manager, admin
    role: Mapped[str] = mapped_column(String(16), default="supervisor")
    lines: Mapped[list] = mapped_column(JSONB, default=list)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    failed_logins: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_login: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EmailToken(Base):
    __tablename__ = "email_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    purpose: Mapped[str] = mapped_column(String(16), default="verify")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    email: Mapped[str | None] = mapped_column(String(254), nullable=True)
    action: Mapped[str] = mapped_column(String(64), index=True)
    target: Mapped[str | None] = mapped_column(String(120), nullable=True)
    detail: Mapped[dict] = mapped_column(JSONB, default=dict)
    ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
