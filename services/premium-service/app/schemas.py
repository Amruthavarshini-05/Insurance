from datetime import datetime
from decimal import Decimal
from typing import Literal

from insurance_common.timeutil import money
from pydantic import BaseModel, ConfigDict, Field, model_validator

ProductCode = Literal["TERM_LIFE", "HEALTH", "MOTOR"]
OccupationClass = Literal["LOW", "MEDIUM", "HIGH"]


class CalculationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_code: ProductCode
    sum_insured: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    term_years: int = Field(ge=1, le=40)
    age: int = Field(ge=0, le=120)
    smoker: bool
    occupation_class: OccupationClass


class BreakdownOut(BaseModel):
    base_premium: str
    age_factor: str
    risk_multiplier: str
    loaded_premium: str
    min_premium_applied: bool
    net_premium: str
    gst_rate: str
    gst: str
    total_premium: str


class CalculationOut(BaseModel):
    calculation_id: str
    product_code: ProductCode
    rule_version: int
    sum_insured: str
    term_years: int
    age: int
    smoker: bool
    occupation_class: OccupationClass
    breakdown: BreakdownOut
    total_premium: str
    calculated_at: datetime


class AgeBandIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    min_age: int = Field(ge=0)
    max_age: int = Field(le=120)
    factor: Decimal = Field(gt=0, le=20)


class OccupationLoadingsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    LOW: Decimal = Field(ge=0, le=5)
    MEDIUM: Decimal = Field(ge=0, le=5)
    HIGH: Decimal = Field(ge=0, le=5)


class PremiumRuleInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=3, max_length=80)
    base_rate_per_thousand: Decimal = Field(gt=0, le=1000)
    min_sum_insured: Decimal = Field(gt=0)
    max_sum_insured: Decimal = Field(gt=0)
    min_term_years: int = Field(ge=1)
    max_term_years: int = Field(le=40)
    age_bands: list[AgeBandIn] = Field(min_length=1)
    smoker_loading: Decimal = Field(ge=0, le=5)
    occupation_loadings: OccupationLoadingsIn
    min_premium: Decimal = Field(ge=0)
    gst_rate: Decimal = Field(ge=0, le=Decimal("0.5"))

    @model_validator(mode="after")
    def consistent(self):
        if self.min_sum_insured >= self.max_sum_insured:
            raise ValueError("min_sum_insured must be less than max_sum_insured")
        if self.min_term_years > self.max_term_years:
            raise ValueError("min_term_years must not exceed max_term_years")
        bands = sorted(self.age_bands, key=lambda b: b.min_age)
        for band in bands:
            if band.min_age > band.max_age:
                raise ValueError("age band min_age must not exceed max_age")
        for prev, nxt in zip(bands, bands[1:], strict=False):
            if nxt.min_age != prev.max_age + 1:
                raise ValueError("age bands must be contiguous and non-overlapping")
        self.age_bands = bands
        return self

    def to_document(self) -> dict:
        return {
            "name": self.name,
            "base_rate_per_thousand": str(self.base_rate_per_thousand),
            "min_sum_insured": str(money(self.min_sum_insured)),
            "max_sum_insured": str(money(self.max_sum_insured)),
            "min_term_years": self.min_term_years,
            "max_term_years": self.max_term_years,
            "age_bands": [
                {"min_age": b.min_age, "max_age": b.max_age, "factor": str(b.factor)} for b in self.age_bands
            ],
            "smoker_loading": str(self.smoker_loading),
            "occupation_loadings": {k: str(v) for k, v in self.occupation_loadings.model_dump().items()},
            "min_premium": str(money(self.min_premium)),
            "gst_rate": str(self.gst_rate),
        }


class AgeBandOut(BaseModel):
    min_age: int
    max_age: int
    factor: str


class PremiumRuleOut(BaseModel):
    product_code: ProductCode
    name: str
    version: int
    base_rate_per_thousand: str
    min_sum_insured: str
    max_sum_insured: str
    min_term_years: int
    max_term_years: int
    age_bands: list[AgeBandOut]
    smoker_loading: str
    occupation_loadings: dict[str, str]
    min_premium: str
    gst_rate: str
    updated_by: str
    updated_at: datetime


class ProductOut(BaseModel):
    product_code: ProductCode
    name: str
    min_sum_insured: str
    max_sum_insured: str
    min_term_years: int
    max_term_years: int
    min_age: int
    max_age: int
