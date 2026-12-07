from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ProductCode = Literal["TERM_LIFE", "HEALTH", "MOTOR"]
PolicyStatus = Literal["PENDING_REVIEW", "APPROVED", "REJECTED", "ACTIVE"]


class QuoteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_code: ProductCode
    sum_insured: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    term_years: int = Field(ge=1, le=40)


class QuoteOut(BaseModel):
    id: str
    customer_user_id: str
    customer_id: str
    product_code: ProductCode
    sum_insured: str
    term_years: int
    age_at_quote: int
    smoker: bool
    occupation_class: str
    breakdown: dict
    total_premium: str
    rule_version: int
    calculation_id: str
    status: Literal["ACTIVE", "CONVERTED", "EXPIRED"]
    valid_until: datetime
    created_at: datetime


class ApplicationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    quote_id: str = Field(max_length=32)
    nominee_name: str = Field(min_length=2, max_length=120)
    nominee_relationship: Literal["SPOUSE", "CHILD", "PARENT", "SIBLING", "OTHER"]
    declarations_accepted: bool


class PolicyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    policy_number: str
    quote_id: str
    customer_user_id: str
    customer_id: str
    customer_name: str
    customer_email: str
    product_code: ProductCode
    sum_insured: str
    term_years: int
    annual_premium: str
    status: PolicyStatus
    nominee_name: str
    nominee_relationship: str
    start_date: date | None
    end_date: date | None
    submitted_at: datetime
    decided_at: datetime | None
    decided_by: str | None
    decision_reason: str | None
    activated_at: datetime | None
    payment_id: str | None


class DecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["APPROVE", "REJECT"]
    reason: str | None = Field(default=None, max_length=1000)
    decided_by: str = Field(min_length=1, max_length=64)


class StatusChangeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    from_status: str | None
    to_status: str
    actor: str
    reason: str | None
    at: datetime
