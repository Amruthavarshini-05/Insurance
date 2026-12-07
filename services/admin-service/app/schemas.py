from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class PolicySummary(BaseModel):
    id: str
    policy_number: str
    customer_name: str
    customer_user_id: str
    product_code: str
    sum_insured: str
    term_years: int
    annual_premium: str
    status: str
    nominee_name: str
    submitted_at: datetime


class ReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["APPROVE", "REJECT"]
    reason: str | None = Field(default=None, max_length=1000)


class ReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    policy_id: str
    policy_number: str
    decision: Literal["APPROVE", "REJECT"]
    reason: str | None
    reviewer_user_id: str
    resulting_status: str
    created_at: datetime


class CampaignRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    audience: Literal["ALL_CUSTOMERS", "USER"]
    recipient_user_id: str | None = Field(default=None, max_length=64)
    subject: str = Field(min_length=3, max_length=150)
    body: str = Field(min_length=3, max_length=5000)
    channels: list[Literal["IN_APP", "EMAIL"]] = Field(min_length=1)

    @model_validator(mode="after")
    def recipient_rules(self):
        if self.audience == "USER" and not self.recipient_user_id:
            raise ValueError("recipient_user_id is required when audience is USER")
        if self.audience == "ALL_CUSTOMERS":
            self.recipient_user_id = None
        self.channels = list(dict.fromkeys(self.channels))
        return self


class CampaignOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    audience: str
    recipient_user_id: str | None
    subject: str
    channels: list[str]
    sent_by: str
    notification_id: str
    delivered_count: int
    created_at: datetime


class ProductStats(BaseModel):
    quotes: int = 0
    policies_submitted: int = 0
    policies_active: int = 0
    premium_collected: str = "0.00"


class ClaimStats(BaseModel):
    submitted: int
    awaiting_officer: int
    awaiting_customer: int
    approved: int
    rejected: int
    amount_approved: str


class Summary(BaseModel):
    generated_at: datetime
    users_registered: int
    quotes_created: int
    policies_submitted: int
    policies_approved: int
    policies_rejected: int
    policies_active: int
    payments_succeeded: int
    payments_failed: int
    premium_collected: str
    approval_rate: float | None
    claims: ClaimStats
    by_product: dict[str, ProductStats]


class EventRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    event_id: str
    type: str
    producer: str
    occurred_at: str
    data: dict
