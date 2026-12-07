from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Method = Literal["CARD", "UPI", "NETBANKING"]


class PaymentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")  # rejects amount / card_number / cvv (BR-PAY1, BR-PAY4)
    policy_id: str = Field(max_length=32)
    method: Method
    payment_token: str = Field(pattern=r"^tok_[A-Za-z0-9_]{3,64}$")


class PaymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    policy_id: str
    policy_number: str
    customer_user_id: str
    amount: str
    currency: Literal["INR"]
    method: Method
    status: Literal["SUCCEEDED", "FAILED"]
    provider_ref: str | None
    failure_reason: str | None
    created_at: datetime
