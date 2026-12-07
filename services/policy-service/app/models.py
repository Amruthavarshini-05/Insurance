import uuid
from datetime import date, datetime

from insurance_common.timeutil import utcnow
from sqlalchemy import JSON, Boolean, Date, DateTime, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def _id() -> str:
    return uuid.uuid4().hex


class Base(DeclarativeBase):
    pass


class Quote(Base):
    __tablename__ = "quotes"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    customer_user_id: Mapped[str] = mapped_column(String(64), index=True)
    customer_id: Mapped[str] = mapped_column(String(32))
    customer_name: Mapped[str] = mapped_column(String(120))
    customer_email: Mapped[str] = mapped_column(String(254))
    product_code: Mapped[str] = mapped_column(String(16))
    sum_insured: Mapped[str] = mapped_column(String(20))
    term_years: Mapped[int] = mapped_column(Integer)
    age_at_quote: Mapped[int] = mapped_column(Integer)
    smoker: Mapped[bool] = mapped_column(Boolean)
    occupation_class: Mapped[str] = mapped_column(String(8))
    breakdown: Mapped[dict] = mapped_column(JSON)
    total_premium: Mapped[str] = mapped_column(String(20))
    rule_version: Mapped[int] = mapped_column(Integer)
    calculation_id: Mapped[str] = mapped_column(String(32))
    converted: Mapped[bool] = mapped_column(Boolean, default=False)
    valid_until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Policy(Base):
    __tablename__ = "policies"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    policy_number: Mapped[str] = mapped_column(String(20), unique=True)
    quote_id: Mapped[str] = mapped_column(String(32), unique=True)
    customer_user_id: Mapped[str] = mapped_column(String(64), index=True)
    customer_id: Mapped[str] = mapped_column(String(32))
    customer_name: Mapped[str] = mapped_column(String(120))
    customer_email: Mapped[str] = mapped_column(String(254))
    product_code: Mapped[str] = mapped_column(String(16))
    sum_insured: Mapped[str] = mapped_column(String(20))
    term_years: Mapped[int] = mapped_column(Integer)
    annual_premium: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(16), index=True)
    nominee_name: Mapped[str] = mapped_column(String(120))
    nominee_relationship: Mapped[str] = mapped_column(String(16))
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decided_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    decision_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    payment_id: Mapped[str | None] = mapped_column(String(32), nullable=True)


class PolicyStatusHistory(Base):
    __tablename__ = "policy_status_history"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    policy_id: Mapped[str] = mapped_column(String(32), index=True)
    from_status: Mapped[str | None] = mapped_column(String(16), nullable=True)
    to_status: Mapped[str] = mapped_column(String(16))
    actor: Mapped[str] = mapped_column(String(64))
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
