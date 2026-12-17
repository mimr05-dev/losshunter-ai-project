import re
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

EVENT_STATES = ("run", "stop", "changeover", "idle", "off")
SPECIAL_REASONS = ("changeover", "planned_maintenance", "no_order", "break", "weekend", "manual_stop")
PERIOD_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


class Record(BaseModel):
    # Rejects unknown fields so a mislabelled column cannot slip through
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class EventIn(Record):
    machine_code: str = Field(min_length=1, max_length=32)
    start_at: datetime
    end_at: datetime
    state: str
    reason_code: str | None = Field(default=None, max_length=32)
    planned: bool = False

    @field_validator("state")
    @classmethod
    def check_state(cls, value: str) -> str:
        value = value.lower()
        if value not in EVENT_STATES:
            raise ValueError(f"state must be one of {', '.join(EVENT_STATES)}")
        return value

    @field_validator("reason_code", mode="before")
    @classmethod
    def blank_to_none(cls, value):
        if value is None or str(value).strip() == "":
            return None
        return value

    @field_validator("start_at", "end_at")
    @classmethod
    def drop_timezone(cls, value: datetime) -> datetime:
        return value.replace(tzinfo=None, microsecond=0)

    @model_validator(mode="after")
    def check_times(self) -> "EventIn":
        if self.end_at <= self.start_at:
            raise ValueError("end_at must be after start_at")
        if (self.end_at - self.start_at).total_seconds() > 24 * 3600:
            raise ValueError("A single event cannot last more than 24 hours")
        return self


class CountIn(Record):
    machine_code: str = Field(min_length=1, max_length=32)
    shift_date: date
    shift_code: str = Field(min_length=1, max_length=8)
    total_count: int = Field(ge=0)
    scrap_count: int = Field(ge=0)

    @model_validator(mode="after")
    def check_scrap(self) -> "CountIn":
        if self.scrap_count > self.total_count:
            raise ValueError("scrap_count cannot be higher than total_count")
        return self


class MeterIn(Record):
    machine_code: str = Field(min_length=1, max_length=32)
    read_at: datetime
    kwh: float = Field(ge=0)

    @field_validator("read_at")
    @classmethod
    def check_interval(cls, value: datetime) -> datetime:
        value = value.replace(tzinfo=None)
        if value.minute not in (0, 30) or value.second != 0 or value.microsecond != 0:
            raise ValueError("read_at must be the start of a 30-minute interval (hh:00 or hh:30)")
        return value


class NoteIn(Record):
    line_code: str = Field(min_length=1, max_length=32)
    machine_code: str | None = Field(default=None, max_length=32)
    shift_date: date
    shift_code: str = Field(min_length=1, max_length=8)
    author: str = Field(min_length=1, max_length=80)
    author_position: str = Field(default="", max_length=40)
    text: str = Field(min_length=1, max_length=4000)

    @field_validator("machine_code", mode="before")
    @classmethod
    def blank_to_none(cls, value):
        if value is None or str(value).strip() == "":
            return None
        return value


class BillIn(Record):
    period: str
    kwh: float = Field(gt=0, le=100_000_000)
    amount_rm: float = Field(gt=0, le=100_000_000)
    max_demand_kw: float | None = Field(default=None, ge=0, le=1_000_000)
    raw_text: str = Field(default="", max_length=20_000)

    @field_validator("period")
    @classmethod
    def check_period(cls, value: str) -> str:
        if not PERIOD_PATTERN.match(value):
            raise ValueError("period must look like YYYY-MM")
        return value

    @model_validator(mode="after")
    def check_rate(self) -> "BillIn":
        rate = self.amount_rm / self.kwh
        if rate < 0.05 or rate > 5:
            raise ValueError(f"Bill works out at RM{rate:.2f} per kWh, which is not a realistic tariff")
        return self


RECORD_MODELS = {
    "events": EventIn,
    "counts": CountIn,
    "meter": MeterIn,
    "notes": NoteIn,
    "bills": BillIn,
}
