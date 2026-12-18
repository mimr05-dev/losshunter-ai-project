from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SignUpIn(Strict):
    email: str = Field(max_length=254)
    full_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=128)


class FirstAdminIn(Strict):
    setup_code: str = Field(min_length=1, max_length=32)
    email: str = Field(max_length=254)
    full_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=128)
    openai_api_key: str = Field(default="", max_length=300)


class LoginIn(Strict):
    email: str = Field(max_length=254)
    password: str = Field(min_length=1, max_length=128)


class TokenIn(Strict):
    token: str = Field(min_length=10, max_length=200)


class EmailIn(Strict):
    email: str = Field(max_length=254)


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    lines: list[str]
    is_verified: bool
    is_active: bool


class DecisionIn(Strict):
    action: Literal["approve", "dismiss", "wrong_cause"]
    correct_cause: str | None = Field(default=None, max_length=32)
    reason: str = Field(default="", max_length=500)


class ResolveIn(Strict):
    note: str = Field(min_length=3, max_length=500)


class NoteReviewIn(Strict):
    action: Literal["approve", "reject"]
    reason: str = Field(default="", max_length=300)


class ChatTurn(Strict):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=2000)


class ChatIn(Strict):
    message: str = Field(min_length=1, max_length=1000)
    history: list[ChatTurn] = Field(default_factory=list, max_length=12)


class ReportBuildIn(Strict):
    kind: Literal["monthly", "weekly"]
    period: str = Field(description="YYYY-MM for monthly, YYYY-MM-DD week start for weekly",
                        pattern=r"^\d{4}-\d{2}(-\d{2})?$")


class UserCreateIn(Strict):
    email: str = Field(max_length=254)
    full_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=128)
    role: Literal["supervisor", "manager", "admin"]
    lines: list[str] = Field(default_factory=list, max_length=50)


class UserUpdateIn(Strict):
    role: Literal["supervisor", "manager", "admin"] | None = None
    lines: list[str] | None = Field(default=None, max_length=50)
    is_active: bool | None = None


class RuleApproveIn(Strict):
    action_type: str | None = Field(default=None, max_length=32)
    suggested_action: str | None = Field(default=None, max_length=500)


class DetectIn(Strict):
    start: date
    end: date


class AnalyseIn(Strict):
    limit: int = Field(default=10, ge=1, le=100)
