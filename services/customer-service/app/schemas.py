from datetime import date, datetime
from typing import Literal

from insurance_common.timeutil import age_on, business_today
from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator

OccupationClass = Literal["LOW", "MEDIUM", "HIGH"]
MIN_AGE, MAX_AGE = 18, 75  # BR-C1


class CustomerUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    full_name: str = Field(min_length=2, max_length=120)
    phone: str = Field(pattern=r"^\+[1-9][0-9]{9,14}$")  # BR-C3
    address_line: str = Field(min_length=3, max_length=200)
    city: str = Field(min_length=2, max_length=80)
    state: str = Field(min_length=2, max_length=80)
    postal_code: str = Field(pattern=r"^[1-9][0-9]{5}$")  # BR-C3
    occupation_class: OccupationClass
    smoker: bool


class CustomerCreate(CustomerUpdate):
    date_of_birth: date

    @field_validator("date_of_birth")
    @classmethod
    def age_in_range(cls, v: date) -> date:
        age = age_on(v, business_today())
        if not MIN_AGE <= age <= MAX_AGE:
            raise ValueError(f"customer age must be between {MIN_AGE} and {MAX_AGE} (BR-C1)")
        return v


class CustomerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    user_id: str
    email: str
    full_name: str
    date_of_birth: date
    phone: str
    address_line: str
    city: str
    state: str
    postal_code: str
    country: str
    occupation_class: OccupationClass
    smoker: bool
    kyc_status: Literal["NOT_STARTED", "PENDING", "VERIFIED", "REJECTED"] = "NOT_STARTED"
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def age(self) -> int:
        return age_on(self.date_of_birth, business_today())


class KycDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["APPROVE", "REJECT"]
    reason: str | None = Field(default=None, max_length=1000)
