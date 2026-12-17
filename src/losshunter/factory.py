import re
import shutil
import threading
from datetime import datetime, time, timedelta
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator

from losshunter.config import settings

WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
LOSS_TYPES = ["downtime", "slow_running", "scrap", "idle_energy"]
CODE_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-]{0,31}$")


def parse_hhmm(value: str) -> time:
    # Converts "HH:MM" into a time object
    return datetime.strptime(value, "%H:%M").time()


class Company(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    timezone: str = "Asia/Kuala_Lumpur"
    currency: str = "RM"


class Shift(BaseModel):
    code: str = Field(min_length=1, max_length=8)
    start: str
    end: str
    break_minutes: int = Field(ge=0, le=240)

    @field_validator("start", "end")
    @classmethod
    def check_time(cls, value: str) -> str:
        parse_hhmm(value)
        return value

    @property
    def length_minutes(self) -> int:
        # Shift length, handling shifts that cross midnight
        start = datetime.combine(datetime.min, parse_hhmm(self.start))
        end = datetime.combine(datetime.min, parse_hhmm(self.end))
        if end <= start:
            end += timedelta(days=1)
        return int((end - start).total_seconds() // 60)

    @property
    def planned_minutes(self) -> int:
        return self.length_minutes - self.break_minutes

    def window(self, day) -> tuple[datetime, datetime]:
        # Start and end datetimes of this shift when it starts on the given date
        start = datetime.combine(day, parse_hhmm(self.start))
        return start, start + timedelta(minutes=self.length_minutes)


class Tariff(BaseModel):
    peak_rate_rm_per_kwh: float = Field(gt=0, le=10)
    off_peak_rate_rm_per_kwh: float = Field(gt=0, le=10)
    peak_start: str = "08:00"
    peak_end: str = "22:00"
    peak_days: list[str] = Field(default_factory=lambda: WEEKDAYS[:5])
    max_demand_rm_per_kw: float = Field(ge=0, le=500)

    @field_validator("peak_start", "peak_end")
    @classmethod
    def check_time(cls, value: str) -> str:
        parse_hhmm(value)
        return value

    @field_validator("peak_days")
    @classmethod
    def check_days(cls, value: list[str]) -> list[str]:
        for day in value:
            if day not in WEEKDAYS:
                raise ValueError(f"Unknown day: {day}")
        return value

    def rate_at(self, moment: datetime) -> float:
        # Tariff rate for a reading taken at this moment
        day = WEEKDAYS[moment.weekday()]
        clock = moment.time()
        in_peak = parse_hhmm(self.peak_start) <= clock < parse_hhmm(self.peak_end)
        if day in self.peak_days and in_peak:
            return self.peak_rate_rm_per_kwh
        return self.off_peak_rate_rm_per_kwh


class Machine(BaseModel):
    code: str
    name: str = Field(min_length=1, max_length=120)
    ideal_cycle_seconds: float = Field(gt=0, le=86_400)
    profit_per_part_rm: float = Field(ge=0, le=100_000)
    material_cost_per_part_rm: float = Field(ge=0, le=100_000)
    running_kw: float = Field(gt=0, le=5_000)
    idle_kw: float = Field(ge=0, le=5_000)
    standby_kw: float = Field(ge=0, le=5_000)
    standard_changeover_minutes: int = Field(ge=0, le=1_440)

    @field_validator("code")
    @classmethod
    def check_code(cls, value: str) -> str:
        if not CODE_PATTERN.match(value):
            raise ValueError("Machine code may use letters, digits, - and _ only")
        return value

    @property
    def ideal_cycle_minutes(self) -> float:
        return self.ideal_cycle_seconds / 60


class Line(BaseModel):
    code: str
    name: str = Field(min_length=1, max_length=120)
    machines: list[Machine] = Field(min_length=1)

    @field_validator("code")
    @classmethod
    def check_code(cls, value: str) -> str:
        if not CODE_PATTERN.match(value):
            raise ValueError("Line code may use letters, digits, - and _ only")
        return value


class Cause(BaseModel):
    code: str
    label: str
    loss_types: list[str]

    @field_validator("loss_types")
    @classmethod
    def check_loss_types(cls, value: list[str]) -> list[str]:
        for loss_type in value:
            if loss_type not in LOSS_TYPES:
                raise ValueError(f"Unknown loss type: {loss_type}")
        return value


class Alerts(BaseModel):
    long_stop_minutes: int = Field(ge=1, le=1_440)
    shift_loss_rm: float = Field(gt=0)
    baseline_multiplier: float = Field(ge=1)
    baseline_days: int = Field(ge=7, le=365)
    baseline_min_rm: float = Field(ge=0)
    min_loss_rm: float = Field(ge=0)
    analyse_min_rm: float = Field(ge=0)
    analyse_min_idle_rm: float = Field(ge=0)


class Learning(BaseModel):
    rule_suggestion_threshold: int = Field(ge=2, le=50)
    similar_cases: int = Field(ge=0, le=20)


class ScheduleSetting(BaseModel):
    enabled: bool
    hour: int = Field(ge=0, le=23)
    day_of_month: int = Field(default=1, ge=1, le=28)
    weekday: str = "mon"

    @field_validator("weekday")
    @classmethod
    def check_weekday(cls, value: str) -> str:
        if value not in WEEKDAYS:
            raise ValueError(f"Unknown day: {value}")
        return value


class Reports(BaseModel):
    monthly: ScheduleSetting
    weekly: ScheduleSetting
    top_losses: int = Field(ge=1, le=50)
    oee_target: float = Field(default=0.8, gt=0, le=1)
    email_recipients: list[str] = Field(default_factory=list)
    telegram: bool = True


class FactoryConfig(BaseModel):
    company: Company
    shifts: list[Shift] = Field(min_length=1)
    working_days: list[str]
    tariff: Tariff
    lines: list[Line] = Field(min_length=1)
    alarm_codes: dict[str, str] = Field(default_factory=dict)
    causes: list[Cause] = Field(min_length=1)
    actions: list[str] = Field(min_length=1)
    alerts: Alerts
    learning: Learning
    reports: Reports

    @field_validator("working_days")
    @classmethod
    def check_days(cls, value: list[str]) -> list[str]:
        for day in value:
            if day not in WEEKDAYS:
                raise ValueError(f"Unknown day: {day}")
        return value

    @model_validator(mode="after")
    def check_unique_codes(self) -> "FactoryConfig":
        line_codes = [line.code for line in self.lines]
        machine_codes = [m.code for line in self.lines for m in line.machines]
        shift_codes = [shift.code for shift in self.shifts]
        cause_codes = [cause.code for cause in self.causes]
        for label, codes in [("line", line_codes), ("machine", machine_codes),
                             ("shift", shift_codes), ("cause", cause_codes)]:
            if len(codes) != len(set(codes)):
                raise ValueError(f"Duplicate {label} codes in factory.yaml")
        if "unknown" not in cause_codes:
            raise ValueError("Causes must include 'unknown'")
        total_minutes = sum(shift.length_minutes for shift in self.shifts)
        if total_minutes > 24 * 60:
            raise ValueError("Shifts add up to more than 24 hours")
        return self

    def machine(self, code: str) -> Machine | None:
        for line in self.lines:
            for machine in line.machines:
                if machine.code == code:
                    return machine
        return None

    def line_of(self, machine_code: str) -> str | None:
        for line in self.lines:
            if any(m.code == machine_code for m in line.machines):
                return line.code
        return None

    def machines(self) -> list[tuple[str, Machine]]:
        return [(line.code, m) for line in self.lines for m in line.machines]

    def cause_codes(self) -> list[str]:
        return [cause.code for cause in self.causes]

    def causes_for(self, loss_type: str) -> list[str]:
        return [cause.code for cause in self.causes if loss_type in cause.loss_types]

    def is_working_day(self, day) -> bool:
        return WEEKDAYS[day.weekday()] in self.working_days


class FactoryNotConfigured(RuntimeError):
    """Raised when config/factory.yaml does not exist yet."""


def factory_configured(path: Path | None = None) -> bool:
    # True once an admin has saved factory settings or the demo factory has been installed
    return Path(path or settings.factory_config_path).exists()


def starter_factory() -> dict:
    # Draft settings for the setup wizard: general defaults from the demo factory, no company, lines or alarm codes
    demo = load_factory(settings.demo_factory_config_path).model_dump()
    demo["company"]["name"] = ""
    demo["lines"] = []
    demo["alarm_codes"] = {}
    demo["reports"]["email_recipients"] = []
    return demo


_lock = threading.Lock()
_cache: dict = {"mtime": None, "config": None, "path": None}


def load_factory(path: Path | None = None) -> FactoryConfig:
    # Reads factory.yaml, reloading it when the file changes
    path = Path(path or settings.factory_config_path)
    if not path.exists():
        raise FactoryNotConfigured(
            "The factory is not set up yet. An admin sets it up on the Setup page, "
            "or run 'python -m losshunter.cli simulate' to load the demo factory.")
    mtime = path.stat().st_mtime
    with _lock:
        if _cache["config"] is not None and _cache["mtime"] == mtime and _cache["path"] == path:
            return _cache["config"]
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        config = FactoryConfig.model_validate(raw)
        _cache.update(mtime=mtime, config=config, path=path)
        return config


def save_factory(config: FactoryConfig, path: Path | None = None) -> Path:
    # Writes a validated config to factory.yaml, keeping a timestamped copy of the old file
    path = Path(path or settings.factory_config_path)
    history_dir = path.parent / "history"
    history_dir.mkdir(exist_ok=True)
    if path.exists():
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        shutil.copy2(path, history_dir / f"factory-{stamp}.yaml")
    text = yaml.safe_dump(config.model_dump(), sort_keys=False, allow_unicode=True)
    tmp = path.with_suffix(".yaml.tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)
    with _lock:
        _cache.update(mtime=None, config=None, path=None)
    return path
