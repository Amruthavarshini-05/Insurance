from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ClaimTypeT = Literal["HOSPITALISATION", "ACCIDENT_DAMAGE", "THEFT", "DEATH"]


class ClaimCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    policy_id: str = Field(min_length=1, max_length=64)
    claim_type: ClaimTypeT
    incident_date: date
    claimed_amount: float | str
    description: str = Field(min_length=10, max_length=2000)


class DecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["APPROVE", "REJECT", "REQUEST_DOCUMENTS"]
    approved_amount: float | str | None = None
    reason: str | None = Field(default=None, max_length=2000)
