from typing import Literal

from pydantic import BaseModel, Field

Currency = Literal["USD", "INR", "EUR", "GBP", "other"]
Timeline = Literal["now", "1_3_months", "3_6_months", "later", "unknown"]
Tier = Literal["hot", "warm", "cold"]


class LeadInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    message: str = Field(min_length=1, max_length=4000)
    source: str = Field(default="website", max_length=50)


class LeadFacts(BaseModel):
    company: str | None = Field(default=None, max_length=200)
    role: str | None = Field(default=None, max_length=100)
    team_size: int | None = Field(default=None, ge=1, le=1_000_000)
    budget_amount: float | None = Field(default=None, gt=0)
    budget_currency: Currency | None = None
    timeline: Timeline = "unknown"
    decision_maker: bool | None = None
    need: str = Field(default="", max_length=300)
    is_spam: bool = False


class Qualification(BaseModel):
    score: int = Field(ge=0, le=100)
    tier: Tier
    reasons: list[str]
